# Diagram Generation System - Quick Start Guide

## Overview
The diagram generation system is now fully integrated into your Multimodal Concept Explainer. It provides:

- **Free Image Generation**: Uses Stable Diffusion v1.5 model (no paid APIs)
- **Smart Prompt Enhancement**: Ollama integration automatically improves prompts for educational diagrams
- **Fallback Diagrams**: Mermaid-based diagrams if image generation fails
- **GPU Support**: Automatic GPU detection and fallback to CPU

## Starting the Server

```bash
# Navigate to the project directory
cd c:\multimodal-concept-explainer

# Make sure Ollama is running (in another terminal)
# You should have started: ollama serve

# Start the FastAPI server
uvicorn main:app --reload
```

The server will start at: `http://localhost:8000`

## API Endpoints

### 1. Health Check
```bash
curl http://localhost:8000/health
```

Response includes diagram generator status with device info.

### 2. Generate Diagram (NEW)
```bash
curl -X POST http://localhost:8000/generate-diagram \
  -H "Content-Type: application/json" \
  -d '{"concept": "Photosynthesis"}'
```

**Request Body:**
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
  "timestamp": "2024-01-15T10:30:45.123456",
  "device": "cuda"
}
```

**Fallback Response (206) - Mermaid instead of image:**
```json
{
  "status": "partial",
  "concept": "Photosynthesis",
  "mermaid_code": "graph TD\n  A[Light Energy] --> B[Water]\n  B --> C[Glucose]",
  "message": "Generated as Mermaid diagram (image generation unavailable)",
  "timestamp": "2024-01-15T10:30:45.123456",
  "type": "mermaid"
}
```

**Error Response (500):**
```json
{
  "status": "error",
  "concept": "Photosynthesis",
  "message": "Error description here",
  "timestamp": "2024-01-15T10:30:45.123456"
}
```

### 3. Other Endpoints (Existing)
- `GET /` - API information with endpoint listing
- `GET /health` - Server health status
- `POST /upload` - Upload PDF documents
- `POST /ask` - Ask questions about documents
- `POST /generate-quiz` - Generate quiz questions

## Testing the API

Use the provided test script:

```bash
# In one terminal, start the server
uvicorn main:app --reload

# In another terminal, run tests
python test_api.py
```

The test script validates:
- Health endpoint and diagram generator status
- Root endpoint includes /generate-diagram
- Diagram generation with sample concept

## Frontend Integration

### VoiceQA Component (if using voice)

```javascript
// In frontend/src/components/VoiceQA.jsx
const generateDiagram = async (concept) => {
  try {
    const response = await fetch('http://localhost:8000/generate-diagram', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ concept })
    });

    const data = await response.json();
    
    if (data.status === 'success' && data.image_url) {
      // Display image
      return data.image_url;
    } else if (data.status === 'partial' && data.mermaid_code) {
      // Render Mermaid diagram
      return renderMermaid(data.mermaid_code);
    }
  } catch (error) {
    console.error('Diagram generation failed:', error);
  }
};
```

### Diagram Component

```javascript
// In frontend/src/components/Diagram.jsx
import { useEffect, useState } from 'react';

export default function Diagram({ concept }) {
  const [diagramUrl, setDiagramUrl] = useState(null);
  const [mermaidCode, setMermaidCode] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (concept) {
      generateDiagram();
    }
  }, [concept]);

  const generateDiagram = async () => {
    setLoading(true);
    try {
      const response = await fetch('http://localhost:8000/generate-diagram', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ concept })
      });

      const data = await response.json();

      if (data.image_url) {
        setDiagramUrl(data.image_url);
        setMermaidCode(null);
      } else if (data.mermaid_code) {
        setMermaidCode(data.mermaid_code);
        setDiagramUrl(null);
      }
    } catch (error) {
      console.error('Error generating diagram:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) return <div>Generating diagram...</div>;
  if (diagramUrl) return <img src={diagramUrl} alt={concept} />;
  if (mermaidCode) return <div className="mermaid">{mermaidCode}</div>;
  return null;
}
```

## How the System Works

### Prompt Enhancement Flow
1. **User requests diagram**: "Photosynthesis"
2. **Ollama Enhancement**: System sends to Ollama: "Create an educational diagram prompt for: Photosynthesis"
3. **Ollama Response**: Returns enhanced prompt like: "educational scientific diagram of photosynthesis, white background, showing light-dependent and light-independent reactions, labeled arrows, textbook style illustration, high resolution"
4. **Stable Diffusion**: Generates image using enhanced prompt
5. **Save & Return**: Image saved to `./static/diagrams/` and URL returned to client

### Fallback Chain
- **Attempt 1**: Image generation with Stable Diffusion
- **Attempt 2**: If Stable Diffusion fails, Mermaid diagram using Ollama
- **Attempt 3**: If Ollama fails, simple fallback Mermaid structure

## File Locations

- **Generated Diagrams**: `./static/diagrams/` (PNG files with unique IDs)
- **Generator Module**: `./diagram_generator.py` (453 lines)
- **Main API**: `./main.py` (includes /generate-diagram endpoint)
- **Test Script**: `./test_api.py`

## Performance Notes

### First Run
- 🕐 Initial model load: 30-60 seconds (Stable Diffusion downloads ~4GB)
- ⚡ Subsequent runs: 5-10 seconds per diagram

### GPU vs CPU
- **GPU (CUDA)**: ~5-10 seconds per image
- **CPU**: ~30-60 seconds per image
- System automatically detects and uses GPU if available

### Memory Requirements
- Minimum: 8GB RAM
- Recommended: 12GB RAM with GPU
- With GPU: 4GB+ VRAM recommended

## Requirements Met

✓ **FREE**: No paid APIs (Ollama, Stable Diffusion, Mermaid all free)
✓ **Educational**: Prompts tailored for learning diagrams
✓ **Reliable**: Fallback chain ensures always returns diagram
✓ **Fast**: GPU-optimized with smart caching
✓ **Production-ready**: Error handling, logging, CORS support

## Troubleshooting

### Issue: "Cannot connect to Ollama"
```
Solution: Make sure Ollama is running on http://localhost:11434
Command: ollama serve (in another terminal)
```

### Issue: "CUDA out of memory"
```
Solution: The system automatically falls back to CPU
If still failing, close other GPU applications
```

### Issue: "Model loading takes too long"
```
Solution: This is normal on first run (30-60 sec)
Subsequent requests are much faster (5-10 sec)
```

### Issue: "ModuleNotFoundError: No module named 'diffusers'"
```
Solution: Run: pip install diffusers torch torchvision safetensors
```

## Examples

### Request 1: Biology
```bash
curl -X POST http://localhost:8000/generate-diagram \
  -H "Content-Type: application/json" \
  -d '{"concept": "Cellular respiration cycle"}'
```

### Request 2: Chemistry
```bash
curl -X POST http://localhost:8000/generate-diagram \
  -H "Content-Type: application/json" \
  -d '{"concept": "Water molecule structure"}'
```

### Request 3: Physics
```bash
curl -X POST http://localhost:8000/generate-diagram \
  -H "Content-Type: application/json" \
  -d '{"concept": "Newton third law of motion"}'
```

## Next Steps

1. ✓ **Verify Installation**: Run `python test_api.py`
2. **Connect Frontend**: Update your React components to call `/generate-diagram`
3. **Customize Prompts**: Edit diagram_generator.py line ~120 to modify educational prompt template
4. **Monitor Performance**: Check logs for generation times and memory usage

---

**Ready to generate diagrams!** Start the server and enjoy your enhanced Multimodal Concept Explainer! 🎨
