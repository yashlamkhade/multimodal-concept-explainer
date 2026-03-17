"""
Main FastAPI application for Multimodal Concept Explainer.
Handles PDF upload, RAG-based Q&A, quiz generation, and diagram generation.

Features:
- RAG-based Q&A with Ollama
- PDF document management with persistent storage
- Quiz generation from documents
- Diagram generation with Stable Diffusion (free) or Mermaid fallback

Run with: uvicorn main:app --reload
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
# Note: embeddings, vectorstore, and rag_pipeline imports are deferred to avoid
# loading heavy dependencies (sentence_transformers, chromadb) at startup time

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

# Add CORS middleware for cross-origin requests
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

# Mount static files for diagrams
static_dir = Path("./static")
static_dir.mkdir(exist_ok=True)
diagrams_dir = static_dir / "diagrams"
diagrams_dir.mkdir(exist_ok=True)

# Mount static files for serving images
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

logger.info(f"Static files mounted at /static (directory: {static_dir})")
logger.info(f"Diagrams will be saved to: {diagrams_dir}")

# ==================== Diagram Generator Initialization ====================

try:
    logger.info("Initializing diagram generator (this may take a minute on first run)...")
    from diagram_generator import initialize_diagram_generator, is_diagram_generator_ready
    
    diagram_init_result = initialize_diagram_generator()
    logger.info(f"Diagram generator status: {diagram_init_result}")
except Exception as e:
    logger.warning(f"Failed to initialize diagram generator: {str(e)}")
    logger.warning("Diagram generation will use Mermaid fallback only")

# ==================== RAG Pipeline Initialization ====================

try:
    embeddings_gen = EmbeddingGenerator()
    vector_store = VectorStore()  # File-based persistent storage
    rag_pipeline = RAGPipeline()
    logger.info("All RAG components initialized successfully")
except Exception as e:
    logger.warning(f"Deferred component initialization (will initialize on first use): {str(e)}")
    # Lazy initialization - components will be created on first request
    embeddings_gen = None
    vector_store = None
    rag_pipeline = None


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


class HealthResponse(BaseModel):
    """Model for health check response."""
    status: str
    vector_store_docs: int
    components: Dict[str, bool]
    diagram_generator: Optional[Dict[str, bool]] = None


# ==================== Utility Functions ====================

def _ensure_components_initialized():
    """
    Ensure all components are initialized before use.
    This allows lazy initialization on first request.
    Uses file-based persistent storage for Python 3.14 compatibility.
    """
    global embeddings_gen, vector_store, rag_pipeline
    
    if embeddings_gen is None or vector_store is None or rag_pipeline is None:
        logger.info("Initializing components on first request...")
        try:
            # Import modules lazily
            from embeddings import EmbeddingGenerator
            from vectorstore_simple import VectorStore  # File-based persistent storage, Python 3.14 compatible
            from rag_pipeline import RAGPipeline
            
            embeddings_gen = EmbeddingGenerator()
            vector_store = VectorStore()  # File-based persistent storage in ./vectorstore_data
            # Pass components to RAGPipeline
            rag_pipeline = RAGPipeline(embedding_generator=embeddings_gen, vector_store=vector_store)
            logger.info("Components initialized successfully with file-based persistent storage")
        except Exception as e:
            logger.error(f"Failed to initialize components: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail=f"Service unavailable: {str(e)}"
            )


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract text from PDF file using PyPDF.
    
    Args:
        pdf_path (str): Path to the PDF file.
        
    Returns:
        str: Extracted text from all pages.
        
    Raises:
        Exception: If PDF reading fails.
    """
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
    """
    Split text into overlapping chunks for better context preservation.
    
    Args:
        text (str): Text to split.
        chunk_size (int): Size of each chunk in characters (default: 500).
        overlap (int): Overlap between chunks in characters (default: 100).
        
    Returns:
        List[str]: List of text chunks.
    """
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
    """
    Process PDF asynchronously: extract, chunk, embed, and store.
    
    Args:
        pdf_path (str): Path to the uploaded PDF.
        filename (str): Name of the PDF file.
    """
    try:
        logger.info(f"Starting async processing of {filename}")
        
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
        logger.debug("Storing embeddings in ChromaDB")
        vector_store.add_documents(chunks, embeddings, metadata)
        
        logger.info(f"Successfully processed {filename}: {len(chunks)} chunks stored")
    except Exception as e:
        logger.error(f"Error processing PDF {filename}: {str(e)}")


# ==================== API Endpoints ====================

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint to verify all components are running.
    Tests Ollama connectivity, vector store status, and diagram generator.
    
    Returns:
        HealthResponse: Status of all system components.
        
    Raises:
        HTTPException: If critical components are unavailable.
    """
    try:
        _ensure_components_initialized()
        stats = vector_store.get_collection_stats()
        
        # Test Ollama connectivity
        ollama_available = False
        try:
            import requests
            response = requests.get(
                "http://localhost:11434/api/tags",
                timeout=5
            )
            ollama_available = response.status_code == 200
        except Exception as e:
            logger.warning(f"Ollama health check failed: {str(e)}")
            ollama_available = False
        
        # Check diagram generator status
        try:
            from diagram_generator import is_diagram_generator_ready, get_device_info
            diagram_ready = is_diagram_generator_ready()
            device_info = get_device_info() if diagram_ready else {}
        except Exception as e:
            logger.warning(f"Diagram generator check failed: {str(e)}")
            diagram_ready = False
            device_info = {}
        
        return HealthResponse(
            status="operational",
            vector_store_docs=stats["document_count"],
            components={
                "embeddings": True,
                "vectorstore": True,
                "rag_pipeline": True,
                "ollama": ollama_available,
                "diagram_generator": diagram_ready
            },
            diagram_generator=device_info if diagram_ready else None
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
    5. Store in ChromaDB
    
    Args:
        file (UploadFile): PDF file to upload.
        background_tasks: FastAPI background tasks for async processing.
        
    Returns:
        UploadResponse: Upload status and statistics.
        
    Raises:
        HTTPException: If file is not PDF or processing fails.
    """
    try:
        _ensure_components_initialized()
        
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


@app.post("/generate-diagram")
async def generate_diagram(request: DiagramRequest):
    """
    Generate an educational diagram for a given concept.
    
    Process:
    1. Validate input concept
    2. Use Ollama to generate an enhanced diagram prompt
    3. Generate image using Stable Diffusion (free model, GPU/CPU support)
    4. Save image to static directory and return URL
    5. If Stable Diffusion fails, fallback to Mermaid.js diagram code
    
    Args:
        request (DiagramRequest): Contains concept to diagram
        
    Returns:
        DiagramResponse or DiagramMermaidResponse: 
        - Success: { "status": "success", "image_url": "/static/diagrams/...", ... }
        - Fallback: { "status": "fallback", "mermaid_code": "graph TD ...", ... }
        - Error: HTTP exception with clear message
        
    Raises:
        HTTPException: If input is invalid or unexpected error occurs
    """
    try:
        # Validate input
        if not request.concept or not request.concept.strip():
            raise ValueError("Concept cannot be empty")
        
        logger.info(f"Generating diagram for concept: {request.concept}")
        
        # Import diagram generator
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
            logger.info(f"Using Mermaid.js fallback for: {request.concept}")
            return DiagramMermaidResponse(
                status="fallback",
                concept=result["concept"],
                mermaid_code=result["mermaid_code"],
                message=result["message"],
                timestamp=result["timestamp"]
            )
        
        else:  # status == "error"
            logger.error(f"Diagram generation failed: {result['message']}")
            raise HTTPException(
                status_code=500,
                detail=result["message"]
            )
    
    except ValueError as e:
        logger.warning(f"Invalid input: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    
    except Exception as e:
        logger.error(f"Unexpected error generating diagram: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate diagram: {str(e)[:100]}"
        )


@app.post("/ask", response_model=QuestionResponse)
async def ask_question(request: QuestionRequest):
    """
    Ask a question using the RAG pipeline.
    
    Process:
    1. Check if documents are available in vector store
    2. Embed the question
    3. Retrieve top-k relevant document chunks
    4. Augment prompt with context
    5. Generate answer using Ollama via HTTP API
    
    Args:
        request (QuestionRequest): Contains question and optional top_k parameter.
        
    Returns:
        QuestionResponse: Answer with context and confidence scores.
        
    Raises:
        HTTPException: If vector store is empty, format is invalid, or LLM fails.
    """
    try:
        _ensure_components_initialized()
        
        # Validate input
        if not request.question or not request.question.strip():
            raise ValueError("Question cannot be empty")
        
        # Check if vector store has documents
        stats = vector_store.get_collection_stats()
        if stats["document_count"] == 0:
            raise ValueError(
                "Vector store is empty. Please upload a PDF document first using the /upload endpoint."
            )
        
        logger.info(f"Processing question: {request.question[:100]}...")
        logger.debug(f"Vector store has {stats['document_count']} documents")
        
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
        # Check if it's an Ollama-related error
        error_msg = str(e).lower()
        if any(x in error_msg for x in ["ollama", "404", "connect", "localhost:11434", "timeout"]):
            logger.error(f"Ollama/LLM connection error: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail=(
                    "LLM service (Ollama) unavailable. Please ensure Ollama is running. "
                    "Run: 'ollama serve' in a terminal. "
                    f"Error: {str(e)[:100]}"
                )
            )
        else:
            logger.error(f"Error processing question: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error processing question: {str(e)[:100]}")


@app.post("/generate-quiz", response_model=QuizResponse)
async def generate_quiz(num_questions: int = 5):
    """
    Generate multiple-choice quiz questions from the uploaded document.
    
    Process:
    1. Check if documents are available in vector store
    2. Retrieve context from vector store
    3. Prompt LLM to generate quiz questions via Ollama HTTP API
    4. Parse and validate JSON response
    5. Return formatted quiz
    
    Args:
        num_questions (int): Number of questions to generate (default: 5, max: 20).
        
    Returns:
        QuizResponse: Quiz questions with options and correct answers.
        
    Raises:
        HTTPException: If no documents uploaded, parameters invalid, Ollama unavailable, or LLM fails.
    """
    try:
        _ensure_components_initialized()
        
        # Validate num_questions parameter
        if num_questions < 1 or num_questions > 20:
            raise ValueError("num_questions must be between 1 and 20")
        
        # Check if vector store has documents
        stats = vector_store.get_collection_stats()
        if stats["document_count"] == 0:
            raise ValueError(
                "Vector store is empty. Please upload a PDF document first using the /upload endpoint."
            )
        
        logger.info(f"Generating {num_questions} quiz questions from {stats['document_count']} documents")
        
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
        # Check if it's an Ollama-related error
        error_msg = str(e).lower()
        if any(x in error_msg for x in ["ollama", "404", "connect", "localhost:11434", "timeout"]):
            logger.error(f"Ollama/LLM connection error: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail=(
                    "LLM service (Ollama) unavailable. Please ensure Ollama is running. "
                    "Run: 'ollama serve' in a terminal. "
                    f"Error: {str(e)[:100]}"
                )
            )
        else:
            logger.error(f"Error generating quiz: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error generating quiz: {str(e)[:100]}")


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Multimodal Concept Explainer",
        "version": "1.0.0",
        "description": "RAG-based educational Q&A system with PDF knowledge base and diagram generation",
        "endpoints": {
            "health": "GET /health",
            "upload_pdf": "POST /upload",
            "ask_question": "POST /ask",
            "generate_quiz": "POST /generate-quiz",
            "generate_diagram": "POST /generate-diagram"
        }
    }


# ==================== Error Handlers ====================

@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    """Handle validation errors."""
    logger.error(f"Validation error: {str(exc)}")
    return HTTPException(status_code=400, detail=str(exc))


if __name__ == "__main__":
    import uvicorn
    
    logger.info("Starting Multimodal Concept Explainer API")
    logger.info("Use: uvicorn main:app --reload")
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
