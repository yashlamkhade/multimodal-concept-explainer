# RAG-Integrated Diagram Generator

## Overview

The diagram generator has been upgraded to use the RAG (Retrieval-Augmented Generation) pipeline to retrieve relevant document content and create AI-powered concept maps from your uploaded PDFs.

## How It Works

### 1. **Document Retrieval**
   - When you request a diagram for a topic, the system retrieves relevant chunks from your uploaded PDF using the existing vector store
   - Uses semantic similarity to find the most relevant content
   - Retrieves up to 3 document chunks for context

### 2. **Keyword Extraction**
   - Combines retrieved text into a context string
   - Sends the context to Ollama with a prompt to extract 5-6 key concepts
   - Example: "From the following text extract the most important 5–6 concepts related to {topic}. Return only a comma-separated list."

### 3. **Concept Map Generation**
   - Converts extracted keywords into a Mermaid concept map
   - Creates a hub-and-spoke structure with the topic as the central concept
   - Connects each keyword with arrows radiating from the central concept
   - Limits diagrams to 6-8 nodes for readability

### 4. **Robust Fallback Logic**
   - If RAG retrieval finds no documents, falls back to simple keyword-based diagram
   - If Ollama keyword extraction fails, uses simple word frequency analysis
   - If all AI fails, returns a basic fallback diagram
   - **Never crashes the backend** - always returns valid Mermaid syntax

## Example Output

**Input Topic:** Photosynthesis

**Retrieved Context:** (from PDF documents)
```
Photosynthesis is the process by which plants convert light energy into 
chemical energy. It requires sunlight, water, and carbon dioxide ...
```

**Extracted Keywords:** Sunlight, Chlorophyll, Oxygen, Glucose, Water, Carbon Dioxide

**Generated Diagram:**
```mermaid
graph TD
    A["Photosynthesis"]
    B["Sunlight"]
    A --> B
    C["Chlorophyll"]
    A --> C
    D["Oxygen"]
    A --> D
    E["Glucose"]
    A --> E
    F["Water"]
    A --> F
    G["Carbon_Dioxide"]
    A --> G
```

## Implementation Details

### New Function: `generate_rag_concept_map(topic, rag_pipeline)`

**Location:** `diagram_session_service.py`

**Parameters:**
- `topic` (str): The topic for diagram generation (e.g., "Photosynthesis")
- `rag_pipeline` (Optional[object]): RAGPipeline instance for document retrieval

**Returns:**
- Valid Mermaid graph syntax as a string

**Behavior:**
1. Retrieves relevant documents using RAG pipeline
2. Extracts keywords from retrieved content
3. Generates concept map Mermaid diagram
4. Falls back gracefully if any step fails

### Integration Points

The RAG concept map is used internally by:
- `generate_topic_diagram()` - Main diagram generation endpoint
- `_generate_mermaid_with_ollama()` - Internal Mermaid generation coordinator

## Fallback Chain

The system uses multiple levels of fallback to ensure reliability:

```
1. RAG Retrieval + AI Keyword Extraction
   ↓
2. RAG Retrieval + Simple Keyword Extraction
   ↓
3. Simple Keyword Diagram (no RAG)
   ↓
4. Basic Fallback Diagram (always works)
```

## No Breaking Changes

- ✅ All existing routes remain unchanged
- ✅ Upload, QA, and quiz features unaffected
- ✅ Backward compatible with existing code
- ✅ Only improves diagram generation, never crashes

## Testing

The implementation has been tested with:
- Session creation and management
- Diagram generation with and without RAG pipeline
- Fallback behavior when PDFs are not uploaded
- API endpoint integration
- Error handling and recovery

All tests pass successfully.
