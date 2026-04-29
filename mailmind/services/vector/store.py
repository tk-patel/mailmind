"""ChromaDB vector store for semantic email search.

Manages persistent vector embeddings of email content with metadata filters.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import chromadb


@dataclass
class SearchResult:
    """Single search result from vector store."""
    email_id: int
    distance: float
    sender_email: str
    received_at: str
    importance_label: str
    category: str


class VectorStore:
    """ChromaDB-backed vector store for email embeddings."""
    
    COLLECTION_NAME = "email_embeddings"
    
    def __init__(self, persist_path: Path) -> None:
        """Initialize ChromaDB client in persistent mode.
        
        Args:
            persist_path: Directory path for ChromaDB storage
        """
        persist_path.mkdir(parents=True, exist_ok=True)
        
        self._client = chromadb.PersistentClient(
            path=str(persist_path),
        )
        
        # Get or create the email embeddings collection
        self._collection = self._client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},  # cosine similarity
        )
    
    def upsert_email(
        self,
        email_id: int,
        text: str,
        embedding: list[float],
        metadata: dict,
    ) -> str:
        """Upsert an email embedding into the vector store.
        
        Args:
            email_id: The database email ID
            text: The email content (used for optional full-text search)
            embedding: The vector embedding
            metadata: Dict with keys: sender_email, received_at, importance_label, category
            
        Returns:
            The ChromaDB document ID (string of email_id)
        """
        doc_id = str(email_id)
        
        self._collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[text],
            metadatas=[metadata],
        )
        
        return doc_id
    
    def search(
        self,
        query_embedding: list[float],
        n_results: int = 10,
        filters: dict | None = None,
    ) -> list[SearchResult]:
        """Semantic search for emails by vector similarity.
        
        Args:
            query_embedding: The query vector
            n_results: Maximum number of results to return
            filters: Optional ChromaDB where filter dict (e.g. {"category": "work"})
            
        Returns:
            List of SearchResult ordered by similarity (closest first)
        """
        where_clause = filters if filters else None
        
        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_clause,
        )
        
        search_results: list[SearchResult] = []
        
        if not results["ids"] or not results["ids"][0]:
            return search_results
        
        ids = results["ids"][0]
        distances = results["distances"][0] if results["distances"] else []
        metadatas = results["metadatas"][0] if results["metadatas"] else []
        
        for idx, doc_id in enumerate(ids):
            meta = metadatas[idx] if idx < len(metadatas) else {}
            distance = distances[idx] if idx < len(distances) else 1.0
            
            search_results.append(
                SearchResult(
                    email_id=int(doc_id),
                    distance=distance,
                    sender_email=meta.get("sender_email", ""),
                    received_at=meta.get("received_at", ""),
                    importance_label=meta.get("importance_label", ""),
                    category=meta.get("category", ""),
                )
            )
        
        return search_results
    
    def delete_email(self, embedding_id: str) -> None:
        """Delete an email embedding by its ChromaDB document ID.
        
        Args:
            embedding_id: The ChromaDB document ID (string)
        """
        self._collection.delete(ids=[embedding_id])
    
    def count(self) -> int:
        """Return the total number of embeddings stored."""
        return self._collection.count()
