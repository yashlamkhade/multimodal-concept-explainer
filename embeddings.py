"""
Embeddings module for generating vector embeddings from text chunks.
Uses SentenceTransformers with the all-MiniLM-L6-v2 model for efficient,
locally-run embeddings without external API calls.
"""

from typing import List
import logging

# Configure logging
logger = logging.getLogger(__name__)


class EmbeddingGenerator:
    """
    Generates embeddings for text chunks using SentenceTransformers.
    Ensures consistent embedding generation throughout the pipeline.
    Uses lazy loading to defer model initialization.
    """
    
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        """
        Initialize the embedding generator with a SentenceTransformer model.
        Model is loaded lazily on first use to speed up application startup.
        
        Args:
            model_name (str): Name of the SentenceTransformer model to use.
                            all-MiniLM-L6-v2 is lightweight and efficient (~23MB).
        """
        self.model_name = model_name
        self.model = None  # Lazy loading
        
    def _load_model(self):
        """
        Load the embedding model on first use.
        This defers the download/initialization until actually needed.
        """
        if self.model is None:
            try:
                logger.info(f"Loading embedding model: {self.model_name}")
                from sentence_transformers import SentenceTransformer
                self.model = SentenceTransformer(self.model_name)
                logger.info("Embedding model loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load embedding model: {str(e)}")
                raise

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for a list of text strings.
        
        Args:
            texts (List[str]): List of text strings to embed.
            
        Returns:
            List[List[float]]: List of embedding vectors (384-dimensional for all-MiniLM-L6-v2).
            
        Raises:
            ValueError: If texts list is empty or None.
        """
        if not texts or not isinstance(texts, list):
            raise ValueError("texts must be a non-empty list of strings")
        
        # Lazy load model on first use
        self._load_model()
        
        try:
            logger.debug(f"Generating embeddings for {len(texts)} text chunks")
            embeddings = self.model.encode(texts, convert_to_numpy=True)
            logger.debug(f"Successfully generated {len(embeddings)} embeddings")
            return embeddings.tolist()
        except Exception as e:
            logger.error(f"Error generating embeddings: {str(e)}")
            raise

    def generate_single_embedding(self, text: str) -> List[float]:
        """
        Generate a single embedding for a text string.
        
        Args:
            text (str): Text to embed.
            
        Returns:
            List[float]: Single embedding vector.
            
        Raises:
            ValueError: If text is empty or None.
        """
        if not text or not isinstance(text, str):
            raise ValueError("text must be a non-empty string")
        
        # Lazy load model on first use
        self._load_model()
        
        try:
            logger.debug("Generating single embedding")
            embedding = self.model.encode(text, convert_to_numpy=True)
            return embedding.tolist()
        except Exception as e:
            logger.error(f"Error generating single embedding: {str(e)}")
            raise
