"""
Simple File-Based Persistent Vector Store
A lightweight vector store implementation with persistent file storage
that doesn't require ChromaDB (which has Python 3.14 compatibility issues).
Uses simple cosine similarity search and pickle for persistence.
Python 3.14 compatible.
"""

from typing import List, Dict, Tuple
import logging
import math
import pickle
import os
from pathlib import Path

# Configure logging
logger = logging.getLogger(__name__)

# Path to persistent storage
VECTORSTORE_DATA_DIR = Path("./vectorstore_data")


class VectorStore:
    """
    Simple file-based persistent vector store using cosine similarity.
    Stores data in pickle files for persistence across restarts.
    This is a lightweight alternative to ChromaDB for Python 3.14 compatibility.
    """
    
    def __init__(self, collection_name: str = "documents"):
        """
        Initialize the file-based persistent vector store.
        Loads existing data from disk if available.
        
        Args:
            collection_name (str): Name of the collection (for compatibility).
        """
        self.collection_name = collection_name
        self.documents = []  # List of document texts
        self.embeddings = []  # List of embedding vectors
        self.metadatas = []  # List of metadata dicts
        
        # Ensure data directory exists
        VECTORSTORE_DATA_DIR.mkdir(exist_ok=True)
        self.data_file = VECTORSTORE_DATA_DIR / f"{collection_name}.pkl"
        
        # Load existing data from disk
        self._load_from_disk()
        
        logger.info(f"Initialized file-based persistent vector store: {collection_name}")
        logger.info(f"Storage location: {self.data_file}")
        logger.info(f"Loaded {len(self.documents)} existing documents")
    
    def _load_from_disk(self) -> None:
        """
        Load vector store data from disk if it exists.
        Loads documents, embeddings, and metadatas from pickle file.
        """
        try:
            if self.data_file.exists():
                logger.debug(f"Loading vector store from {self.data_file}")
                with open(self.data_file, 'rb') as f:
                    data = pickle.load(f)
                    self.documents = data.get('documents', [])
                    self.embeddings = data.get('embeddings', [])
                    self.metadatas = data.get('metadatas', [])
                logger.info(f"Loaded {len(self.documents)} documents from disk")
            else:
                logger.debug(f"No existing vector store found at {self.data_file}")
        except Exception as e:
            logger.error(f"Error loading vector store from disk: {str(e)}")
            logger.warning("Starting with empty vector store")
    
    def _save_to_disk(self) -> None:
        """
        Save vector store data to disk.
        Persists documents, embeddings, and metadatas to pickle file.
        """
        try:
            logger.debug(f"Saving vector store to {self.data_file}")
            data = {
                'documents': self.documents,
                'embeddings': self.embeddings,
                'metadatas': self.metadatas
            }
            with open(self.data_file, 'wb') as f:
                pickle.dump(data, f)
            logger.debug(f"Vector store saved successfully ({len(self.documents)} documents)")
        except Exception as e:
            logger.error(f"Error saving vector store to disk: {str(e)}")
    
    def add_documents(self, documents: List[str], embeddings: List[List[float]], 
                     metadatas: List[Dict] = None) -> None:
        """
        Add documents with their embeddings to the vector store.
        Automatically persists to disk after adding.
        
        Args:
            documents (List[str]): List of document texts.
            embeddings (List[List[float]]): List of embedding vectors.
            metadatas (List[Dict], optional): Metadata for each document.
            
        Raises:
            ValueError: If documents and embeddings length mismatch.
        """
        if len(documents) != len(embeddings):
            raise ValueError(f"Documents ({len(documents)}) and embeddings ({len(embeddings)}) count mismatch")
        
        if metadatas is None:
            metadatas = [{} for _ in documents]
        
        try:
            logger.debug(f"Adding {len(documents)} documents to vector store")
            self.documents.extend(documents)
            self.embeddings.extend(embeddings)
            self.metadatas.extend(metadatas)
            logger.info(f"Successfully added {len(documents)} documents. Total: {len(self.documents)}")
            
            # Persist to disk
            self._save_to_disk()
        except Exception as e:
            logger.error(f"Error adding documents: {str(e)}")
            raise
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate cosine similarity between two vectors.
        
        Args:
            vec1: First vector
            vec2: Second vector
            
        Returns:
            float: Cosine similarity score (0-1)
        """
        # Handle empty vectors
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        
        # Calculate dot product
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        
        # Calculate magnitudes
        mag1 = math.sqrt(sum(a * a for a in vec1))
        mag2 = math.sqrt(sum(b * b for b in vec2))
        
        # Avoid division by zero
        if mag1 == 0 or mag2 == 0:
            return 0.0
        
        return dot_product / (mag1 * mag2)
    
    def retrieve(self, query_embedding: List[float], top_k: int = 3) -> Tuple[List[str], List[float]]:
        """
        Retrieve the top-k most relevant documents for a query embedding.
        
        Args:
            query_embedding (List[float]): Query embedding vector.
            top_k (int): Number of top results to return (default: 3).
            
        Returns:
            Tuple[List[str], List[float]]: Tuple of (retrieved_documents, relevance_scores).
            
        Raises:
            ValueError: If vector store is empty.
        """
        if not self.documents:
            raise ValueError("Vector store is empty. Please upload and process documents first.")
        
        try:
            logger.debug(f"Retrieving top {top_k} documents for query")
            
            # Calculate similarity scores for all documents
            scores = []
            for i, embedding in enumerate(self.embeddings):
                similarity = self._cosine_similarity(query_embedding, embedding)
                scores.append((i, similarity))
            
            # Sort by similarity and get top-k
            scores.sort(key=lambda x: x[1], reverse=True)
            top_results = scores[:top_k]
            
            # Extract documents and scores
            documents = [self.documents[idx] for idx, _ in top_results]
            relevance_scores = [score for _, score in top_results]
            
            logger.debug(f"Retrieved {len(documents)} documents with scores: {relevance_scores}")
            return documents, relevance_scores
        except Exception as e:
            logger.error(f"Error retrieving documents: {str(e)}")
            raise
    
    def clear_collection(self) -> None:
        """
        Clear all documents from the vector store.
        Useful for resetting before uploading a new document.
        """
        try:
            logger.warning("Clearing all documents from collection")
            self.documents.clear()
            self.embeddings.clear()
            self.metadatas.clear()
            # Persist empty state to disk
            self._save_to_disk()
            logger.info("Collection cleared successfully")
        except Exception as e:
            logger.error(f"Error clearing collection: {str(e)}")
            raise
    
    def get_collection_stats(self) -> Dict:
        """
        Get statistics about the current collection.
        
        Returns:
            Dict: Information about the collection (document count, etc.).
        """
        try:
            return {
                "collection_name": self.collection_name,
                "document_count": len(self.documents),
                "metadata": {}
            }
        except Exception as e:
            logger.error(f"Error getting collection stats: {str(e)}")
            raise
    
    def count(self) -> int:
        """Get the number of documents in the store."""
        return len(self.documents)
