"""
Diagram Generation Module for Multimodal Concept Explainer.
Generates educational diagrams using Stable Diffusion (free) or Mermaid fallback.
Non-blocking model loading with graceful fallback.
"""

import logging
import requests
import uuid
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime

# Configure logging
logger = logging.getLogger(__name__)

# Paths
DIAGRAMS_DIR = Path("./static/diagrams")
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_CHAT_ENDPOINT = f"{OLLAMA_BASE_URL}/api/chat"
OLLAMA_MODEL = "mistral:latest"

# Model configuration
STABLE_DIFFUSION_MODEL = "runwayml/stable-diffusion-v1-5"

# Global model instance (loaded lazily to avoid blocking startup)
diffusion_pipeline = None
device = None
is_gpu_available = False
initialization_attempted = False


def initialize_diagram_generator() -> Dict:
    """
    Initialize the diagram generator on startup (non-blocking).
    Loads Stable Diffusion model and detects GPU availability.
    Failures are logged but don't block the application.
    
    Returns:
        Dict: Status information about initialization
    """
    global diffusion_pipeline, device, is_gpu_available, initialization_attempted
    
    initialization_attempted = True
    
    try:
        # Ensure diagrams directory exists
        DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
        logger.info(f"Diagrams directory: {DIAGRAMS_DIR}")
        
        # Import torch lazily
        try:
            import torch
        except ImportError:
            logger.warning("torch not available - diagrams will use Mermaid fallback")
            return {
                "status": "error",
                "message": "torch not installed",
                "fallback": "Using Mermaid.js diagrams"
            }
        
        # Detect GPU availability
        is_gpu_available = torch.cuda.is_available()
        device = "cuda" if is_gpu_available else "cpu"
        logger.info(f"Device selected: {device.upper()}")
        
        if is_gpu_available:
            try:
                gpu_name = torch.cuda.get_device_name(0)
                logger.info(f"GPU detected: {gpu_name}")
            except:
                logger.info("GPU available but couldn't get name")
        else:
            logger.info("GPU not available - using CPU (slower generation)")
        
        # Load Stable Diffusion model (non-blocking with timeout)
        logger.info(f"Loading Stable Diffusion model: {STABLE_DIFFUSION_MODEL}")
        logger.info("This may take a few minutes on first run...")
        
        try:
            from diffusers import StableDiffusionPipeline
        except ImportError:
            logger.warning("diffusers not available - diagrams will use Mermaid fallback")
            return {
                "status": "error",
                "message": "diffusers not installed",
                "fallback": "Using Mermaid.js diagrams"
            }
        
        diffusion_pipeline = StableDiffusionPipeline.from_pretrained(
            STABLE_DIFFUSION_MODEL,
            torch_dtype=torch.float16 if is_gpu_available else torch.float32,
            safety_checker=None  # Disable safety checker for educational content
        )
        
        # Move to device
        diffusion_pipeline = diffusion_pipeline.to(device)
        
        # Enable memory optimization for CPU
        if not is_gpu_available:
            diffusion_pipeline.enable_attention_slicing()
        
        logger.info("Stable Diffusion model loaded successfully!")
        
        return {
            "status": "success",
            "device": device.upper(),
            "gpu_available": is_gpu_available,
            "model": STABLE_DIFFUSION_MODEL,
            "message": "Diagram generator initialized successfully"
        }
        
    except Exception as e:
        error_msg = f"Failed to initialize diagram generator: {str(e)}"
        logger.warning(error_msg)
        logger.warning("Diagrams will use Mermaid fallback")
        return {
            "status": "error",
            "message": error_msg,
            "fallback": "Using Mermaid.js diagrams"
        }


def is_diagram_generator_ready() -> bool:
    """Check if diagram generator (Stable Diffusion) is ready for use."""
    return diffusion_pipeline is not None


def get_device_info() -> Dict:
    """Get information about the device being used."""
    return {
        "device": device or "cpu",
        "gpu_available": is_gpu_available,
        "model_loaded": diffusion_pipeline is not None
    }


def is_ollama_available() -> bool:
    """
    Check if Ollama is running and available.
    
    Returns:
        bool: True if Ollama is reachable, False otherwise
    """
    try:
        response = requests.get(
            f"{OLLAMA_BASE_URL}/api/tags",
            timeout=2
        )
        return response.status_code == 200
    except (requests.ConnectionError, requests.Timeout, Exception):
        logger.debug(f"Ollama not available at {OLLAMA_BASE_URL}")
        return False


def _generate_diagram_prompt_with_ollama(concept: str) -> str:
    """
    Generate an enhanced prompt using Ollama for better image generation.
    Falls back to simple prompt if Ollama is unavailable.
    
    Args:
        concept: The concept to diagram
        
    Returns:
        str: Enhanced prompt for image generation
    """
    # Check if Ollama is available first
    if not is_ollama_available():
        logger.debug("Ollama not available - using basic prompt")
        return f"educational scientific diagram of {concept}, with labels, arrows, and color coding, high resolution, clean technical illustration style"
    
    try:
        logger.debug(f"Enhancing prompt with Ollama for: {concept}")
        
        # Use /api/chat endpoint instead of deprecated /api/generate
        response = requests.post(
            OLLAMA_CHAT_ENDPOINT,
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {
                        "role": "user",
                        "content": f"Create a detailed prompt for an educational scientific diagram of '{concept}'. Include specific visual elements, labels, colors, and composition. Just the prompt, no explanation."
                    }
                ],
                "stream": False
            },
            timeout=5
        )
        
        if response.status_code == 200:
            response_json = response.json()
            enhanced = response_json.get("message", {}).get("content", "").strip()
            if enhanced:
                logger.debug(f"Enhanced prompt: {enhanced[:100]}...")
                return enhanced
        else:
            logger.debug(f"Ollama returned status {response.status_code}")
    
    except requests.exceptions.Timeout:
        logger.debug("Ollama request timed out - using basic prompt")
    except Exception as e:
        logger.debug(f"Error getting prompt from Ollama: {e}")
    
    # Fallback to basic prompt
    return f"educational scientific diagram of {concept}, with labels, arrows, and color coding, high resolution, clean technical illustration style"


def _generate_image(prompt: str, concept: str) -> Optional[str]:
    """
    Generate image using Stable Diffusion pipeline.
    
    Args:
        prompt: The prompt for image generation
        concept: The concept name (for filename)
        
    Returns:
        Optional[str]: URL to generated image, or None if failed
    """
    if diffusion_pipeline is None:
        logger.debug("Diffusion pipeline not available")
        return None
    
    try:
        logger.info(f"Generating image for prompt: {prompt[:100]}...")
        
        # Generate image
        image = diffusion_pipeline(prompt).images[0]
        
        # Save image
        image_filename = f"{concept.replace(' ', '_').lower()}_{uuid.uuid4().hex[:8]}.png"
        image_path = DIAGRAMS_DIR / image_filename
        image.save(str(image_path))
        
        image_url = f"/static/diagrams/{image_filename}"
        logger.info(f"Image saved to {image_path}")
        
        return image_url
    
    except Exception as e:
        logger.warning(f"Error generating image: {str(e)}")
        return None


def _simple_mermaid_diagram(concept: str) -> str:
    """
    Generate a simple Mermaid diagram as fallback.
    
    Args:
        concept: The concept to diagram
        
    Returns:
        str: Mermaid diagram code
    """
    safe_concept = concept.replace('"', "'").replace('\n', ' ')
    
    return f"""graph TD
    A["Start: {safe_concept}"]
    B["Understanding"]
    C["Analysis"]
    D["Application"]
    E["Result"]
    
    A --> B
    B --> C
    C --> D
    D --> E
    
    style A fill:#e1f5ff
    style E fill:#c8e6c9
    style B fill:#f3e5f5
    style C fill:#fff3e0
    style D fill:#fce4ec"""


def _generate_mermaid_with_ollama(concept: str) -> str:
    """
    Try to generate a Mermaid diagram using Ollama, fallback to simple structure.
    
    Args:
        concept: The concept to diagram
        
    Returns:
        str: Mermaid diagram code
    """
    # Check if Ollama is available first
    if not is_ollama_available():
        logger.debug("Ollama not available - using simple diagram")
        return _simple_mermaid_diagram(concept)
    
    try:
        logger.debug(f"Generating Mermaid with Ollama for: {concept}")
        
        # Use /api/chat endpoint instead of deprecated /api/generate
        response = requests.post(
            OLLAMA_CHAT_ENDPOINT,
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {
                        "role": "user",
                        "content": f"Create a Mermaid diagram for explaining '{concept}'. Use graph TD or graph LR. Include 4-5 nodes. Just return the Mermaid code starting with 'graph', no markdown blocks or explanation."
                    }
                ],
                "stream": False
            },
            timeout=5
        )
        
        if response.status_code == 200:
            response_json = response.json()
            mermaid_code = response_json.get("message", {}).get("content", "").strip()
            if mermaid_code.startswith("graph"):
                logger.debug("Generated Mermaid with Ollama")
                return mermaid_code
        
        logger.debug("Ollama response invalid, using simple diagram")
    
    except requests.exceptions.Timeout:
        logger.debug("Ollama Mermaid generation timed out")
    except Exception as e:
        logger.debug(f"Error generating Mermaid with Ollama: {e}")
    
    # Fallback to simple diagram
    return _simple_mermaid_diagram(concept)


def generate_diagram(concept: str) -> Dict:
    """
    Generate a diagram for the given concept.
    
    Process:
    1. Validate concept
    2. Try to enhance prompt with Ollama (timeout: 5s)
    3. Try to generate image with Stable Diffusion (if available)
    4. If image generation fails or SD unavailable, use Mermaid fallback
    
    Args:
        concept: The concept to diagram
        
    Returns:
        dict: Result with status, concept, and either:
            - image_url (success)
            - mermaid_code (fallback)
            - error message (error)
    """
    try:
        if not concept or not concept.strip():
            raise ValueError("Concept cannot be empty")
        
        concept = concept.strip()
        timestamp = datetime.utcnow().isoformat()
        
        logger.info(f"Generating diagram for: {concept}")
        
        # Step 1: Get enhanced prompt from Ollama (with timeout)
        enhanced_prompt = _generate_diagram_prompt_with_ollama(concept)
        
        # Step 2: Try to generate image with Stable Diffusion
        if is_diagram_generator_ready():
            logger.info("Attempting image generation with Stable Diffusion...")
            image_url = _generate_image(enhanced_prompt, concept)
            
            if image_url:
                return {
                    "status": "success",
                    "concept": concept,
                    "image_url": image_url,
                    "message": "Diagram generated successfully",
                    "timestamp": timestamp,
                    "device": device or "cpu"
                }
            else:
                logger.info("Image generation failed, falling back to Mermaid")
        else:
            logger.info("Stable Diffusion not available, using Mermaid fallback")
        
        # Step 3: Fallback to Mermaid diagram
        mermaid_code = _generate_mermaid_with_ollama(concept)
        
        return {
            "status": "fallback",
            "concept": concept,
            "mermaid_code": mermaid_code,
            "message": "Diagram generated as Mermaid (image unavailable)",
            "timestamp": timestamp,
            "type": "mermaid"
        }
    
    except ValueError as e:
        logger.error(f"Invalid input: {str(e)}")
        return {
            "status": "error",
            "concept": concept if 'concept' in locals() else "",
            "message": f"Invalid input: {str(e)}"
        }
    except Exception as e:
        logger.error(f"Error in generate_diagram: {str(e)}", exc_info=True)
        
        # Final fallback: always return something
        try:
            concept = concept if 'concept' in locals() else "Unknown"
            mermaid = _simple_mermaid_diagram(concept)
            return {
                "status": "fallback",
                "concept": concept,
                "mermaid_code": mermaid,
                "message": "Fallback Mermaid diagram (error during generation)",
                "timestamp": datetime.utcnow().isoformat(),
                "type": "mermaid"
            }
        except:
            return {
                "status": "error",
                "concept": concept if 'concept' in locals() else "",
                "message": f"Failed to generate diagram: {str(e)}"
            }
