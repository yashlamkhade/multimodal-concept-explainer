"""
Main FastAPI application for Multimodal Concept Explainer.
Handles PDF upload, RAG-based Q&A, quiz generation, and diagram generation.

Features:
- RAG-based Q&A with Ollama
- PDF document management with persistent storage
- Quiz generation from documents
- Diagram generation with Stable Diffusion (free) or Mermaid fallback

Run with: uvicorn main_fixed:app --reload
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict, Optional
import logging
import os
from pathlib import Path
import pypdf
import shutil

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# FastAPI app initialization
app = FastAPI(
    title="Multimodal Concept Explainer",
    description="RAG-based educational Q&A system with diagram generation",
    version="1.0.0"
)

# Add CORS middleware FIRST (before any routes or static file mounting)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize directories
uploads_dir = Path("./uploads")
uploads_dir.mkdir(exist_ok=True)

static_dir = Path("./static")
static_dir.mkdir(exist_ok=True)
diagrams_dir = static_dir / "diagrams"
diagrams_dir.mkdir(exist_ok=True)

logger.info(f"Uploads directory: {uploads_dir.absolute()}")
logger.info(f"Diagrams directory: {diagrams_dir.absolute()}")

# Global state - lazy initialization
embeddings_gen = None
vector_store = None
rag_pipeline = None
diagram_generator_ready = False
diagram_generator_error = None


# ==================== Request/Response Models ====================

class QuestionRequest(BaseModel):
    """Model for question submission."""
    question: str
    top_k: int = 3  # Number of relevant chunks to retrieve


class QuestionResponse(BaseModel):
    """Model for question response."""
    answer: str
    context_used: List[str]
    relevance_scores: List[float]
    confidence: float
    model: str


class QuizOption(BaseModel):
    """Model for quiz question options."""
    A: str
    B: str
    C: str
    D: str


class QuizQuestion(BaseModel):
    """Model for a single quiz question."""
    question: str
    options: Dict[str, str]
    correct_answer: str


class QuizResponse(BaseModel):
    """Model for quiz generation response."""
    questions: List[QuizQuestion]
    num_questions: int
    generated_from_model: str


class UploadResponse(BaseModel):
    """Model for PDF upload response."""
    message: str
    filename: str
    pages: int
    chunks_created: int
    documents_stored: int


class DiagramRequest(BaseModel):
    """Model for diagram generation request."""
    concept: str


class DiagramResponse(BaseModel):
    """Model for diagram generation response (image)."""
    status: str
    concept: str
    image_url: Optional[str] = None
    message: str
    timestamp: str
    device: Optional[str] = None


class DiagramMermaidResponse(BaseModel):
    """Model for diagram generation response (Mermaid fallback)."""
    status: str
    concept: str
    mermaid_code: Optional[str] = None
    message: str
    timestamp: str
    type: str = "mermaid"


# ==================== Session-based Diagram Generation Models ====================

class SessionResponse(BaseModel):
    """Model for session creation response."""
    session_id: str
    created: bool
    message: str


class TopicDiagramRequest(BaseModel):
    """Model for topic-based diagram generation request."""
    session_id: str
    topic: str


class TopicDiagramResponse(BaseModel):
    """Model for topic-based diagram generation response."""
    session_id: str
    topic: str
    diagram_mermaid: str
    status: str
    message: Optional[str] = None


class HealthResponse(BaseModel):
    """Model for health check response."""
    status: str
    vector_store_docs: int
    components: Dict[str, bool]
    diagram_generator: Optional[Dict[str, bool]] = None


# ==================== Utility Functions ====================

def _ensure_rag_components_initialized():
    """
    Ensure RAG components are initialized before use.
    This allows lazy initialization on first request.
    Uses file-based persistent storage for Python 3.14 compatibility.
    """
    global embeddings_gen, vector_store, rag_pipeline
    
    if embeddings_gen is None or vector_store is None or rag_pipeline is None:
        logger.info("Initializing RAG components on first request...")
        try:
            from embeddings import EmbeddingGenerator
            from vectorstore_simple import VectorStore  # File-based persistent storage
            from rag_pipeline import RAGPipeline
            
            embeddings_gen = EmbeddingGenerator()
            vector_store = VectorStore()  # File-based persistent storage in ./vectorstore_data
            rag_pipeline = RAGPipeline(embedding_generator=embeddings_gen, vector_store=vector_store)
            logger.info("RAG components initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize RAG components: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail=f"Service unavailable: {str(e)}"
            )


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from PDF file using PyPDF."""
    try:
        logger.debug(f"Extracting text from PDF: {pdf_path}")
        text = ""
        
        with open(pdf_path, 'rb') as pdf_file:
            pdf_reader = pypdf.PdfReader(pdf_file)
            num_pages = len(pdf_reader.pages)
            logger.info(f"PDF has {num_pages} pages")
            
            for page in pdf_reader.pages:
                text += page.extract_text()
        
        logger.debug(f"Extracted {len(text)} characters from PDF")
        return text
    except Exception as e:
        logger.error(f"Error extracting text from PDF: {str(e)}")
        raise


def split_text_into_chunks(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
    """Split text into overlapping chunks for better context preservation."""
    logger.debug(f"Splitting text into chunks (size={chunk_size}, overlap={overlap})")
    chunks = []
    
    # Remove excessive whitespace
    text = " ".join(text.split())
    
    # Create chunks with overlap
    for i in range(0, len(text), chunk_size - overlap):
        chunk = text[i:i + chunk_size]
        if len(chunk.strip()) > 50:  # Only add non-trivial chunks
            chunks.append(chunk)
    
    logger.info(f"Created {len(chunks)} chunks from text")
    return chunks


def process_pdf_async(pdf_path: str, filename: str) -> None:
    """Process PDF asynchronously: extract, chunk, embed, and store."""
    try:
        logger.info(f"Starting async processing of {filename}")
        
        _ensure_rag_components_initialized()
        
        # Extract text from PDF
        text = extract_text_from_pdf(pdf_path)
        
        # Split into chunks
        chunks = split_text_into_chunks(text)
        
        # Generate embeddings
        logger.debug("Generating embeddings for all chunks")
        embeddings = embeddings_gen.generate_embeddings(chunks)
        
        # Create metadata for each chunk
        metadata = [{"source": filename, "chunk_index": i} for i in range(len(chunks))]
        
        # Store in vector database
        logger.debug("Storing embeddings in vector store")
        vector_store.add_documents(chunks, embeddings, metadata)
        
        logger.info(f"Successfully processed {filename}: {len(chunks)} chunks stored")
    except Exception as e:
        logger.error(f"Error processing PDF {filename}: {str(e)}")


# ==================== Startup Event (Non-Blocking) ====================

@app.on_event("startup")
async def startup_event():
    """
    Initialize services on startup (non-blocking).
    Diagram generator initialization is deferred to not block app startup.
    RAG components use lazy initialization on first request.
    """
    logger.info("=" * 80)
    logger.info("STARTING MULTIMODAL CONCEPT EXPLAINER API")
    logger.info("=" * 80)
    
    # Try to initialize diagram generator in background (non-blocking)
    try:
        logger.info("Initializing diagram generator (background task)...")
        from diagram_generator import initialize_diagram_generator
        
        result = initialize_diagram_generator()
        global diagram_generator_ready, diagram_generator_error
        
        if result.get("status") == "success":
            diagram_generator_ready = True
            logger.info(f"Diagram generator initialized: {result.get('message')}")
        else:
            diagram_generator_ready = False
            diagram_generator_error = result.get("message")
            logger.warning(f"Diagram generator init failed: {diagram_generator_error}")
            logger.warning("App will continue - using Mermaid fallback for diagrams")
    except Exception as e:
        logger.warning(f"Could not initialize diagram generator: {str(e)}")
        logger.warning("App will continue - diagram generation will use fallback mode")
        diagram_generator_ready = False
        diagram_generator_error = str(e)
    
    logger.info("API startup complete - all routes ready to serve requests")
    logger.info("=" * 80)


# ==================== API ENDPOINTS (MUST BE DEFINED BEFORE STATIC MOUNTING) ====================

@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Multimodal Concept Explainer",
        "version": "1.0.0",
        "description": "RAG-based educational Q&A system with diagram generation",
        "status": "operational",
        "endpoints": {
            "health": "GET /health",
            "upload_pdf": "POST /upload",
            "ask_question": "POST /ask",
            "generate_quiz": "POST /generate-quiz",
            "generate_diagram": "POST /generate-diagram",
            "docs": "GET /docs (Swagger UI)",
            "redoc": "GET /redoc (ReDoc)"
        }
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint to verify all components are running."""
    try:
        _ensure_rag_components_initialized()
        stats = vector_store.get_collection_stats()
        
        # Test Ollama connectivity
        ollama_available = False
        try:
            import requests
            response = requests.get(
                "http://localhost:11434/api/tags",
                timeout=2
            )
            ollama_available = response.status_code == 200
        except Exception as e:
            logger.debug(f"Ollama health check failed: {str(e)}")
            ollama_available = False
        
        return HealthResponse(
            status="operational",
            vector_store_docs=stats.get("document_count", 0),
            components={
                "rag_pipeline": True,
                "vector_store": True,
                "embeddings": True,
                "ollama": ollama_available,
                "diagram_generator": diagram_generator_ready
            },
            diagram_generator={"ready": diagram_generator_ready} if diagram_generator_ready else None
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")


@app.post("/upload", response_model=UploadResponse)
async def upload_pdf(file: UploadFile = File(...), background_tasks: BackgroundTasks = BackgroundTasks()):
    """
    Upload a PDF document and process it for RAG.
    
    Process:
    1. Save PDF to /uploads folder
    2. Extract text from PDF
    3. Split into chunks
    4. Generate embeddings
    5. Store in vector database
    """
    try:
        _ensure_rag_components_initialized()
        
        # Validate file type
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are supported")
        
        logger.info(f"Uploading file: {file.filename}")
        
        # Save file to uploads folder
        file_path = uploads_dir / file.filename
        with open(file_path, 'wb') as buffer:
            shutil.copyfileobj(file.file, buffer)
        logger.info(f"File saved to {file_path}")
        
        # Extract basic info
        with open(file_path, 'rb') as pdf_file:
            pdf_reader = pypdf.PdfReader(pdf_file)
            num_pages = len(pdf_reader.pages)
        
        # Schedule async processing
        background_tasks.add_task(process_pdf_async, str(file_path), file.filename)
        
        # Quick calculation of expected chunks
        text = extract_text_from_pdf(str(file_path))
        chunks = split_text_into_chunks(text)
        
        logger.info(f"Upload scheduled for processing: {num_pages} pages, {len(chunks)} chunks")
        
        return UploadResponse(
            message=f"PDF '{file.filename}' uploaded and queued for processing",
            filename=file.filename,
            pages=num_pages,
            chunks_created=len(chunks),
            documents_stored=len(chunks)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading file: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error uploading file: {str(e)}")


@app.post("/ask", response_model=QuestionResponse)
async def ask_question(request: QuestionRequest):
    """
    Ask a question using the RAG pipeline.
    
    Process:
    1. Check if documents are available
    2. Retrieve top-k relevant document chunks
    3. Generate answer using Ollama
    """
    try:
        _ensure_rag_components_initialized()
        
        # Validate input
        if not request.question or not request.question.strip():
            raise ValueError("Question cannot be empty")
        
        # Check if vector store has documents
        stats = vector_store.get_collection_stats()
        if stats.get("document_count", 0) == 0:
            raise ValueError(
                "Vector store is empty. Please upload a PDF document first using the /upload endpoint."
            )
        
        logger.info(f"Processing question: {request.question[:100]}...")
        
        # Call RAG pipeline
        result = rag_pipeline.query(request.question, top_k=request.top_k)
        
        logger.info(f"Successfully answered question")
        
        return QuestionResponse(
            answer=result["answer"],
            context_used=result["context_used"],
            relevance_scores=result["relevance_scores"],
            confidence=result["confidence"],
            model=result["model"]
        )
    except ValueError as e:
        logger.warning(f"Validation error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        error_msg = str(e).lower()
        if any(x in error_msg for x in ["ollama", "404", "connect", "localhost:11434"]):
            logger.error(f"Ollama connection error: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail="LLM service (Ollama) unavailable. Please ensure Ollama is running with: ollama serve"
            )
        else:
            logger.error(f"Error processing question: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error processing question: {str(e)[:100]}")


@app.post("/generate-quiz", response_model=QuizResponse)
async def generate_quiz(num_questions: int = 5):
    """
    Generate multiple-choice quiz questions from the uploaded document.
    """
    try:
        _ensure_rag_components_initialized()
        
        # Validate num_questions parameter
        if num_questions < 1 or num_questions > 20:
            raise ValueError("num_questions must be between 1 and 20")
        
        # Check if vector store has documents
        stats = vector_store.get_collection_stats()
        if stats.get("document_count", 0) == 0:
            raise ValueError(
                "Vector store is empty. Please upload a PDF document first using the /upload endpoint."
            )
        
        logger.info(f"Generating {num_questions} quiz questions from {stats.get('document_count', 0)} documents")
        
        # Generate quiz
        questions = rag_pipeline.generate_quiz(num_questions=num_questions)
        
        # Convert to response model
        quiz_questions = [
            QuizQuestion(
                question=q["question"],
                options=q["options"],
                correct_answer=q["correct_answer"]
            )
            for q in questions
        ]
        
        logger.info(f"Successfully generated {len(quiz_questions)} quiz questions")
        
        return QuizResponse(
            questions=quiz_questions,
            num_questions=len(quiz_questions),
            generated_from_model=rag_pipeline.ollama_model
        )
    except ValueError as e:
        logger.warning(f"Validation error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        error_msg = str(e).lower()
        if any(x in error_msg for x in ["ollama", "404", "connect", "localhost:11434"]):
            logger.error(f"Ollama connection error: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail="LLM service (Ollama) unavailable. Please ensure Ollama is running with: ollama serve"
            )
        else:
            logger.error(f"Error generating quiz: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error generating quiz: {str(e)[:100]}")


@app.post("/generate-diagram")
async def generate_diagram(request: DiagramRequest):
    """
    Generate an educational diagram for a given concept.
    
    Process:
    1. Validate input concept
    2. Try to generate with Stable Diffusion (if available)
    3. Fallback to Mermaid.js if Stable Diffusion unavailable
    """
    try:
        # Validate input
        if not request.concept or not request.concept.strip():
            raise ValueError("Concept cannot be empty")
        
        logger.info(f"Generating diagram for concept: {request.concept}")
        
        # Import and use diagram generator
        from diagram_generator import generate_diagram
        
        # Generate diagram (handles both image and Mermaid fallback)
        result = generate_diagram(request.concept)
        
        # Handle different result types
        if result["status"] == "success":
            logger.info(f"Diagram generated successfully: {result['image_url']}")
            return DiagramResponse(
                status="success",
                concept=result["concept"],
                image_url=result["image_url"],
                message=result["message"],
                timestamp=result["timestamp"],
                device=result.get("device", "unknown")
            )
        
        elif result["status"] == "fallback":
            logger.info(f"Using Mermaid fallback for: {request.concept}")
            return DiagramMermaidResponse(
                status="fallback",
                concept=result["concept"],
                mermaid_code=result["mermaid_code"],
                message=result["message"],
                timestamp=result["timestamp"]
            )
        
        else:  # status == "error"
            logger.error(f"Diagram generation error: {result['message']}")
            raise HTTPException(status_code=500, detail=result["message"])
    
    except ValueError as e:
        logger.warning(f"Invalid input: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in diagram generation: {str(e)}")
        # As a last resort, try to return a Mermaid diagram
        try:
            from diagram_generator import _simple_mermaid_diagram
            mermaid = _simple_mermaid_diagram(request.concept)
            return DiagramMermaidResponse(
                status="fallback",
                concept=request.concept,
                mermaid_code=mermaid,
                message="Generated fallback Mermaid diagram due to image generation unavailable",
                timestamp=""
            )
        except:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to generate diagram: {str(e)[:100]}"
            )


# ==================== Session-based Topic Diagram Generation Endpoints ====================

@app.post("/session/start")
async def start_session() -> SessionResponse:
    """
    Create a new session for topic-based diagram generation.
    
    This endpoint initializes a session that tracks the user's document
    and allows generation of multiple topic diagrams.
    
    Returns:
        SessionResponse: Contains unique session_id for subsequent requests
    """
    try:
        from diagram_session_service import create_session
        
        session_id = create_session()
        logger.info(f"New session created: {session_id}")
        
        return SessionResponse(
            session_id=session_id,
            created=True,
            message="Session created successfully. Use this session_id for diagram generation."
        )
    except Exception as e:
        logger.error(f"Error creating session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating session: {str(e)}")


@app.post("/generate-diagram/topic")
async def generate_topic_diagram(request: TopicDiagramRequest) -> TopicDiagramResponse:
    """
    Generate a Mermaid diagram for a specific topic using session-based RAG context.
    
    Process:
    1. Validate session exists
    2. Retrieve context using RAG pipeline
    3. Generate Mermaid diagram via Ollama LLM
    4. Return diagram code for rendering
    
    This endpoint integrates with the session system to provide
    context-aware diagram generation based on uploaded documents.
    
    Args:
        request: Contains session_id and topic
        
    Returns:
        TopicDiagramResponse: Contains Mermaid diagram code
    """
    try:
        from diagram_session_service import (
            generate_topic_diagram,
            session_exists
        )
        
        # Step 1: Validate session
        if not request.session_id or not request.session_id.strip():
            raise ValueError("session_id cannot be empty")
        
        if not session_exists(request.session_id):
            logger.warning(f"Session not found: {request.session_id}")
            raise ValueError(f"Session {request.session_id} does not exist. Create a session first with /session/start")
        
        # Step 2: Validate topic
        if not request.topic or not request.topic.strip():
            raise ValueError("topic cannot be empty")
        
        logger.info(f"Generating diagram for topic: {request.topic} in session: {request.session_id}")
        
        # Step 3: Ensure RAG components are initialized
        _ensure_rag_components_initialized()
        
        # Step 4: Generate diagram using RAG pipeline
        result = generate_topic_diagram(
            session_id=request.session_id,
            topic=request.topic,
            rag_pipeline=rag_pipeline
        )
        
        logger.info(f"Topic diagram generated successfully: {request.topic}")
        
        return TopicDiagramResponse(
            session_id=request.session_id,
            topic=request.topic,
            diagram_mermaid=result["diagram_mermaid"],
            status="success",
            message="Diagram generated successfully"
        )
        
    except ValueError as e:
        logger.warning(f"Validation error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        error_msg = str(e).lower()
        
        # Check for vector store empty / PDF not uploaded errors
        if any(x in error_msg for x in ["please upload", "no documents", "vector store is empty", "empty"]):
            logger.warning(f"Document not uploaded: {str(e)}")
            raise HTTPException(
                status_code=400,
                detail="Please upload a PDF document first using the /upload endpoint to generate diagrams"
            )
        
        # Check for Ollama/connection issues
        elif any(x in error_msg for x in ["ollama", "404", "connect", "localhost:11434", "api/chat", "api/generate"]):
            logger.error(f"Ollama service error: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail="LLM service (Ollama) unavailable. Please ensure Ollama is running with: ollama serve"
            )
        else:
            logger.error(f"Error generating topic diagram: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error generating diagram: {str(e)[:100]}")


# ==================== Mount Static Files AFTER routes ====================
# This ensures routes are registered before static file mounting
logger.info("Mounting static files at /static")
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# ==================== Error Handlers ====================

@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    """Handle validation errors."""
    logger.error(f"Validation error: {str(exc)}")
    return HTTPException(status_code=400, detail=str(exc))


# ==================== Main ====================

if __name__ == "__main__":
    import uvicorn
    
    logger.info("Starting Multimodal Concept Explainer API")
    logger.info("Use: uvicorn main_fixed:app --reload")
    
    uvicorn.run(
        "main_fixed:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
