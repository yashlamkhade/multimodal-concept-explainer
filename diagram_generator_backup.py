"""
Diagram Generation Module for Multimodal Concept Explainer.
Generates educational diagrams using Stable Diffusion (free) or Mermaid fallback.
Fully GPU/CPU compatible with persistent model loading for performance.
"""

import logging
import torch
import requests
import uuid
import json
from pathlib import Path
from typing import Dict, Optional, Tuple
from datetime import datetime
from PIL import Image
import io

# Configure logging
logger = logging.getLogger(__name__)

# Paths
DIAGRAMS_DIR = Path("./static/diagrams")
OLLAMA_BASE_URL = "http://localhost:11434"

# Model configuration
STABLE_DIFFUSION_MODEL = "runwayml/stable-diffusion-v1-5"

# Global model instance (loaded once at startup)
diffusion_pipeline = None
device = None
is_gpu_available = False


def initialize_diagram_generator():
    """
    Initialize the diagram generator on startup.
    Loads Stable Diffusion model once and detects GPU availability.
    Call this once when the application starts.
    
    Returns:
        Dict: Status information about initialization
    """
    global diffusion_pipeline, device, is_gpu_available
    
    try:
        # Ensure diagrams directory exists
        DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
        logger.info(f"Diagrams directory: {DIAGRAMS_DIR}")
        
        # Detect GPU availability
        is_gpu_available = torch.cuda.is_available()
        device = "cuda" if is_gpu_available else "cpu"
        logger.info(f"Device selected: {device.upper()}")
        
        if is_gpu_available:
            gpu_name = torch.cuda.get_device_name(0)
            logger.info(f"GPU detected: {gpu_name}")
        else:
            logger.warning("GPU not available. Using CPU (slower generation)")
        
        # Load Stable Diffusion model
        logger.info(f"Loading Stable Diffusion model: {STABLE_DIFFUSION_MODEL}")
        logger.info("This may take a few minutes on first run (model download)...")
        
        from diffusers import StableDiffusionPipeline
        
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
        logger.error(error_msg)
        return {
            "status": "error",
            "message": error_msg,
            "fallback": "Using Mermaid.js diagrams instead"
        }


def _generate_diagram_prompt_with_ollama(concept: str) -> str:
    """
    Use Ollama to generate a detailed educational diagram prompt.
    Ensures diagrams are clean, educational, and well-labeled.
    
    Args:
        concept (str): The concept to create a diagram for
        
    Returns:
        str: Enhanced prompt for Stable Diffusion
        
    Raises:
        ConnectionError: If Ollama is not running
    """
    try:
        logger.debug(f"Generating diagram prompt for concept: {concept}")
        
        # Create system prompt for Ollama
        system_prompt = f"""You are an expert at creating educational diagram prompts for AI image generation.
Create a detailed, specific prompt for generating a scientific/educational diagram about: {concept}

Requirements:
- Describe a clear, labeled diagram
- Include "white background"
- Include "labeled arrows" and "labels"
- Include "textbook style" or "scientific diagram"
- Include "high resolution"
- Be specific about what should be shown
- Keep it under 77 tokens (single sentence if possible)

Output ONLY the diagram prompt, nothing else."""
        
        payload = {
            "model": "mistral",
            "prompt": system_prompt,
            "stream": False
        }
        
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json=payload,
            timeout=30
        )
        
        if response.status_code != 200:
            logger.warning(f"Ollama returned status {response.status_code}")
            # Fallback to default prompt
            return _get_default_diagram_prompt(concept)
        
        response_data = response.json()
        diagram_prompt = response_data.get("response", "").strip()
        
        if not diagram_prompt:
            logger.warning("Empty response from Ollama")
            return _get_default_diagram_prompt(concept)
        
        logger.debug(f"Generated prompt: {diagram_prompt}")
        return diagram_prompt
        
    except requests.ConnectionError:
        logger.warning("Ollama not running. Using default prompt template.")
        return _get_default_diagram_prompt(concept)
    except Exception as e:
        logger.warning(f"Error generating prompt with Ollama: {str(e)}")
        return _get_default_diagram_prompt(concept)


def _get_default_diagram_prompt(concept: str) -> str:
    """
    Fallback prompt template if Ollama is not available.
    
    Args:
        concept (str): The concept to diagram
        
    Returns:
        str: Educational diagram prompt
    """
    prompt = (
        f"Educational scientific diagram of {concept}, "
        "white background, labeled arrows, textbook style, "
        "high resolution, clear labels, professional diagram"
    )
    return prompt


def generate_diagram(concept: str) -> Dict:
    """
    Generate an educational diagram for a given concept.
    Uses Ollama for prompt generation, then Stable Diffusion for image creation.
    Includes automatic fallback to Mermaid.js if image generation fails.
    
    Args:
        concept (str): The concept to create a diagram for (e.g., "Photosynthesis")
        
    Returns:
        Dict: {
            "status": "success" | "error" | "fallback",
            "concept": str,
            "image_url": str (if success),
            "mermaid_code": str (if fallback),
            "message": str,
            "timestamp": str,
            "device": str (GPU/CPU)
        }
    """
    try:
        # Validate input
        if not concept or not isinstance(concept, str):
            return {
                "status": "error",
                "message": "Concept must be a non-empty string",
                "concept": concept
            }
        
        concept = concept.strip()
        if len(concept) > 100:
            return {
                "status": "error",
                "message": "Concept name too long (max 100 characters)",
                "concept": concept
            }
        
        logger.info(f"Generating diagram for concept: {concept}")
        
        # Check if model is loaded
        if diffusion_pipeline is None:
            logger.error("Diagram generator not initialized")
            return {
                "status": "error",
                "message": "Diagram generator not initialized. Call initialize_diagram_generator() first.",
                "concept": concept
            }
        
        # Step 1: Generate enhanced prompt with Ollama
        logger.debug("Step 1: Generating diagram prompt with Ollama")
        enhanced_prompt = _generate_diagram_prompt_with_ollama(concept)
        logger.debug(f"Enhanced prompt: {enhanced_prompt}")
        
        # Step 2: Generate image with Stable Diffusion
        logger.debug("Step 2: Generating image with Stable Diffusion")
        try:
            image = diffusion_pipeline(
                prompt=enhanced_prompt,
                num_inference_steps=50,  # More steps = higher quality but slower
                guidance_scale=7.5,      # Higher = follows prompt better
                height=512,
                width=512,
                generator=torch.Generator(device=device).manual_seed(42)
            ).images[0]
            
            logger.debug("Image generated successfully")
            
        except RuntimeError as e:
            if "out of memory" in str(e).lower():
                logger.error("GPU out of memory. Falling back to Mermaid.js")
                return _generate_mermaid_fallback(concept)
            raise
        
        # Step 3: Save image to static directory
        logger.debug("Step 3: Saving image to disk")
        filename = _save_diagram_image(image, concept)
        image_url = f"/static/diagrams/{filename}"
        
        return {
            "status": "success",
            "concept": concept,
            "image_url": image_url,
            "message": f"Diagram generated successfully",
            "timestamp": datetime.now().isoformat(),
            "device": device.upper(),
            "model": STABLE_DIFFUSION_MODEL
        }
        
    except Exception as e:
        logger.error(f"Error generating diagram: {str(e)}")
        logger.warning("Falling back to Mermaid.js diagram")
        
        # Fallback to Mermaid.js
        return _generate_mermaid_fallback(concept)


def _save_diagram_image(image: Image.Image, concept: str) -> str:
    """
    Save generated image to static directory with unique filename.
    
    Args:
        image (PIL.Image): Generated image
        concept (str): Concept name for filename
        
    Returns:
        str: Filename of saved image
        
    Raises:
        Exception: If image save fails
    """
    try:
        # Create filename
        safe_concept = concept.lower().replace(" ", "_")[:30]
        unique_id = str(uuid.uuid4())[:8]
        filename = f"diagram_{safe_concept}_{unique_id}.png"
        filepath = DIAGRAMS_DIR / filename
        
        # Save image
        image.save(filepath, "PNG")
        logger.info(f"Image saved: {filepath}")
        
        return filename
        
    except Exception as e:
        logger.error(f"Error saving image: {str(e)}")
        raise


def _generate_mermaid_fallback(concept: str) -> Dict:
    """
    Fallback method: Generate Mermaid.js diagram code.
    Used when Stable Diffusion is unavailable or fails.
    
    Args:
        concept (str): The concept to diagram
        
    Returns:
        Dict: Response with Mermaid.js code
    """
    try:
        logger.info(f"Generating Mermaid.js fallback diagram for: {concept}")
        
        # Generate Mermaid prompt with Ollama
        mermaid_prompt = f"""Create a Mermaid.js diagram code for educational concept: {concept}
        
Requirements:
- Use graph TD (top-down) or similar
- Include clear labeled nodes
- Include arrows showing relationships
- Be educational and clear
- Make it suitable for a textbook

Output ONLY the Mermaid code, no explanation.
Start with 'graph TD' or similar."""
        
        payload = {
            "model": "mistral",
            "prompt": mermaid_prompt,
            "stream": False
        }
        
        try:
            response = requests.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json=payload,
                timeout=30
            )
            
            if response.status_code == 200:
                response_data = response.json()
                mermaid_code = response_data.get("response", "").strip()
                
                if mermaid_code:
                    return {
                        "status": "fallback",
                        "concept": concept,
                        "mermaid_code": mermaid_code,
                        "message": "Generated Mermaid.js diagram (Stable Diffusion unavailable)",
                        "timestamp": datetime.now().isoformat(),
                        "type": "mermaid"
                    }
        except:
            pass
        
        # Ultimate fallback: Generate simple Mermaid diagram
        logger.warning("Using ultimate fallback Mermaid diagram")
        simple_mermaid = _generate_simple_mermaid(concept)
        
        return {
            "status": "fallback",
            "concept": concept,
            "mermaid_code": simple_mermaid,
            "message": "Generated simple Mermaid.js diagram",
            "timestamp": datetime.now().isoformat(),
            "type": "mermaid"
        }
        
    except Exception as e:
        logger.error(f"Error generating fallback diagram: {str(e)}")
        return {
            "status": "error",
            "concept": concept,
            "message": f"Failed to generate diagram: {str(e)}",
            "timestamp": datetime.now().isoformat()
        }


def _generate_simple_mermaid(concept: str) -> str:
    """
    Generate a simple Mermaid.js diagram structure.
    Ultimate fallback when everything else fails.
    
    Args:
        concept (str): The concept
        
    Returns:
        str: Simple Mermaid diagram code
    """
    concept_clean = concept.strip()
    
    # Create simple hierarchical diagram
    mermaid_code = f"""graph TD
    A["{concept_clean}"] --> B["Definition & Overview"]
    A --> C["Key Components"]
    A --> D["Process/Function"]
    A --> E["Applications"]
    
    B --> B1["Main Characteristics"]
    C --> C1["Component 1"]
    C --> C2["Component 2"]
    D --> D1["Step 1"]
    D --> D2["Step 2"]
    E --> E1["Practical Uses"]"""
    
    return mermaid_code


def is_diagram_generator_ready() -> bool:
    """
    Check if diagram generator is ready to use.
    
    Returns:
        bool: True if model is loaded, False otherwise
    """
    return diffusion_pipeline is not None


def get_device_info() -> Dict:
    """
    Get information about the device being used.
    
    Returns:
        Dict: Device information
    """
    return {
        "device": device.upper() if device else "unknown",
        "gpu_available": is_gpu_available,
        "gpu_name": torch.cuda.get_device_name(0) if is_gpu_available else None,
        "model_loaded": diffusion_pipeline is not None,
        "model": STABLE_DIFFUSION_MODEL
    }
