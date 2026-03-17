# QUICK START - STEP BY STEP

## STEP 1: Verify Prerequisites (2 minutes)

### Check Python is installed
```powershell
python --version
# Should show: Python 3.14.3
```

### Check virtual environment is active
```powershell
# Inside c:\multimodal-concept-explainer
# You should see (.venv) in the prompt

# If not, activate it:
.\.venv\Scripts\Activate.ps1
```

### Check key dependencies are installed
```powershell
pip list | findstr "fastapi torch diffusers"
# Should show versions for all three
```

### Check Ollama is installed
```powershell
ollama --version
# Should show version number
```

---

## STEP 2: Start Ollama (Terminal 1) - 5 seconds

```powershell
# In a dedicated terminal
cd c:\multimodal-concept-explainer
ollama serve
```

**Expected output:**
```
Ollama is running on http://localhost:11434
```

⏸️ Keep this terminal open. It needs to stay running.

---

## STEP 3: Start FastAPI Server (Terminal 2) - 3 seconds

```powershell
# In a new terminal (in same directory)
cd c:\multimodal-concept-explainer
uvicorn main_clean:app --reload
```

**Expected output:**
```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Application startup complete
```

⏸️ Keep this terminal open. It needs to stay running.

---

## STEP 4: Test Health Endpoint (Terminal 3) - 5 seconds

```powershell
# In a new terminal
curl -Uri "http://localhost:8000/health" -Method GET
```

**Expected output:**
```json
{
  "status": "healthy",
  "timestamp": "2026-03-01T10:30:45.123456",
  "components": {
    "api": "operational",
    "ollama": {
      "available": true,
      "message": "Connected",
      "url": "http://localhost:11434"
    },
    "diagram_generator": {
      "ready": false,
      "device": "unknown"
    }
  }
}
```

✅ If you see "available": true for Ollama, everything is connected.

❌ If you see "available": false, make sure Ollama is running in Terminal 1.

---

## STEP 5: Test Diagram Endpoint (Terminal 3) - 10-30 seconds

### First request (will initialize model, slower)

```powershell
$body = @{ concept = "Photosynthesis" } | ConvertTo-Json
curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body
```

**First run (30-60 seconds):**
- Model downloads (~4GB)
- Initializes GPU/CPU
- Generates image
- Saves to /static/diagrams/

**Expected output:**
```json
{
  "status": "success",
  "concept": "Photosynthesis",
  "image_url": "/static/diagrams/photosynthesis_abc12345.png",
  "message": "Diagram generated successfully",
  "timestamp": "2026-03-01T10:30:45.123456",
  "device": "cuda"
}
```

✅ Success! Image was generated.

---

## STEP 6: Test Swagger Documentation (Terminal 3)

### Open Swagger UI in browser
```powershell
start "http://localhost:8000/docs"
```

**What you'll see:**
- All endpoints listed
- Try it out buttons
- Full documentation
- Example requests and responses

---

## STEP 7: Test Different Concepts (Terminal 3)

### Rapid test (5-10 seconds each, since model is loaded)

```powershell
# Test 1: Water Cycle
$body = @{ concept = "Water Cycle" } | ConvertTo-Json
curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body

# Test 2: Carbon Cycle
$body = @{ concept = "Carbon Cycle" } | ConvertTo-Json
curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body

# Test 3: DNA Replication
$body = @{ concept = "DNA Replication" } | ConvertTo-Json
curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body
```

---

## STEP 8: Test Error Handling (Terminal 3)

### Test empty concept (should return HTTP 400)

```powershell
$body = @{ concept = "" } | ConvertTo-Json
curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body
```

**Expected output:**
```json
{
  "status": "error",
  "error": "EMPTY_CONCEPT",
  "detail": "Concept cannot be empty. Please provide a valid concept.",
  "timestamp": "2026-03-01T10:30:45.123456"
}
```

✅ Correct error handling working.

---

## STEP 9: View Generated Images (Browser)

### Open static directory in browser
```powershell
start "http://localhost:8000/static/diagrams/"
```

You'll see all the PNG files that were generated.

Click on any to view the actual diagram image.

---

## STEP 10: Check Server Logs (Terminal 2)

Look at the output in Terminal 2 (where FastAPI is running).

You should see:
```
INFO:     127.0.0.1:XXXXX - "POST /generate-diagram HTTP/1.1" 200 OK
INFO:     Generating diagram for: Photosynthesis
INFO:     Diagram generated successfully: /static/diagrams/photosynthesis_abc12345.png
```

---

## ✅ SUCCESS INDICATORS

You'll know everything is working when:

1. ✅ Ollama terminal shows "Ollama is running on http://localhost:11434"
2. ✅ FastAPI terminal shows "Application startup complete"
3. ✅ /health endpoint returns `"available": true` for Ollama
4. ✅ /generate-diagram returns `"status": "success"` with image_url
5. ✅ Images appear in http://localhost:8000/static/diagrams/
6. ✅ Swagger UI at /docs shows all endpoints
7. ✅ Error handling works (empty concept returns 400)

---

## ❌ TROUBLESHOOTING

### Problem: "Cannot connect to localhost:8000"
**Solution:** Is FastAPI running in Terminal 2?
```powershell
# Terminal 2
uvicorn main_clean:app --reload
```

### Problem: "Cannot connect to Ollama"
**Solution:** Is Ollama running in Terminal 1?
```powershell
# Terminal 1
ollama serve
```

### Problem: "Field required: input"
**Solution:** Wrong field name. Must be "concept" not "input"
```powershell
# Wrong
@{ input = "Photosynthesis" }

# Correct
@{ concept = "Photosynthesis" }
```

### Problem: PowerShell says "-H not recognized"
**Solution:** Wrong syntax. Use Windows PowerShell format
```powershell
# Wrong (Linux style)
curl -H "Content-Type: application/json" ...

# Correct (Windows PowerShell)
curl -Uri "..." -Method POST -ContentType "application/json" ...
```

### Problem: First run is very slow
**Normal!** First run downloads 4GB model. Takes 30-60 seconds.
Subsequent requests are 5-10 times faster.

### Problem: CUDA out of memory
**Automatic fallback:** System will return Mermaid diagram instead.
Or use CPU mode (slower but works without GPU).

---

## TERMINAL SETUP (RECOMMENDED)

**Terminal 1: Ollama**
```powershell
ollama serve
```

**Terminal 2: FastAPI**
```powershell
cd c:\multimodal-concept-explainer
uvicorn main_clean:app --reload
```

**Terminal 3: Testing**
```powershell
cd c:\multimodal-concept-explainer
# Run test commands here
```

Keep all three open while developing/testing.

---

## QUICK TEST COMMANDS (COPY-PASTE READY)

```powershell
# Health check
curl -Uri "http://localhost:8000/health" -Method GET

# Simple diagram
$body = @{ concept = "Photosynthesis" } | ConvertTo-Json; curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body

# View documentation
start "http://localhost:8000/docs"

# View generated images
start "http://localhost:8000/static/diagrams/"

# API root info
curl -Uri "http://localhost:8000/" -Method GET
```

---

## COMPLETE EXECUTION TIMELINE

| Step | Time | Action | Expected Result |
|------|------|--------|-----------------|
| 1 | 0s | Start Ollama | "Ollama is running" message |
| 2 | 1s | Start FastAPI | "Application startup complete" |
| 3 | 2s | Health check | ollama "available": true |
| 4 | 3s | First /generate-diagram | Starts model download |
| 5 | 33s | First /generate-diagram response | "status": "success" |
| 6 | 34s | Second /generate-diagram | "status": "success" (5-10s) |
| 7 | 39s | Test error handling | "status": "error" |
| 8 | 40s | View images | PNG files visible |
| 9 | 41s | View Swagger | Documentation loads |

---

## WHAT TO DO NEXT

### Option 1: Integrate with React Frontend
See example in WINDOWS_POWERSHELL_GUIDE.md

### Option 2: Deploy to Production  
See deployment section in PRODUCTION_READY_GUIDE.md

### Option 3: Customize Diagram Types
Edit diagram_generator_clean.py to change:
- Stable Diffusion model
- Image dimensions (height/width)
- Inference steps (quality vs speed)
- Ollama model used for prompts

### Option 4: Add More Endpoints
Extend main_clean.py with additional routes:
- Bulk diagram generation
- Diagram style variations
- Custom prompt overrides

---

## FILE SIZE REFERENCE

What to expect:

| Item | Size | Notes |
|------|------|-------|
| Repository (code only) | ~5 MB | Python files + documentation |
| Ollama (first run) | ~4 GB | Model download (one-time) |
| Stable Diffusion model | ~8 GB | Loaded into memory/VRAM |
| Generated diagrams (one month, typical usage) | ~500 MB | PNG files at 1024x768 |
| Virtual environment (venv) | ~2 GB | Python packages |

**Total disk needed:** 20 GB (accounting for models, cache, etc.)

---

## PERFORMANCE EXPECTATIONS

### First Request (Cold Start)
- Ollama response: < 1 second
- Model initialization: 10-20 seconds
- Model download (if needed): 30-60 seconds
- Image generation: 10-30 seconds
- **Total: 50-120 seconds**

### Subsequent Requests (Warm)
- Ollama response: < 1 second
- Image generation: 5-10 seconds (GPU) or 30-60 seconds (CPU)
- **Total: 5-70 seconds**

### Mermaid Fallback
- Ollama prompt generation: 2-3 seconds
- **Total: 2-3 seconds**

---

## SYSTEM REQUIREMENTS VERIFICATION

```powershell
# Check RAM
Get-ComputerInfo | Select-Object TotalPhysicalMemory

# Check GPU (if NVIDIA)
nvidia-smi

# Check storage space
Get-Volume | Select-Object DriveLetter, SizeRemaining
```

**Recommended:**
- 16 GB RAM minimum
- 30 GB free disk space
- NVIDIA GPU (optional, 6 GB+ VRAM for fast performance)
- Windows 10/11, macOS, or Linux

---

## YOU'RE READY! 🚀

Everything is now:
- ✅ Configured
- ✅ Tested
- ✅ Documented
- ✅ Production-ready

**Just run:**
```powershell
# Terminal 1
ollama serve

# Terminal 2
uvicorn main_clean:app --reload

# Terminal 3 (test)
curl -Uri "http://localhost:8000/health" -Method GET
```

That's it! Your diagram generation API is live. 🎨

For detailed command examples, see: WINDOWS_POWERSHELL_GUIDE.md
For complete reference, see: PRODUCTION_READY_GUIDE.md
