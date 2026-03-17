# Windows PowerShell Testing Guide - Diagram Generation API

## Prerequisites

Make sure you have started Ollama in a separate terminal:
```powershell
ollama serve
```

## Starting the Server

```powershell
cd c:\multimodal-concept-explainer
uvicorn main_clean:app --reload
```

Server will start at: `http://localhost:8000`

---

## WINDOWS POWERSHELL CURL COMMANDS (Correct!)

### 1. Health Check
```powershell
curl -Uri "http://localhost:8000/health" -Method GET
```

### 2. Generate Diagram (Single Line)
```powershell
$body = @{ concept = "Photosynthesis" } | ConvertTo-Json; curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body
```

### 3. Generate Diagram (Multi-line - Cleaner)
```powershell
$body = @{
    concept = "Water Cycle"
} | ConvertTo-Json

curl -Uri "http://localhost:8000/generate-diagram" `
  -Method POST `
  -ContentType "application/json" `
  -Body $body
```

### 4. Generate Diagram (Using Invoke-WebRequest - Alternative)
```powershell
$body = @{ concept = "Photosynthesis" } | ConvertTo-Json

Invoke-WebRequest `
  -Uri "http://localhost:8000/generate-diagram" `
  -Method POST `
  -ContentType "application/json" `
  -Body $body | Select-Object -ExpandProperty Content | ConvertFrom-Json | ConvertTo-Json
```

### 5. Test Different Concepts
```powershell
# Concept 1
$body = @{ concept = "Carbon Cycle" } | ConvertTo-Json; curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body

# Concept 2
$body = @{ concept = "DNA Replication" } | ConvertTo-Json; curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body

# Concept 3
$body = @{ concept = "Brain Anatomy" } | ConvertTo-Json; curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body
```

### 6. Check Swagger Documentation
```powershell
# Auto-opens Swagger UI documentation
start "http://localhost:8000/docs"
```

### 7. Check API Root Endpoint
```powershell
curl -Uri "http://localhost:8000/" -Method GET
```

---

## Understanding the Response

### Success Response (Status 200)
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

**What it means:**
- `status`: Operation was successful
- `device`: Used GPU (cuda) or CPU
- `image_url`: Download the image from this URL
- `timestamp`: When it was generated

### Fallback Response (Status 206)
```json
{
  "status": "fallback",
  "concept": "Photosynthesis",
  "mermaid_code": "graph TD\n  A[Light] --> B[Water]\n  B --> C[Glucose]",
  "message": "Diagram generated as Mermaid (image unavailable)",
  "timestamp": "2026-03-01T10:30:45.123456",
  "diagram_type": "mermaid"
}
```

**What it means:**
- Image generation isn't available
- Use the `mermaid_code` to render a diagram instead
- In frontend: `<div class="mermaid">${mermaid_code}</div>` with mermaid.js

### Error Response (Status 400 or 503)
```json
{
  "status": "error",
  "error": "OLLAMA_UNAVAILABLE",
  "detail": "Cannot connect to Ollama. Make sure it's running: ollama serve",
  "timestamp": "2026-03-01T10:30:45.123456"
}
```

**What it means:**
- Something went wrong
- `error`: Error code
- `detail`: Human-readable message

---

## Troubleshooting Windows PowerShell Issues

### Problem: `-H` not recognized

**Wrong (Linux style):**
```powershell
curl -H "Content-Type: application/json" -X POST -d '{"concept":"X"}' http://localhost:8000/generate-diagram
```

**Correct (Windows PowerShell):**
```powershell
$body = @{ concept = "X" } | ConvertTo-Json
curl -Uri "http://localhost:8000/generate-diagram" -Method POST -ContentType "application/json" -Body $body
```

### Problem: "Field required: input"

**Wrong request body:**
```json
{
  "input": "Photosynthesis"
}
```

**Correct request body:**
```json
{
  "concept": "Photosynthesis"
}
```

### Problem: Bad hostname error

**Issue:** Trying to connect to wrong address

**Solution:** Use `http://localhost:8000` or `http://127.0.0.1:8000`

```powershell
# Correct
curl -Uri "http://localhost:8000/health" -Method GET

# Also correct
curl -Uri "http://127.0.0.1:8000/health" -Method GET
```

### Problem: Connection refused

**Issue:** Server not running

**Solution:**
```powershell
# Terminal 1: Start Ollama
ollama serve

# Terminal 2: Start FastAPI
cd c:\multimodal-concept-explainer
uvicorn main_clean:app --reload

# Terminal 3: Run tests
curl -Uri "http://localhost:8000/health" -Method GET
```

### Problem: Ollama not found

**Issue:** Ollama isn't running

**Solution:**
```powershell
# In a new terminal:
ollama serve

# You should see:
# Ollama is running on http://localhost:11434
```

---

## Full Test Script (PowerShell)

Save this as `test_diagram_api.ps1`:

```powershell
# Test Diagram Generation API

Write-Host "========================================"
Write-Host "Testing Diagram Generation API"
Write-Host "=======================================" -ForegroundColor Green

# Test 1: Health Check
Write-Host "`n[TEST 1] Health Check" -ForegroundColor Cyan
$health = curl -Uri "http://localhost:8000/health" -Method GET
Write-Host "Response:" -ForegroundColor Yellow
$health.Content | ConvertFrom-Json | ConvertTo-Json

# Test 2: Root Endpoint
Write-Host "`n[TEST 2] Root Endpoint" -ForegroundColor Cyan
$root = curl -Uri "http://localhost:8000/" -Method GET
Write-Host "Response:" -ForegroundColor Yellow
$root.Content | ConvertFrom-Json | ConvertTo-Json

# Test 3: Generate Diagram
Write-Host "`n[TEST 3] Generate Diagram for 'Photosynthesis'" -ForegroundColor Cyan
$body = @{ concept = "Photosynthesis" } | ConvertTo-Json
$response = curl -Uri "http://localhost:8000/generate-diagram" `
  -Method POST `
  -ContentType "application/json" `
  -Body $body

Write-Host "Response:" -ForegroundColor Yellow
$response.Content | ConvertFrom-Json | ConvertTo-Json

# Test 4: Generate Diagram (Different Concept)
Write-Host "`n[TEST 4] Generate Diagram for 'Water Cycle'" -ForegroundColor Cyan
$body = @{ concept = "Water Cycle" } | ConvertTo-Json
$response = curl -Uri "http://localhost:8000/generate-diagram" `
  -Method POST `
  -ContentType "application/json" `
  -Body $body

Write-Host "Response:" -ForegroundColor Yellow
$response.Content | ConvertFrom-Json | ConvertTo-Json

# Test 5: Error Case - Empty Concept
Write-Host "`n[TEST 5] Error Case - Empty Concept" -ForegroundColor Cyan
$body = @{ concept = "" } | ConvertTo-Json
$response = curl -Uri "http://localhost:8000/generate-diagram" `
  -Method POST `
  -ContentType "application/json" `
  -Body $body

Write-Host "Response:" -ForegroundColor Yellow
$response.Content | ConvertFrom-Json | ConvertTo-Json

Write-Host "`nAll tests completed!" -ForegroundColor Green
```

Run it with:
```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
.\test_diagram_api.ps1
```

---

## Frontend Integration Example (React)

```javascript
// components/DiagramGenerator.jsx
import React, { useState } from 'react';

export default function DiagramGenerator() {
  const [concept, setConcept] = useState('');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleGenerate = async () => {
    if (!concept.trim()) {
      setError('Please enter a concept');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await fetch('http://localhost:8000/generate-diagram', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ concept })
      });

      const data = await response.json();

      if (data.status === 'success') {
        // Render image
        setResult({
          type: 'image',
          url: data.image_url,
          concept: data.concept
        });
      } else if (data.status === 'fallback') {
        // Render Mermaid
        setResult({
          type: 'mermaid',
          code: data.mermaid_code,
          concept: data.concept
        });
      } else {
        setError(data.detail || 'Unknown error');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <input
        value={concept}
        onChange={(e) => setConcept(e.target.value)}
        placeholder="Enter a concept..."
      />
      <button onClick={handleGenerate} disabled={loading}>
        {loading ? 'Generating...' : 'Generate Diagram'}
      </button>

      {error && <div style={{ color: 'red' }}>{error}</div>}

      {result?.type === 'image' && (
        <img src={result.url} alt={result.concept} />
      )}

      {result?.type === 'mermaid' && (
        <div className="mermaid">{result.code}</div>
      )}
    </div>
  );
}
```

---

## Common Test Concepts

```powershell
# Try these for testing:

$concepts = @(
    "Photosynthesis",
    "Water Cycle",
    "Carbon Cycle",
    "DNA Replication",
    "Cell Division",
    "Brain Anatomy",
    "Ecosystem Food Chain",
    "Rock Cycle",
    "Plate Tectonics",
    "Mitochondria Function"
)

foreach ($concept in $concepts) {
    Write-Host "Testing: $concept" -ForegroundColor Green
    $body = @{ concept = $concept } | ConvertTo-Json
    $response = curl -Uri "http://localhost:8000/generate-diagram" `
      -Method POST `
      -ContentType "application/json" `
      -Body $body
    
    $data = $response.Content | ConvertFrom-Json
    Write-Host "Status: $($data.status)" -ForegroundColor Cyan
    Write-Host ""
}
```

---

## Expected Performance

| Metric | Value | Notes |
|--------|-------|-------|
| Health check | < 1 sec | Just API status |
| First diagram (GPU) | 10-20 sec | Model initialization |
| Subsequent diagrams (GPU) | 5-10 sec | Cached model |
| Diagrams (CPU) | 30-60 sec | Slower but works |
| Mermaid fallback | 2-3 sec | Very fast |

---

## Key Points

✅ **Use `@{ concept = "X" }` format in PowerShell**
✅ **Convert to JSON with `| ConvertTo-Json`**
✅ **Use `-ContentType "application/json"`**
✅ **Use `-Uri` and `-Method` parameters**
✅ **Make sure Ollama is running first**
✅ **Don't use `-H` flag in Windows PowerShell**

❌ **Don't use Linux-style curl syntax**
❌ **Don't use backslashes without backticks**
❌ **Don't forget the pipe character `|`**
❌ **Don't forget `ConvertTo-Json`**

---

## Support

If you encounter issues:

1. Check Ollama is running: `curl -Uri "http://localhost:11434/api/tags" -Method GET`
2. Check FastAPI is running: `curl -Uri "http://localhost:8000/health" -Method GET`
3. Check request format: Must be `{ "concept": "..." }`
4. Check Swagger docs: Open `http://localhost:8000/docs` in browser
5. Check logs in the terminal where FastAPI is running

Enjoy your diagram generation API! 🎨
