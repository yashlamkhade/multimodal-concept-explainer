"""
VectorStore module for managing persistent ChromaDB storage.
Handles initialization, document storage, retrieval, and cleanup operations
with proper error handling and logging.
"""

import chromadb
from chromadb.config import Settings
from typing import List, Dict, Tuple
import logging
import os

# Configure logging
logger = logging.getLogger(__name__)

# Path to persistent ChromaDB storage
CHROMA_DB_DIR = "./chroma_db"


class VectorStore:
    """
    Manages vector storage and retrieval using ChromaDB.
    Provides persistent storage with SQLite backend for production use.
    """
    
    def __init__(self, collection_name: str = "documents"):
        """
        Initialize the ChromaDB vector store with persistent storage.
        
        Args:
            collection_name (str): Name of the collection to use/create.
        """
        try:
            # Ensure chroma_db directory exists
            os.makedirs(CHROMA_DB_DIR, exist_ok=True)
            
            logger.info(f"Initializing ChromaDB with collection: {collection_name}")
            
            # Create persistent client with SQLite backend
            settings = Settings(
                chroma_db_impl="duckdb",
                persist_directory=CHROMA_DB_DIR,
                anonymized_telemetry=False
            )
            self.client = chromadb.Client(settings)
            
            # Get or create collection
            self.collection = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"}  # Use cosine similarity
            )
            
            logger.info(f"ChromaDB initialized successfully with collection: {collection_name}")
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {str(e)}")
            raise

    def add_documents(self, documents: List[str], embeddings: List[List[float]], 
                     metadatas: List[Dict] = None) -> None:
        """
        Add documents with their embeddings to the vector store.
        
        Args:
            documents (List[str]): List of document texts.
            embeddings (List[List[float]]): List of embedding vectors.
            metadatas (List[Dict], optional): Metadata for each document (e.g., source, page number).
            
        Raises:
            ValueError: If documents and embeddings length mismatch.
        """
        if len(documents) != len(embeddings):
            raise ValueError(f"Documents ({len(documents)}) and embeddings ({len(embeddings)}) count mismatch")
        
        if metadatas is None:
            metadatas = [{} for _ in documents]
        
        try:
            # Generate unique IDs for documents
            ids = [f"doc_{i}_{hash(doc)}" for i, doc in enumerate(documents)]
            
            logger.debug(f"Adding {len(documents)} documents to vector store")
            
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                metadatas=metadatas,
                documents=documents
            )
            
            logger.info(f"Successfully added {len(documents)} documents to vector store")
        except Exception as e:
            logger.error(f"Error adding documents to vector store: {str(e)}")
            raise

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
        if self.collection.count() == 0:
            raise ValueError("Vector store is empty. Please upload and process documents first.")
        
        try:
            logger.debug(f"Retrieving top {top_k} documents for query")
            
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k
            )
            
            # Extract documents and distances from results
            documents = results["documents"][0] if results["documents"] else []
            distances = results["distances"][0] if results["distances"] else []
            
            # Convert distances to similarity scores (cosine distance -> cosine similarity)
            # For cosine similarity: similarity = 1 - distance
            relevance_scores = [1 - d for d in distances]
            
            logger.debug(f"Retrieved {len(documents)} documents")
            return documents, relevance_scores
        except Exception as e:
            logger.error(f"Error retrieving documents: {str(e)}")
            raise

    def clear_collection(self) -> None:
        """
        Clear all documents from the current collection.
        Useful for resetting before uploading a new document.
        """
        try:
            logger.warning("Clearing all documents from collection")
            self.client.delete_collection(name=self.collection.name)
            self.collection = self.client.get_or_create_collection(
                name=self.collection.name,
                metadata={"hnsw:space": "cosine"}
            )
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
            count = self.collection.count()
            return {
                "collection_name": self.collection.name,
                "document_count": count,
                "metadata": self.collection.metadata
            }
        except Exception as e:
            logger.error(f"Error getting collection stats: {str(e)}")
            raise
