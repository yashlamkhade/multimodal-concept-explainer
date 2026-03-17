"""
Diagram Session Service Module

Manages session-based topic diagram generation.
Uses RAG pipeline to retrieve context and generates Mermaid diagrams via Ollama.

Features:
- Simple in-memory session store
- Session lifecycle management
- Context retrieval using RAG pipeline
- Mermaid diagram generation via Ollama LLM
- Error handling and fallbacks
"""

import logging
import uuid
from typing import Dict, Optional
import requests
import time
import json
import re

logger = logging.getLogger(__name__)

# In-memory session store
sessions: Dict[str, Dict] = {}

# Ollama configuration
OLLAMA_API_BASE = "http://localhost:11434"
OLLAMA_CHAT_ENDPOINT = f"{OLLAMA_API_BASE}/api/chat"
OLLAMA_MODEL = "mistral:latest"
OLLAMA_TIMEOUT = 120  # 2 minutes for diagram generation


def create_session() -> str:
    """
    Create a new session for topic diagram generation.
    
    Returns:
        str: Unique session ID (UUID format)
    """
    session_id = str(uuid.uuid4())
    sessions[session_id] = {
        "uploaded": False,
        "created_at": time.time(),
        "topics_generated": []
    }
    logger.info(f"Session created: {session_id}")
    return session_id

def _extract_keywords_simple(text: str, max_keywords: int = 6) -> list[str]:
    """
    Extract keywords from text using simple word frequency analysis.
    No heavy models loaded at import time.
    
    Args:
        text (str): Text to extract keywords from
        max_keywords (int): Maximum number of keywords to extract
        
    Returns:
        list[str]: List of extracted keywords, or empty list if extraction fails
    """
    try:
        if not text or len(text.strip()) < 10:
            return []
        
        # Stop words to filter out (common English words)
        stop_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'from', 'by', 'with', 'is', 'are', 'was', 'been', 'be', 'have',
            'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should',
            'may', 'might', 'can', 'that', 'this', 'these', 'those', 'it', 'as',
            'through', 'during', 'before', 'after', 'above', 'below', 'up', 'down',
            'out', 'off', 'over', 'under', 'again', 'further', 'then', 'once'
        }
        
        # Simple word frequency analysis
        words = text.lower().split()
        word_freq = {}
        
        for word in words:
            # Clean word (remove punctuation)
            clean_word = ''.join(c for c in word if c.isalnum() or c == '_')
            
            # Skip empty, stop words, or very short words
            if clean_word and clean_word not in stop_words and len(clean_word) > 2:
                word_freq[clean_word] = word_freq.get(clean_word, 0) + 1
        
        # Sort by frequency and get top keywords
        sorted_keywords = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        keywords = [word for word, freq in sorted_keywords[:max_keywords]]
        
        # Capitalize first letter for readability in diagrams
        keywords = [kw.capitalize() for kw in keywords]
        
        return keywords if keywords else []
    except Exception as e:
        logger.warning(f"Simple keyword extraction failed: {e}")
        return []

def _extract_keywords_with_ollama(text: str, topic: str, max_keywords: int = 6) -> list[str]:
    """
    Extract keywords from text using Ollama LLM (optional, with fallback).
    
    Args:
        text (str): Text to extract keywords from
        topic (str): Topic context for keyword extraction
        max_keywords (int): Maximum number of keywords to extract
        
    Returns:
        list[str]: List of extracted keywords, or empty list if extraction fails
    """
    try:
        if not is_ollama_available():
            logger.debug("Ollama not available for keyword extraction, will use simple extraction")
            return []
        
        prompt = f"""Extract {max_keywords} main keywords from this text about "{topic}".
Return ONLY comma-separated keywords, nothing else.
Text: {text[:500]}"""
        
        payload = {
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False
        }
        
        response = requests.post(
            OLLAMA_CHAT_ENDPOINT,
            json=payload,
            timeout=10  # Shorter timeout for keyword extraction
        )
        
        if response.status_code == 200:
            result = response.json()
            if "message" in result:
                keywords_str = result["message"]["content"].strip()
                keywords = [kw.strip().capitalize() for kw in keywords_str.split(',')]
                keywords = [kw for kw in keywords if len(kw) > 1][:max_keywords]
                logger.debug(f"Ollama extracted keywords: {keywords}")
                return keywords
    except requests.Timeout:
        logger.debug("Ollama keyword extraction timeout, using simple extraction")
    except Exception as e:
        logger.debug(f"Ollama keyword extraction failed ({e}), using simple extraction")
    
    return []

def generate_concept_map(concept: str, text_context: str) -> str:
    """
    Generate an AI concept map with keywords in hub-and-spoke structure.
    
    Args:
        concept (str): Central concept for the map
        text_context (str): Text context to extract keywords from
        
    Returns:
        str: Valid Mermaid graph syntax, never None
    """
    try:
        # Try AI extraction first, fallback to simple extraction
        keywords = _extract_keywords_with_ollama(text_context, concept, max_keywords=6)
        
        if not keywords:
            keywords = _extract_keywords_simple(text_context, max_keywords=6)
        
        # If still no keywords, use fallback defaults
        if not keywords:
            keywords = ["Core", "Analysis", "Impact", "Context"]
        
        # Limit to 6-8 keywords for readability
        keywords = keywords[:8]
        
        logger.debug(f"Concept map for '{concept}' with keywords: {keywords}")
        
        # Create hub-and-spoke diagram
        diagram = f"graph TD\n"
        diagram += f'    A["{concept}"]\n'
        
        # Connect central concept to each keyword
        for i, keyword in enumerate(keywords):
            node_id = chr(66 + i)  # B, C, D, E, F, G, H, I
            diagram += f'    {node_id}["{keyword}"]\n'
            diagram += f'    A --> {node_id}\n'
        
        return diagram
    except Exception as e:
        logger.error(f"Concept map generation failed: {e}")
        return _simple_keyword_diagram(concept, [])

def _simple_keyword_diagram(concept: str, keywords: list[str] | None = None) -> str:
    """
    Generate a simple hub-and-spoke Mermaid diagram with keywords.
    This serves as fallback when AI extraction fails.
    
    Args:
        concept (str): Central concept
        keywords (list[str]): Keywords to connect to central concept
        
    Returns:
        str: Valid Mermaid graph syntax
    """
    if not keywords:
        keywords = ["Understanding", "Analysis", "Application"]
    
    keywords = keywords[:8]  # Limit to 8 for readability
    
    diagram = f"graph TD\n"
    diagram += f'    A["{concept}"]\n'
    
    for i, keyword in enumerate(keywords):
        node_id = chr(66 + i)  # B, C, D, E, F, G, H
        diagram += f'    {node_id}["{keyword}"]\n'
        diagram += f'    A --> {node_id}\n'
    
    return diagram

def _simple_mermaid_diagram(concept: str, keywords: list[str] | None = None) -> str:
    """
    Generate a simple Mermaid diagram using concept keywords.
    """

    if not keywords:
        keywords = ["Input", "Process", "Output"]

    nodes = [concept] + keywords

    diagram = "graph TD\n"

    for i in range(len(nodes) - 1):
        diagram += f'    "{nodes[i]}" --> "{nodes[i+1]}"\n'

    return diagram

def session_exists(session_id: str) -> bool:
    """
    Check if a session exists.
    
    Args:
        session_id (str): Session ID to validate
        
    Returns:
        bool: True if session exists, False otherwise
    """
    return session_id in sessions


def is_ollama_available() -> bool:
    """
    Check if Ollama is running and available.
    
    Returns:
        bool: True if Ollama is reachable, False otherwise
    """
    try:
        response = requests.get(
            f"{OLLAMA_API_BASE}/api/tags",
            timeout=2
        )
        return response.status_code == 200
    except (requests.ConnectionError, requests.Timeout, Exception):
        logger.debug(f"Ollama not available at {OLLAMA_API_BASE}")
        return False


def mark_session_uploaded(session_id: str) -> None:
    """
    Mark a session as having a document uploaded.
    
    Args:
        session_id (str): Session ID
        
    Raises:
        ValueError: If session does not exist
    """
    if not session_exists(session_id):
        raise ValueError(f"Session {session_id} does not exist")
    
    sessions[session_id]["uploaded"] = True
    logger.debug(f"Session {session_id} marked as uploaded")


def generate_topic_diagram(
    session_id: str,
    topic: str,
    rag_pipeline: Optional[object] = None
) -> Dict[str, str]:
    """
    Generate a Mermaid diagram for a given topic using RAG context and Ollama.
    
    Steps:
    1. Validate session exists
    2. Retrieve context using RAG pipeline
    3. Generate Mermaid diagram syntax via Ollama LLM
    4. Return diagram code
    
    Args:
        session_id (str): Valid session ID
        topic (str): Topic for diagram generation (e.g., "Photosynthesis")
        rag_pipeline: RAGPipeline instance for context retrieval
        
    Returns:
        Dict: Contains 'diagram_mermaid' key with Mermaid graph syntax
        
    Raises:
        ValueError: If session does not exist
        Exception: If diagram generation fails
    """
    
    # Step 1: Validate session
    if not session_exists(session_id):
        error_msg = f"Session {session_id} does not exist"
        logger.error(error_msg)
        raise ValueError(error_msg)
    
    try:
        logger.info(f"Generating diagram for topic '{topic}' in session {session_id}")
        
        # Step 2: Retrieve context using RAG pipeline
        if rag_pipeline is None:
            logger.warning("RAG pipeline not provided, cannot retrieve context")
            context = f"Topic: {topic}"
        else:
            try:
                logger.debug(f"Retrieving context for topic: {topic}")
                # Use RAG pipeline to get relevant context (top 3 documents)
                query_result = rag_pipeline.query(topic, top_k=3)
                context = "\n---\n".join(query_result.get("context_used", []))
                logger.debug(f"Retrieved {len(query_result.get('context_used', []))} context documents")
            except ValueError as ve:
                # Vector store is empty - return helpful error message
                error_msg = "Please upload a PDF document first to generate diagrams"
                logger.warning(f"Cannot generate diagram: {str(ve)}")
                raise ValueError(error_msg)
            except Exception as e:
                logger.warning(f"Failed to retrieve context via RAG: {str(e)}")
                # Don't fail completely - use topic name as context
                context = f"Topic: {topic}"
        
        # Step 3: Generate Mermaid diagram via Ollama
        mermaid_diagram = _generate_mermaid_with_ollama(topic, context)
        
        # Step 4: Track generated topic
        sessions[session_id]["topics_generated"].append({
            "topic": topic,
            "generated_at": time.time()
        })
        
        logger.info(f"Diagram generated successfully for topic: {topic}")
        
        return {
            "diagram_mermaid": mermaid_diagram,
            "topic": topic,
            "status": "success"
        }
        
    except Exception as e:
        logger.error(f"Error generating diagram for topic '{topic}': {str(e)}")
        raise


def _generate_mermaid_with_ollama(topic: str, context: str) -> str:
    """
    Generate AI concept map using keyword extraction and hub-and-spoke structure.
    
    This function now creates concept maps instead of linear diagrams:
    - Extracts 6-8 keywords from the context
    - Creates central node (topic) connected to each keyword
    - Falls back gracefully if Ollama unavailable
    
    Args:
        topic (str): Central concept for the diagram
        context (str): Educational content about the topic
        
    Returns:
        str: Mermaid graph syntax guaranteed to be valid
    """
    
    try:
        # Generate concept map with keyword extraction
        # This function handles all fallbacks internally
        mermaid_code = generate_concept_map(topic, context)
        
        # Ensure output is valid
        if not mermaid_code or "graph TD" not in mermaid_code:
            logger.warning("Invalid concept map generated, using fallback")
            return _simple_keyword_diagram(topic)
        
        logger.debug(f"Generated concept map for: {topic}")
        return mermaid_code
        
    except Exception as e:
        logger.error(f"Concept map generation failed: {str(e)}")
        # Final fallback - simple keyword diagram
        return _simple_keyword_diagram(topic)


def _clean_mermaid_code(code: str) -> str:
    """
    Clean Mermaid code by removing markdown formatting and extra whitespace.
    
    Args:
        code (str): Raw code from LLM
        
    Returns:
        str: Cleaned Mermaid code
    """
    # Remove markdown code blocks
    code = re.sub(r'```mermaid\n?', '', code)
    code = re.sub(r'```\n?', '', code)
    
    # Remove extra whitespace but preserve structure
    lines = code.strip().split('\n')
    cleaned_lines = [line.strip() for line in lines if line.strip()]
    
    return '\n'.join(cleaned_lines)


def get_session_info(session_id: str) -> Dict:
    """
    Get information about a session.
    
    Args:
        session_id (str): Session ID
        
    Returns:
        Dict: Session information
        
    Raises:
        ValueError: If session does not exist
    """
    if not session_exists(session_id):
        raise ValueError(f"Session {session_id} does not exist")
    
    return sessions[session_id]


def cleanup_old_sessions(max_age_seconds: int = 3600) -> int:
    """
    Remove sessions older than max_age_seconds (cleanup helper for production).
    
    Args:
        max_age_seconds (int): Maximum session age in seconds
        
    Returns:
        int: Number of sessions removed
    """
    current_time = time.time()
    old_sessions = [
        sid for sid, session in sessions.items()
        if (current_time - session.get("created_at", current_time)) > max_age_seconds
    ]
    
    for sid in old_sessions:
        del sessions[sid]
    
    if old_sessions:
        logger.info(f"Cleaned up {len(old_sessions)} old sessions")
    
    return len(old_sessions)


def generate_rag_concept_map(topic: str, rag_pipeline: Optional[object] = None) -> str:
    """
    Generate a concept map diagram using RAG-retrieved document content.
    
    This function:
    1. Retrieves relevant document chunks using the RAG pipeline retriever
    2. Extracts 5-6 key concepts using Ollama
    3. Creates a Mermaid concept map with those concepts
    4. Includes robust fallback chains for reliability
    
    Args:
        topic (str): Topic for diagram (e.g., "Photosynthesis")
        rag_pipeline (Optional[object]): RAGPipeline instance for document retrieval.
                                         If None, creates simple fallback diagram.
    
    Returns:
        str: Valid Mermaid diagram syntax (never None)
        
    Example:
        diagram = generate_rag_concept_map("Photosynthesis", rag_pipeline)
        # Returns:
        # graph TD
        #     A["Photosynthesis"]
        #     B["Sunlight"]
        #     A --> B
        #     ... (more concepts)
    """
    try:
        logger.info(f"Generating RAG concept map for topic: {topic}")
        
        # Step 1: Retrieve relevant documents using RAG pipeline
        context = None
        if rag_pipeline is not None:
            try:
                logger.debug(f"Retrieving documents for topic: {topic}")
                query_result = rag_pipeline.query(topic, top_k=3)
                retrieved_docs = query_result.get("context_used", [])
                
                if retrieved_docs:
                    context = "\n---\n".join(retrieved_docs)
                    logger.debug(f"Retrieved {len(retrieved_docs)} documents for RAG concept map")
                else:
                    logger.warning(f"No documents retrieved for topic: {topic}")
                    
            except ValueError as ve:
                # Vector store is empty
                logger.warning(f"Vector store empty for RAG retrieval: {str(ve)}")
                context = None
            except Exception as e:
                logger.warning(f"Failed to retrieve documents via RAG: {str(e)}")
                context = None
        
        # Step 2: If no context from RAG, use fallback
        if not context:
            logger.info(f"Using fallback diagram for topic: {topic}")
            return _simple_keyword_diagram(topic, ["Understanding", "Analysis", "Application"])
        
        # Step 3: Generate concept map from retrieved context
        logger.debug(f"Extracting concepts from retrieved context for: {topic}")
        concept_map = generate_concept_map(topic, context)
        
        if concept_map and "graph TD" in concept_map:
            logger.info(f"RAG concept map generated successfully for: {topic}")
            return concept_map
        else:
            logger.warning(f"Invalid concept map generated, using fallback")
            return _simple_keyword_diagram(topic)
            
    except Exception as e:
        logger.error(f"Error generating RAG concept map for '{topic}': {str(e)}")
        # Final fallback - never crash
        return _simple_keyword_diagram(topic)
