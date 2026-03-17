# Quick Start Guide

## ⚡ 5-Minute Setup

### Prerequisites
- Python 3.8+
- Ollama ([download here](https://ollama.ai))

### Step 1: Start Ollama (in a new terminal)
```bash
ollama serve
```

### Step 2: In another terminal, clone/navigate to the project
```bash
cd multimodal-concept-explainer
```

### Step 3: Create virtual environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate
```

### Step 4: Install dependencies
```bash
pip install -r requirements.txt
```

### Step 5: Run the API
```bash
uvicorn main:app --reload
```

### Step 6: Access the API
- **Interactive Docs**: http://localhost:8000/docs
- **Alternative Docs**: http://localhost:8000/redoc

---

## Testing the API

### Using Swagger UI (Easiest)
1. Go to http://localhost:8000/docs
2. Click "Try it out" on each endpoint
3. Fill in parameters and execute

### Using cURL

**1. Check Health**
```bash
curl http://localhost:8000/health
```

**2. Upload PDF**
```bash
curl -X POST "http://localhost:8000/upload" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@example.pdf"
```

**3. Ask a Question**
```bash
curl -X POST "http://localhost:8000/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the main topic?"}'
```

**4. Generate Quiz**
```bash
curl -X POST "http://localhost:8000/generate-quiz?num_questions=5"
```

### Using Python
```python
import requests

# Upload PDF
with open("textbook.pdf", "rb") as f:
    files = {"file": f}
    response = requests.post("http://localhost:8000/upload", files=files)
    print(response.json())

# Ask question
response = requests.post(
    "http://localhost:8000/ask",
    json={"question": "What is photosynthesis?"}
)
print(response.json())

# Generate quiz
response = requests.post("http://localhost:8000/generate-quiz?num_questions=5")
print(response.json())
```

---

## What Each Endpoint Does

### POST /upload
**Uploads and processes a PDF**
- Extracts text from all pages
- Splits into overlapping chunks
- Generates embeddings for each chunk
- Stores in ChromaDB for retrieval
- Returns: Number of chunks created

### POST /ask
**Answers questions using the uploaded document**
- Embeds your question
- Finds top-3 most relevant chunks
- Sends question + context to LLM
- Returns: Answer + relevance scores

### POST /generate-quiz
**Creates multiple-choice questions**
- Retrieves document context
- Asks LLM to generate quiz questions
- Returns: 5 formatted questions with options

### GET /health
**Checks system status**
- Verifies all components are running
- Shows vector store size
- Returns: Status of embeddings, vector store, LLM

---

## Understanding the Process

### 📄 PDF Upload Flow
```
PDF Upload
    ↓
Text Extraction (PyPDF)
    ↓
Text Chunking (500 chars, with overlap)
    ↓
Embedding Generation (SentenceTransformers)
    ↓
ChromaDB Storage (Persistent)
```

### 💬 Question Answering Flow
```
User Question
    ↓
Generate Embedding (SentenceTransformers)
    ↓
Semantic Search in ChromaDB (top-3)
    ↓
Augment Prompt (question + context)
    ↓
Send to Ollama/Mistral
    ↓
Return Answer (with confidence scores)
```

### 📝 Quiz Generation Flow
```
Request Quiz
    ↓
Retrieve Document Context from ChromaDB
    ↓
Create Prompt for LLM
    ↓
Generate Questions via Ollama/Mistral
    ↓
Parse & Validate JSON
    ↓
Return Formatted Quiz
```

---

## Troubleshooting

### Issue: "Cannot connect to Ollama"
**Solution:**
```bash
# In a new terminal, start Ollama
ollama serve

# Check if mistral model is installed
ollama list

# If not, pull it
ollama pull mistral
```

### Issue: "Vector store is empty"
**Solution:**
- You need to upload a PDF first using `POST /upload`
- Wait for the processing to complete
- Then use `POST /ask`

### Issue: Slow responses
**Solutions:**
- Increase PC RAM (LLM inference is CPU-intensive)
- Use GPU if available: `ollama serve --gpu cuda`
- Upload smaller PDFs
- Reduce `top_k` parameter (retrieves fewer chunks)

### Issue: High memory usage
**Solution:**
- Clear ChromaDB: Delete `chroma_db/` folder
- Reduce chunk size in `main.py`
- Restart the application

---

## Files Explained

| File | Purpose |
|------|---------|
| `main.py` | FastAPI application with all endpoints |
| `embeddings.py` | Embedding generation using SentenceTransformers |
| `vectorstore.py` | ChromaDB management for vector storage |
| `rag_pipeline.py` | RAG logic combining retrieval + generation |
| `requirements.txt` | Python dependencies |
| `README.md` | Full documentation |
| `uploads/` | Where PDFs are stored |
| `chroma_db/` | Where embeddings are stored |

---

## Next Steps

1. **Try with your own PDF**: Upload a textbook or document
2. **Experiment with questions**: Test natural language understanding
3. **Generate quizzes**: Create assessment materials automatically
4. **Customize**: Adjust chunk size, model, or retrieval count

---

## Performance Tips

- **Faster uploads**: Use PDFs without images
- **Better answers**: Upload more context (multiple textbook chapters)
- **Faster generation**: Lower `top_k` to 2 or 1
- **Faster quiz**: Reduce `num_questions` parameter

---

**Last Updated**: February 2026  
**Status**: Ready for Production Use
