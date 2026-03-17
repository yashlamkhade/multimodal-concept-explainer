"""
FastAPI Backend for Multimodal Concept Explainer.
Handles diagram generation with Stable Diffusion and Mermaid fallback.

FEATURES:
- Free diagram generation (no OpenAI API)
- Educational diagrams with Ollama prompt enhancement
- Automatic Mermaid fallback
- Full error handling with clear messages
- CORS enabled for frontend integration
- Static file serving for generated diagrams

RUN WITH:
    uvicorn main_clean:app --reload

ENDPOINT:
    POST /generate-diagram
    Body: {"concept": "Photosynthesis"}
    Response: {"status": "success", "image_url": "/static/diagrams/...", "concept": "...", ...}
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Optional
import logging
import json
from pathlib import Path
from datetime import datetime

# ==================== LOGGING SETUP ====================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ==================== DIRECTORIES ====================
STATIC_DIR = Path("./static")
DIAGRAMS_DIR = STATIC_DIR / "diagrams"
STATIC_DIR.mkdir(exist_ok=True)
DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)

logger.info(f"Static directory: {STATIC_DIR.absolute()}")
logger.info(f"Diagrams directory: {DIAGRAMS_DIR.absolute()}")

# ==================== FASTAPI APP ====================
app = FastAPI(
    title="Diagram Generation API",
    description="Free diagram generation using Stable Diffusion and Mermaid fallback",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# ==================== CORS MIDDLEWARE ====================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Change to specific origins in production: ["http://localhost:3000"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== STATIC FILES MOUNTING ====================
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
logger.info("Static files mounted at /static")

# ==================== PYDANTIC MODELS ====================
class DiagramRequest(BaseModel):
    """Diagram generation request body."""
    concept: str = Field(
        ..., 
        min_length=1, 
        max_length=500,
        example="Photosynthesis",
        description="The concept or topic to generate a diagram for"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "concept": "Photosynthesis"
            }
        }


class DiagramResponse(BaseModel):
    """Successful image generation response."""
    status: str = Field(default="success", description="Response status")
    concept: str = Field(description="The concept that was diagrammed")
    image_url: str = Field(description="URL to the generated diagram image")
    message: str = Field(description="Human-readable message")
    timestamp: str = Field(description="ISO 8601 timestamp")
    device: str = Field(description="Device used (cuda or cpu)")

    class Config:
        json_schema_extra = {
            "example": {
                "status": "success",
                "concept": "Photosynthesis",
                "image_url": "/static/diagrams/photosynthesis_abc123.png",
                "message": "Diagram generated successfully",
                "timestamp": "2026-03-01T10:30:45.123456",
                "device": "cuda"
            }
        }


class DiagramFallbackResponse(BaseModel):
    """Fallback Mermaid diagram response."""
    status: str = Field(default="fallback", description="Response status")
    concept: str = Field(description="The concept that was diagrammed")
    mermaid_code: str = Field(description="Mermaid diagram code")
    message: str = Field(description="Explanation of fallback")
    timestamp: str = Field(description="ISO 8601 timestamp")
    diagram_type: str = Field(default="mermaid", description="Type of diagram returned")

    class Config:
        json_schema_extra = {
            "example": {
                "status": "fallback",
                "concept": "Photosynthesis",
                "mermaid_code": "graph TD\n  A[Light] --> B[Water]\n  B --> C[Glucose]",
                "message": "Diagram generated as Mermaid (image unavailable)",
                "timestamp": "2026-03-01T10:30:45.123456",
                "diagram_type": "mermaid"
            }
        }


class ErrorResponse(BaseModel):
    """Error response."""
    status: str = Field(default="error", description="Response status")
    error: str = Field(description="Error type or code")
    detail: str = Field(description="Detailed error message")
    timestamp: str = Field(description="ISO 8601 timestamp")

    class Config:
        json_schema_extra = {
            "example": {
                "status": "error",
                "error": "MISSING_CONCEPT",
                "detail": "Concept field is required and cannot be empty",
                "timestamp": "2026-03-01T10:30:45.123456"
            }
        }


# ==================== ENDPOINTS ====================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Diagram Generation API",
        "version": "2.0.0",
        "status": "operational",
        "endpoints": {
            "health": "GET /health",
            "generate_diagram": "POST /generate-diagram",
            "docs": "GET /docs (Swagger UI)",
            "redoc": "GET /redoc (ReDoc)"
        },
        "example_request": {
            "endpoint": "POST /generate-diagram",
            "body": {
                "concept": "Photosynthesis"
            }
        }
    }


@app.get("/health", tags=["Health"])
async def health():
    """Health check endpoint - fast response."""
    try:
        import requests
        # Test Ollama connectivity with short timeout
        try:
            ollama_response = requests.get(
                "http://localhost:11434/api/tags",
                timeout=1  # Very short timeout for health check
            )
            ollama_available = ollama_response.status_code == 200
            ollama_message = "Connected" if ollama_available else "Not responding"
        except requests.Timeout:
            ollama_available = False
            ollama_message = "Timeout"
    except Exception as e:
        ollama_available = False
        ollama_message = f"Error: {str(e)}"

    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "components": {
            "api": "operational",
            "ollama": {
                "available": ollama_available,
                "message": ollama_message,
                "url": "http://localhost:11434"
            },
            "diagram_generator": {
                "ready": True,
                "device": "cpu"
            }
        }
    }


@app.post(
    "/generate-diagram",
    response_model=None,
    tags=["Diagrams"],
    responses={
        200: {"model": DiagramResponse, "description": "Diagram generated successfully"},
        206: {"model": DiagramFallbackResponse, "description": "Fallback Mermaid diagram"},
        400: {"model": ErrorResponse, "description": "Bad request (missing or invalid input)"},
        503: {"model": ErrorResponse, "description": "Service unavailable (Ollama not running)"}
    }
)
async def generate_diagram(request: DiagramRequest):
    """
    Generate an educational diagram for a given concept.

    **Process:**
    1. Validate concept field is not empty
    2. Call Ollama to enhance prompt with educational context
    3. Generate image using Stable Diffusion (GPU/CPU compatible)
    4. Save image to /static/diagrams/ and return URL
    5. If image generation fails, return Mermaid diagram code instead

    **Input:**
    ```json
    {
      "concept": "Photosynthesis"
    }
    ```

    **Success Response (200):**
    ```json
    {
      "status": "success",
      "concept": "Photosynthesis",
      "image_url": "/static/diagrams/photosynthesis_abc123.png",
      "message": "Diagram generated successfully",
      "timestamp": "2026-03-01T10:30:45.123456",
      "device": "cuda"
    }
    ```

    **Fallback Response (206):**
    ```json
    {
      "status": "fallback",
      "concept": "Photosynthesis",
      "mermaid_code": "graph TD\\n  A[Light] --> B[Water]\\n  B --> C[Glucose]",
      "message": "Diagram generated as Mermaid (image unavailable)",
      "timestamp": "2026-03-01T10:30:45.123456",
      "diagram_type": "mermaid"
    }
    ```

    **Error Response (400/503):**
    ```json
    {
      "status": "error",
      "error": "MISSING_CONCEPT",
      "detail": "Please provide a concept in the request body",
      "timestamp": "2026-03-01T10:30:45.123456"
    }
    ```
    """
    try:
        # ========== INPUT VALIDATION ==========
        logger.info(f"Received request: concept='{request.concept}'")
        
        if not request.concept or not request.concept.strip():
            logger.warning("Empty concept provided")
            raise HTTPException(
                status_code=400,
                detail=json.dumps({
                    "status": "error",
                    "error": "EMPTY_CONCEPT",
                    "detail": "Concept cannot be empty. Please provide a valid concept.",
                    "timestamp": datetime.utcnow().isoformat()
                })
            )

        concept = request.concept.strip()
        logger.info(f"Generating diagram for: {concept}")

        # ========== GENERATE DIAGRAM ==========
        try:
            from diagram_generator_clean import generate_diagram
            result = generate_diagram(concept)
        except ConnectionError as e:
            logger.error(f"Ollama connection error: {e}")
            raise HTTPException(
                status_code=503,
                detail=json.dumps({
                    "status": "error",
                    "error": "OLLAMA_UNAVAILABLE",
                    "detail": "Cannot connect to Ollama. Make sure it's running: ollama serve",
                    "timestamp": datetime.utcnow().isoformat()
                })
            )

        # ========== HANDLE SUCCESSFUL IMAGE GENERATION ==========
        if result.get("status") == "success":
            logger.info(f"Diagram generated successfully: {result['image_url']}")
            return DiagramResponse(
                status="success",
                concept=concept,
                image_url=result["image_url"],
                message=result.get("message", "Diagram generated successfully"),
                timestamp=result.get("timestamp", datetime.utcnow().isoformat()),
                device=result.get("device", "unknown")
            )

        # ========== HANDLE MERMAID FALLBACK ==========
        elif result.get("status") == "fallback":
            logger.info(f"Using Mermaid fallback for: {concept}")
            return DiagramFallbackResponse(
                status="fallback",
                concept=concept,
                mermaid_code=result.get("mermaid_code", ""),
                message=result.get("message", "Diagram generated as Mermaid"),
                timestamp=result.get("timestamp", datetime.utcnow().isoformat()),
                diagram_type="mermaid"
            )

        # ========== HANDLE GENERATION ERROR ==========
        else:
            error_msg = result.get("message", "Unknown error during diagram generation")
            logger.error(f"Diagram generation failed: {error_msg}")
            raise HTTPException(
                status_code=500,
                detail=json.dumps({
                    "status": "error",
                    "error": "GENERATION_FAILED",
                    "detail": error_msg,
                    "timestamp": datetime.utcnow().isoformat()
                })
            )

    except HTTPException:
        raise

    except ValueError as e:
        logger.warning(f"Validation error: {e}")
        raise HTTPException(
            status_code=400,
            detail=json.dumps({
                "status": "error",
                "error": "VALIDATION_ERROR",
                "detail": str(e),
                "timestamp": datetime.utcnow().isoformat()
            })
        )

    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=json.dumps({
                "status": "error",
                "error": "INTERNAL_ERROR",
                "detail": "An unexpected error occurred. Check server logs for details.",
                "timestamp": datetime.utcnow().isoformat()
            })
        )


# ==================== STARTUP EVENT ====================
@app.on_event("startup")
async def startup_event():
    """Initialize on startup."""
    logger.info("=" * 80)
    logger.info("STARTING DIAGRAM GENERATION API")
    logger.info("=" * 80)
    logger.info("Ready to serve diagram generation requests")
    logger.info("Diagram generator will initialize on first use (lazy loading)")
    # Diagram generator initialization is deferred to first request for faster startup


# ==================== MAIN ====================
if __name__ == "__main__":
    import uvicorn
    logger.info("Starting server: uvicorn main_clean:app --reload")
    uvicorn.run(
        "main_clean:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
