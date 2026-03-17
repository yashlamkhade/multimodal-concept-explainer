"""
Diagram Generator Module

Handles diagram generation using:
1. Stable Diffusion v1.5 (free model via HuggingFace)
2. Ollama for prompt enhancement
3. Mermaid.js as fallback

GPU/CPU auto-detection with proper error handling.
"""

import logging
import torch
import requests
import uuid
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime
from PIL import Image
import io

# Configure logging
logger = logging.getLogger(__name__)

# ==================== CONFIGURATION ====================
DIAGRAMS_DIR = Path("./static/diagrams")
OLLAMA_URL = "http://localhost:11434"
STABLE_DIFFUSION_MODEL = "runwayml/stable-diffusion-v1-5"

# Global state
pipeline = None
current_device = None
gpu_available = False

# ==================== INITIALIZATION ====================

def initialize_diagram_generator() -> Dict:
    """
    Initialize the diagram generator on application startup.
    
    Returns:
        dict: Status information
    
    Raises:
        Exception if model loading fails (will be caught in main.py)
    """
    global pipeline, current_device, gpu_available
    
    try:
        logger.info("Initializing Diagram Generator...")
        
        # Create diagrams directory
        DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
        logger.info(f"Diagrams directory: {DIAGRAMS_DIR.absolute()}")
        
        # Detect GPU
        gpu_available = torch.cuda.is_available()
        current_device = "cuda" if gpu_available else "cpu"
        logger.info(f"GPU available: {gpu_available}")
        
        if gpu_available:
            logger.info(f"GPU: {torch.cuda.get_device_name(0)}")
            logger.info(f"VRAM: {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")
        
        # Load Stable Diffusion model
        try:
            logger.info(f"Loading Stable Diffusion model: {STABLE_DIFFUSION_MODEL}")
            logger.info("(This may take a minute on first run)")
            
            from diffusers import StableDiffusionPipeline
            
            pipeline = StableDiffusionPipeline.from_pretrained(
                STABLE_DIFFUSION_MODEL,
                torch_dtype=torch.float16 if gpu_available else torch.float32,
                safety_checker=None,
                requires_safety_checker=False
            )
            
            if gpu_available:
                pipeline = pipeline.to("cuda")
                pipeline.enable_attention_slicing()  # Optimize memory usage
                logger.info("Model moved to GPU")
            else:
                logger.info("Model loaded on CPU")
            
            logger.info("Stable Diffusion model loaded successfully")
            
            return {
                "status": "initialized",
                "model": STABLE_DIFFUSION_MODEL,
                "device": current_device,
                "gpu": gpu_available
            }
        
        except ImportError as e:
            logger.error(f"Failed to import diffusers: {e}")
            logger.warning("Diagram generation will use Mermaid fallback only")
            return {
                "status": "fallback_only",
                "reason": "diffusers not available",
                "model": None
            }
    
    except Exception as e:
        logger.error(f"Error initializing diagram generator: {e}", exc_info=True)
        logger.warning("Will use Mermaid fallback for diagram generation")
        return {
            "status": "error",
            "reason": str(e)
        }


def is_diagram_generator_ready() -> bool:
    """Check if Stable Diffusion is loaded and ready."""
    return pipeline is not None


def get_device_info() -> Dict:
    """Get information about the device being used."""
    return {
        "device": current_device.upper() if current_device else "unknown",
        "gpu_available": gpu_available,
        "gpu_name": torch.cuda.get_device_name(0) if gpu_available else None,
        "model_loaded": pipeline is not None,
        "model": STABLE_DIFFUSION_MODEL
    }


# ==================== DIAGRAM GENERATION ====================

def _get_enhanced_prompt(concept: str) -> str:
    """
    Get an enhanced prompt from Ollama for better diagram generation.
    
    Args:
        concept: The concept to enhance
        
    Returns:
        str: Enhanced prompt for image generation
    """
    try:
        logger.info(f"Enhancing prompt with Ollama for: {concept}")
        
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": "mistral",
                "prompt": f"Create a detailed prompt for an educational scientific diagram of '{concept}'. Include: white background, labeled arrows, textbook style, high resolution, clean lines. Just the prompt, no explanation.",
                "stream": False
            },
            timeout=5  # Reduced timeout - fail fast if Ollama is slow
        )
        
        if response.status_code == 200:
            result = response.json()
            enhanced = result.get("response", "").strip()
            if enhanced:
                logger.info(f"Enhanced prompt: {enhanced[:100]}...")
                return enhanced
        
        logger.warning(f"Ollama returned status {response.status_code}")
    
    except requests.exceptions.Timeout:
        logger.warning(f"Ollama request timed out (>5s) for: {concept}")
        logger.warning("Using basic prompt fallback")
    except requests.exceptions.ConnectionError:
        logger.warning(f"Cannot connect to Ollama at {OLLAMA_URL}")
        logger.warning("Using basic prompt instead")
    except Exception as e:
        logger.warning(f"Error enhancing prompt: {e}")
    
    # Fallback prompt
    return f"educational scientific diagram of {concept}, white background, labeled arrows, textbook style, high resolution, technical illustration"


def _generate_image(prompt: str, concept: str) -> Optional[str]:
    """
    Generate image using Stable Diffusion.
    
    Args:
        prompt: The prompt to use for image generation
        concept: The original concept (for filename)
        
    Returns:
        str: Path to saved image, or None if generation failed
    """
    try:
        if pipeline is None:
            logger.error("Pipeline not initialized")
            return None
        
        logger.info("Generating image with Stable Diffusion...")
        
        with torch.no_grad():
            image = pipeline(
                prompt,
                height=768,
                width=1024,
                num_inference_steps=50,
                guidance_scale=7.5
            ).images[0]
        
        # Save image
        filename = f"{concept.lower().replace(' ', '_').replace('/', '_')}_{str(uuid.uuid4())[:8]}.png"
        filepath = DIAGRAMS_DIR / filename
        image.save(filepath)
        
        logger.info(f"Image saved: {filepath}")
        return f"/static/diagrams/{filename}"
    
    except Exception as e:
        logger.error(f"Image generation failed: {e}", exc_info=True)
        return None


def _generate_mermaid_fallback(concept: str) -> str:
    """
    Generate a Mermaid diagram as fallback.
    
    Args:
        concept: The concept to diagram
        
    Returns:
        str: Mermaid diagram code
    """
    try:
        logger.info(f"Generating Mermaid diagram for: {concept}")
        
        # Try to get Mermaid code from Ollama (with short timeout)
        try:
            response = requests.post(
                f"{OLLAMA_URL}/api/generate",
                json={
                    "model": "mistral",
                    "prompt": f"Create a Mermaid diagram for: {concept}. Use graph TD or graph LR. Just the Mermaid code, starting with 'graph'. No markdown blocks.",
                    "stream": False
                },
                timeout=5  # Reduced timeout - fail fast if Ollama is slow
            )
            
            if response.status_code == 200:
                mermaid_code = response.json().get("response", "").strip()
                if mermaid_code.startswith("graph"):
                    logger.info(f"Mermaid code generated: {mermaid_code[:100]}...")
                    return mermaid_code
        except requests.exceptions.Timeout:
            logger.warning(f"Ollama Mermaid request timed out (>5s) for: {concept}")
            logger.warning("Using simple Mermaid structure instead")
        except Exception as e:
            logger.warning(f"Failed to get Mermaid from Ollama: {e}")
        
        # Fallback simple Mermaid
        logger.info("Using simple fallback Mermaid structure")
        return _simple_mermaid_diagram(concept)
    
    except Exception as e:
        logger.error(f"Error generating Mermaid: {e}")
        return _simple_mermaid_diagram(concept)


def _simple_mermaid_diagram(concept: str) -> str:
    """Generate a simple Mermaid diagram structure."""
    safe_concept = concept.replace('"', "'").replace('\n', ' ')
    return f"""graph TD
    A["Start: {safe_concept}"]
    B["Understanding"]
    C["Application"]
    D["Result"]
    
    A --> B
    B --> C
    C --> D
    
    style A fill:#e1f5ff
    style D fill:#c8e6c9"""


# ==================== MAIN ENDPOINT ====================

def generate_diagram(concept: str) -> Dict:
    """
    Generate a diagram for the given concept.
    
    Process:
    1. Validate concept
    2. Enhance prompt with Ollama
    3. Generate image with Stable Diffusion
    4. If image fails, generate Mermaid fallback
    
    Args:
        concept: The concept to diagram
        
    Returns:
        dict: Result with status, concept, and either image_url or mermaid_code
    """
    try:
        if not concept or not concept.strip():
            raise ValueError("Concept cannot be empty")
        
        concept = concept.strip()
        timestamp = datetime.utcnow().isoformat()
        
        # Step 1: Get enhanced prompt from Ollama
        enhanced_prompt = _get_enhanced_prompt(concept)
        
        # Step 2: Try to generate image
        if pipeline is not None:
            image_url = _generate_image(enhanced_prompt, concept)
            if image_url:
                return {
                    "status": "success",
                    "concept": concept,
                    "image_url": image_url,
                    "message": "Diagram generated successfully",
                    "timestamp": timestamp,
                    "device": current_device
                }
        else:
            logger.info("Stable Diffusion not available, using Mermaid fallback")
        
        # Step 3: Fallback to Mermaid
        mermaid_code = _generate_mermaid_fallback(concept)
        return {
            "status": "fallback",
            "concept": concept,
            "mermaid_code": mermaid_code,
            "message": "Diagram generated as Mermaid (image unavailable)",
            "timestamp": timestamp,
            "type": "mermaid"
        }
    
    except Exception as e:
        logger.error(f"Error in generate_diagram: {e}", exc_info=True)
        return {
            "status": "error",
            "concept": concept,
            "message": f"Failed to generate diagram: {str(e)}"
        }
