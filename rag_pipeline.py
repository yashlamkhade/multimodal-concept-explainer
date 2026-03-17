"""
RAG (Retrieval-Augmented Generation) Pipeline module.
Integrates document retrieval, context augmentation, and LLM inference
for accurate and contextual question answering.
Uses HTTP API for Ollama integration instead of Python package.
Production-ready with comprehensive error handling.
"""

import logging
from typing import List, Dict, Tuple, Optional
import json
import re
import requests
import time

# Configure logging
logger = logging.getLogger(__name__)

# Ollama configuration
OLLAMA_API_BASE = "http://localhost:11434"
OLLAMA_GENERATE_ENDPOINT = f"{OLLAMA_API_BASE}/api/generate"
OLLAMA_TAGS_ENDPOINT = f"{OLLAMA_API_BASE}/api/tags"
OLLAMA_TIMEOUT = 300  # 5 minutes for LLM generation
CONNECT_TIMEOUT = 5   # 5 seconds for connection check


class OllamaConnectionError(Exception):
    """Custom exception for Ollama connection issues."""
    pass


class RAGPipeline:
    """
    Implements a complete RAG pipeline:
    1. Embeds query using SentenceTransformers
    2. Retrieves relevant documents from vector store
    3. Augments prompt with retrieved context
    4. Sends to Ollama LLM via HTTP API for generation
    
    Features:
    - HTTP-based Ollama integration (no Python package dependency)
    - Robust error handling for connection failures
    - Automatic retry logic with exponential backoff
    - Production-ready logging and monitoring
    """
    
    def __init__(self, ollama_model: str = "mistral", 
                 embedding_generator: Optional[object] = None,
                 vector_store: Optional[object] = None,
                 ollama_base_url: str = OLLAMA_API_BASE,
                 test_connection: bool = True):
        """
        Initialize the RAG pipeline with optional components.
        Components are lazy-loaded on first use if not provided.
        
        Args:
            ollama_model (str): Name of the Ollama model to use (default: mistral).
            embedding_generator: Optional EmbeddingGenerator instance.
            vector_store: Optional VectorStore instance.
            ollama_base_url (str): Base URL for Ollama API (default: http://localhost:11434).
            test_connection (bool): Whether to test Ollama connection on init (default: True).
            
        Raises:
            OllamaConnectionError: If test_connection=True and Ollama is not accessible.
        """
        try:
            logger.info(f"Initializing RAG Pipeline with model: {ollama_model}")
            self.embedding_generator = embedding_generator
            self.vector_store = vector_store
            self.ollama_model = ollama_model
            self.ollama_base_url = ollama_base_url
            self.generate_endpoint = f"{ollama_base_url}/api/generate"
            self.tags_endpoint = f"{ollama_base_url}/api/tags"
            
            # Test Ollama connection if requested
            if test_connection:
                self._test_ollama_connection()
            
            logger.info("RAG Pipeline initialized successfully")
        except OllamaConnectionError:
            raise
        except Exception as e:
            logger.error(f"Failed to initialize RAG Pipeline: {str(e)}")
            raise

    def _ensure_components(self) -> None:
        """
        Ensure both embedding_generator and vector_store are initialized.
        Lazy-load them if not already done.
        """
        if self.embedding_generator is None or self.vector_store is None:
            logger.debug("Lazy-loading RAG pipeline components")
            from embeddings import EmbeddingGenerator
            # Use persistent file-based vectorstore for Python 3.14 compatibility
            from vectorstore_simple import VectorStore
            
            if self.embedding_generator is None:
                self.embedding_generator = EmbeddingGenerator()
            if self.vector_store is None:
                self.vector_store = VectorStore()  # File-based persistent storage

    def _test_ollama_connection(self) -> None:
        """
        Verify that Ollama is running and the model is available.
        
        Raises:
            OllamaConnectionError: If Ollama is not running or model not found.
        """
        try:
            logger.debug(f"Testing connection to Ollama at {self.ollama_base_url}")
            
            # Test basic connectivity by checking tags endpoint
            response = requests.get(
                self.tags_endpoint,
                timeout=CONNECT_TIMEOUT
            )
            response.raise_for_status()
            
            models_data = response.json()
            available_models = [m["name"] for m in models_data.get("models", [])]
            
            logger.debug(f"Available Ollama models: {available_models}")
            
            # Check if the requested model is available
            model_found = any(self.ollama_model in model for model in available_models)
            
            if not model_found and available_models:
                logger.warning(
                    f"Model '{self.ollama_model}' not found. "
                    f"Available models: {available_models}. "
                    f"Will attempt to use '{self.ollama_model}' anyway (may auto-download)."
                )
            elif not available_models:
                logger.warning(
                    f"No models found in Ollama. "
                    f"Will attempt to use '{self.ollama_model}' (may auto-download)."
                )
            else:
                logger.info(f"Model '{self.ollama_model}' is available")
            
            logger.debug("Ollama connection test successful")
            
        except requests.ConnectionError as e:
            error_msg = (
                f"Cannot connect to Ollama at {self.ollama_base_url}. "
                f"Ensure Ollama is running: 'ollama serve' or check the endpoint. "
                f"Details: {str(e)}"
            )
            logger.error(error_msg)
            raise OllamaConnectionError(error_msg)
        except requests.Timeout as e:
            error_msg = (
                f"Ollama connection timed out at {self.ollama_base_url}. "
                f"The service may be unresponsive. Details: {str(e)}"
            )
            logger.error(error_msg)
            raise OllamaConnectionError(error_msg)
        except requests.HTTPError as e:
            error_msg = (
                f"Ollama API error (HTTP {e.response.status_code}): {str(e)}. "
                f"Check if Ollama is properly configured."
            )
            logger.error(error_msg)
            raise OllamaConnectionError(error_msg)
        except Exception as e:
            error_msg = f"Unexpected error testing Ollama connection: {str(e)}"
            logger.error(error_msg)
            raise OllamaConnectionError(error_msg)

    def _generate_with_ollama_http(self, prompt: str, max_retries: int = 2) -> str:
        """
        Send prompt to Ollama via HTTP API and get response.
        Includes automatic retry logic with exponential backoff.
        
        Args:
            prompt (str): Formatted prompt for the model.
            max_retries (int): Maximum number of retry attempts (default: 2).
            
        Returns:
            str: Generated response from the model.
            
        Raises:
            OllamaConnectionError: If all connection attempts fail.
            Exception: If model generation fails.
        """
        # Build payload with exact format Ollama expects
        payload = {
            "model": self.ollama_model,
            "prompt": prompt,
            "stream": False  # Python False converts to JSON false
        }
        
        last_error = None
        
        for attempt in range(max_retries + 1):
            try:
                logger.debug(
                    f"Calling Ollama at {self.generate_endpoint} with model '{self.ollama_model}' "
                    f"(attempt {attempt + 1}/{max_retries + 1})"
                )
                logger.debug(f"Request payload keys: {list(payload.keys())}")
                
                response = requests.post(
                    self.generate_endpoint,
                    json=payload,
                    timeout=OLLAMA_TIMEOUT
                )
                
                logger.debug(f"Ollama response status: {response.status_code}")
                
                # Check for specific HTTP errors with detailed logging
                if response.status_code == 404:
                    error_detail = (
                        f"404 Not Found - Endpoint not available at {self.generate_endpoint}. "
                        f"Check if Ollama is running on {self.ollama_base_url}. "
                        f"Response: {response.text[:200]}"
                    )
                    logger.error(f"HTTP 404 Error: {error_detail}")
                    last_error = OllamaConnectionError(error_detail)
                    
                elif response.status_code == 500:
                    error_detail = f"Ollama Server Error (500): {response.text[:200]}"
                    logger.error(error_detail)
                    last_error = Exception(error_detail)
                    
                elif response.status_code >= 400:
                    try:
                        error_body = response.json()
                        error_detail = f"HTTP {response.status_code}: {error_body.get('error', response.text[:200])}"
                    except:
                        error_detail = f"HTTP {response.status_code}: {response.text[:200]}"
                    logger.error(f"HTTP Error: {error_detail}")
                    last_error = Exception(error_detail)
                    
                else:
                    # Successfully got a response
                    try:
                        response_data = response.json()
                        logger.debug(f"Response keys: {list(response_data.keys())}")
                        
                        if "response" not in response_data:
                            error_detail = f"Invalid response format - missing 'response' key. Keys: {list(response_data.keys())}"
                            logger.error(error_detail)
                            raise ValueError(error_detail)
                        
                        answer = response_data["response"].strip()
                        logger.debug("Ollama generation completed successfully")
                        return answer
                        
                    except (ValueError, json.JSONDecodeError) as e:
                        logger.error(f"Failed to parse Ollama response: {str(e)}")
                        raise Exception(f"Invalid JSON response from Ollama: {str(e)}")
                
                # If we reach here, there was an error
                if last_error and attempt < max_retries:
                    wait_time = 2 ** attempt  # 1, 2 seconds
                    logger.info(f"Attempt {attempt + 1} failed, retrying in {wait_time} seconds...")
                    time.sleep(wait_time)
                    
            except requests.ConnectionError as e:
                last_error = OllamaConnectionError(
                    f"Cannot connect to Ollama at {self.generate_endpoint}. "
                    f"Is Ollama running? Command: 'ollama serve'. Error: {str(e)}"
                )
                logger.warning(f"Connection attempt {attempt + 1} failed: {str(e)}")
                if attempt < max_retries:
                    wait_time = 2 ** attempt
                    logger.info(f"Retrying in {wait_time} seconds...")
                    time.sleep(wait_time)
                    
            except requests.Timeout as e:
                last_error = OllamaConnectionError(
                    f"Ollama request timed out after {OLLAMA_TIMEOUT} seconds. "
                    f"The model may be too large or system too slow. Error: {str(e)}"
                )
                logger.warning(f"Timeout on attempt {attempt + 1}: {str(e)}")
                if attempt < max_retries:
                    wait_time = 2 ** attempt
                    logger.info(f"Retrying in {wait_time} seconds...")
                    time.sleep(wait_time)
                    
            except Exception as e:
                logger.error(f"Unexpected error during generation: {str(e)}")
                raise
        
        # All retries failed
        if last_error:
            logger.error(f"All Ollama connection attempts failed after {max_retries + 1} tries")
            raise last_error
        else:
            raise Exception("Failed to generate response from Ollama")

    def query(self, question: str, top_k: int = 3) -> Dict:
        """
        Process a question through the RAG pipeline.
        
        Args:
            question (str): User's question.
            top_k (int): Number of relevant documents to retrieve (default: 3).
            
        Returns:
            Dict: Contains answer, context_used, relevance_scores, confidence, and model.
            
        Raises:
            ValueError: If vector store is empty or question is invalid.
            OllamaConnectionError: If cannot connect to Ollama.
            Exception: If LLM generation fails.
        """
        if not question or not isinstance(question, str):
            raise ValueError("question must be a non-empty string")
        
        # Ensure components are initialized
        self._ensure_components()
        
        try:
            logger.info(f"Processing query: {question[:100]}...")
            
            # Step 1: Generate embedding for the question
            logger.debug("Step 1: Generating query embedding")
            query_embedding = self.embedding_generator.generate_single_embedding(question)
            
            # Step 2: Retrieve relevant documents
            logger.debug("Step 2: Retrieving relevant documents")
            retrieved_docs, relevance_scores = self.vector_store.retrieve(query_embedding, top_k=top_k)
            
            if not retrieved_docs:
                raise ValueError(
                    "No relevant documents found in vector store. "
                    "Please upload a PDF document first using the /upload endpoint."
                )
            
            # Step 3: Augment prompt with context
            logger.debug("Step 3: Creating augmented prompt")
            context = "\n---\n".join(retrieved_docs)
            augmented_prompt = self._build_prompt(question, context)
            
            # Step 4: Generate response using Ollama via HTTP API
            logger.debug("Step 4: Generating response from LLM")
            answer = self._generate_with_ollama_http(augmented_prompt)
            
            # Calculate average relevance score
            avg_relevance = sum(relevance_scores) / len(relevance_scores) if relevance_scores else 0
            
            logger.info("Query processed successfully")
            
            return {
                "answer": answer,
                "context_used": retrieved_docs,
                "relevance_scores": relevance_scores,
                "confidence": avg_relevance,
                "model": self.ollama_model
            }
        except OllamaConnectionError:
            raise
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error processing query: {str(e)}")
            raise

    def generate_quiz(self, context: str = None, num_questions: int = 5) -> List[Dict]:
        """
        Generate multiple-choice quiz questions from the context using Ollama HTTP API.
        
        Args:
            context (str, optional): Custom context for questions. If None, uses vector store.
            num_questions (int): Number of questions to generate (default: 5).
            
        Returns:
            List[Dict]: List of quiz questions with options and correct answers.
            
        Raises:
            ValueError: If no context available or invalid parameters.
            OllamaConnectionError: If cannot connect to Ollama.
            Exception: If LLM generation or JSON parsing fails.
        """
        try:
            logger.info(f"Generating {num_questions} quiz questions")
            
            if num_questions < 1 or num_questions > 20:
                raise ValueError("num_questions must be between 1 and 20")
            
            # Ensure components are initialized
            self._ensure_components()
            
            # If no custom context provided, get from vector store
            if context is None:
                if self.vector_store.count() == 0:
                    raise ValueError(
                        "Vector store is empty. Upload a document first using the /upload endpoint."
                    )
                
                # Retrieve documents for quiz generation
                dummy_embedding = self.embedding_generator.generate_single_embedding("quiz")
                context_docs, _ = self.vector_store.retrieve(dummy_embedding, top_k=10)
                context = "\n---\n".join(context_docs)
            
            quiz_prompt = f"""You are an educational assistant. Generate exactly {num_questions} multiple-choice quiz questions based on the provided context.

For each question:
- Create one good question that tests understanding
- Provide 4 options (A, B, C, D)
- Specify which one is correct
- Format: Use JSON array

Context:
{context}

Generate {num_questions} quiz questions in this exact JSON format:
[
  {{
    "question": "question text",
    "options": {{"A": "option A", "B": "option B", "C": "option C", "D": "option D"}},
    "correct_answer": "A"
  }}
]

Only output the JSON array, no other text:"""
            
            logger.debug("Requesting quiz generation from Ollama")
            response_text = self._generate_with_ollama_http(quiz_prompt)
            
            logger.debug("Parsing LLM response as JSON")
            
            # Extract JSON from response
            quiz_questions = self._extract_json_from_response(response_text)
            
            # Validate quiz questions format
            for q in quiz_questions:
                if not all(key in q for key in ["question", "options", "correct_answer"]):
                    raise ValueError("Invalid quiz question format from LLM")
            
            logger.info(f"Successfully generated {len(quiz_questions)} quiz questions")
            return quiz_questions
            
        except OllamaConnectionError:
            raise
        except ValueError:
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse quiz JSON: {str(e)}")
            raise ValueError(
                f"LLM did not return valid JSON format. Response: {response_text[:200]}"
            )
        except Exception as e:
            logger.error(f"Error generating quiz: {str(e)}")
            raise

    def _build_prompt(self, question: str, context: str) -> str:
        """
        Build a system prompt that includes the question and relevant context.
        
        Args:
            question (str): The user's question.
            context (str): Retrieved context from documents.
            
        Returns:
            str: Formatted prompt for the LLM.
        """
        prompt = f"""You are a helpful educational assistant. Answer the question based on the provided context.
If the context doesn't contain enough information to answer the question, say so clearly.

Context from the textbook:
{context}

Question: {question}

Answer (be concise and educational):"""
        return prompt

    def _extract_json_from_response(self, response_text: str) -> List[Dict]:
        """
        Extract JSON array from LLM response text.
        Handles cases where LLM includes explanatory text around JSON.
        
        Args:
            response_text (str): Raw response from LLM.
            
        Returns:
            List[Dict]: Parsed JSON array of quiz questions.
            
        Raises:
            json.JSONDecodeError: If JSON parsing fails.
        """
        try:
            # Try to find JSON array in the response
            json_match = re.search(r'\[.*\]', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                return json.loads(json_str)
            else:
                # If no JSON array found, try parsing the whole response
                return json.loads(response_text)
        except json.JSONDecodeError:
            logger.error(f"Could not parse JSON from response: {response_text[:500]}")
            raise
