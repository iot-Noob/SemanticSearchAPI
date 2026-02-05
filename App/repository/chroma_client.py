# App/repository/chroma_client.py - ENHANCED VERSION
import asyncio
import logging
import uuid
from typing import List, Dict, Any, Optional, Union, Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re
import os

from fastapi import HTTPException, status
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document
from chromadb.errors import InvalidDimensionException

from App.core.settings import settings

logger = logging.getLogger(__name__)

class FastAPIChromaClient:
    """
    Enhanced Chroma client with complete CRUD operations
    """
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        logger.info("🚀 Initializing FastAPIChromaClient...")
        
        self.persist_directory = settings.CHROMADB_PATH
        self.collection_name = settings.COLLECTION_NAME
        self.embedding_model = settings.HUGGINGFACE_MODEL
        
        # Verify path exists
        if not os.path.exists(self.persist_directory):
            logger.warning(f"ChromaDB directory not found at: {self.persist_directory}")
            os.makedirs(self.persist_directory, exist_ok=True)
        
        # Thread pool - Increased for better concurrency
        cpu_count = os.cpu_count() or 4
        self.max_workers = min(32, cpu_count * 4)  # Scale with CPU cores, max 32
        self._thread_pool = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="chroma_worker"
        )
        
        # Semaphore for backpressure control (prevent overwhelming the pool)
        self._semaphore = asyncio.Semaphore(self.max_workers * 2)
        
        logger.info(f"🔧 ChromaDB thread pool: {self.max_workers} workers")
        
        # Content cleaning
        self.clean_prefixes = [
            '[HEADING] ', '[TEXT] ', '[TABLE] ', '[PIN INFO] ', 
            '[REGISTER] ', '[FIGURE REF] ', 'Datasheet: '
        ]
        
        # Initialize
        self._initialize_vectorstore()
        
        logger.info(f"✅ FastAPIChromaClient initialized")
        logger.info(f"📁 Path: {self.persist_directory}")
        logger.info(f"📚 Collection: {self.collection_name}")
        
        try:
            count = self.vectorstore._collection.count()
            logger.info(f"📊 Documents: {count}")
        except Exception as e:
            logger.warning(f"Could not get document count: {e}")
        
        self._initialized = True
    
    def _initialize_vectorstore(self):
        """Initialize vectorstore"""
        try:
            self.vectorstore = Chroma(
                persist_directory=self.persist_directory,
                embedding_function=HuggingFaceEmbeddings(
                    model_name=self.embedding_model,
                ),
                collection_name=self.collection_name
            )
            
            logger.info(f"✅ Vectorstore connected")
            
        except Exception:
            # Collection doesn't exist, create it
            logger.info(f"Collection {self.collection_name} not found, creating...")
            self.vectorstore = Chroma(
                persist_directory=self.persist_directory,
                embedding_function=HuggingFaceEmbeddings(
                    model_name=self.embedding_model,
                ),
                collection_name=self.collection_name,
            )
            logger.info(f"✅ Created new collection: {self.collection_name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize vectorstore: {e}")
            raise
    
    async def _run_in_thread(self, func, *args, **kwargs):
        """Run in thread pool with semaphore for backpressure control"""
        async with self._semaphore:  # Limit concurrent operations
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                self._thread_pool,
                lambda: func(*args, **kwargs)
            )
    
    async def health_check(self) -> Dict[str, Any]:
        """Health check"""
        try:
            count = await self._run_in_thread(self.vectorstore._collection.count)
            
            return {
                "status": "healthy",
                "collection": self.collection_name,
                "document_count": count,
                "embedding_model": self.embedding_model,
                "persist_directory": self.persist_directory,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    # ===================== QUERY OPERATIONS =====================
    
    async def query(
        self,
        query_text: str,
        n_results: int = 8
    ) -> Dict[str, Any]:
        """Query ChromaDB"""
        try:
            # Use direct query for better performance
            collection = self.vectorstore._collection
            
            results = await self._run_in_thread(
                collection.query,
                query_texts=[query_text],
                n_results=n_results,
                include=["documents", "metadatas", "distances"]
            )
            
            if not results['documents'][0]:
                return {
                    "query": query_text,
                    "documents": [],
                    "metadatas": [],
                    "distances": [],
                    "count": 0
                }
            
            # Clean documents
            cleaned_docs = []
            for doc in results['documents'][0]:
                content = doc
                for prefix in self.clean_prefixes:
                    content = content.replace(prefix, '')
                content = re.sub(r'\s+', ' ', content).strip()
                if len(content) > 400:
                    content = content[:400] + "..."
                cleaned_docs.append(content)
            
            return {
                "query": query_text,
                "documents": cleaned_docs,
                "raw_documents": results['documents'][0],
                "metadatas": results['metadatas'][0],
                "distances": results['distances'][0],
                "count": len(results['documents'][0]),
                "datasheets": list(set([m.get('datasheet_name', 'Unknown') for m in results['metadatas'][0]]))
            }
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Query failed: {str(e)}"
            )
    
    # ===================== DELETE OPERATIONS =====================
    
    async def delete_all(self) -> Dict[str, Any]:
        """
        Delete ALL documents from the collection
        WARNING: This is irreversible!
        """
        try:
            collection = self.vectorstore._collection
            count_before = collection.count()
            
            # ChromaDB requires "where" clause to delete all
            # Using a dummy filter that matches everything
            await self._run_in_thread(
                collection.delete,
                where={}  # Empty where clause to match all documents
            )
            
            # Verify deletion
            count_after = collection.count()
            
            logger.warning(f"⚠️ Deleted ALL documents: {count_before} → {count_after}")
            
            return {
                "success": True,
                "message": f"Deleted all documents from collection '{self.collection_name}'",
                "deleted_count": count_before - count_after,
                "remaining_count": count_after,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Delete all failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Delete all failed: {str(e)}"
            )
    
    async def delete_by_ids(self, ids: List[str]) -> Dict[str, Any]:
        """
        Delete specific documents by their IDs
        
        Args:
            ids: List of document IDs to delete
        """
        if not ids:
            return {
                "success": False,
                "message": "No IDs provided",
                "deleted_count": 0
            }
        
        try:
            collection = self.vectorstore._collection
            count_before = collection.count()
            
            # Delete by IDs
            await self._run_in_thread(
                collection.delete,
                ids=ids
            )
            
            # Verify deletion
            count_after = collection.count()
            deleted_count = count_before - count_after
            
            logger.info(f"Deleted {deleted_count} documents by IDs: {ids[:5]}{'...' if len(ids) > 5 else ''}")
            
            return {
                "success": True,
                "message": f"Deleted {deleted_count} documents by IDs",
                "requested_ids": ids,
                "deleted_count": deleted_count,
                "remaining_count": count_after,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Delete by IDs failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Delete by IDs failed: {str(e)}"
            )
    
    async def delete_by_filter(self, filter_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        Delete documents by metadata filter
        
        Args:
            filter_dict: Metadata filter dictionary
            Example: {"datasheet_name": "STM32F103.pdf"}
            Example: {"page": 5, "content_type": "table"}
        """
        if not filter_dict:
            return {
                "success": False,
                "message": "Empty filter provided",
                "deleted_count": 0
            }
        
        try:
            collection = self.vectorstore._collection
            count_before = collection.count()
            
            # First, get IDs of documents matching the filter
            query_result = await self._run_in_thread(
                collection.get,
                where=filter_dict,
                include=["metadatas"]
            )
            
            matching_ids = query_result.get('ids', [])
            matching_count = len(matching_ids)
            
            if matching_ids:
                # Delete matching documents
                await self._run_in_thread(
                    collection.delete,
                    where=filter_dict
                )
            
            # Verify deletion
            count_after = collection.count()
            actual_deleted = count_before - count_after
            
            logger.info(f"Deleted {actual_deleted} documents by filter: {filter_dict}")
            
            return {
                "success": True,
                "message": f"Deleted {actual_deleted} documents matching filter",
                "filter": filter_dict,
                "matching_ids_count": matching_count,
                "deleted_count": actual_deleted,
                "matching_ids": matching_ids[:100],  # Return first 100 IDs
                "remaining_count": count_after,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Delete by filter failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Delete by filter failed: {str(e)}"
            )
    
    async def delete_by_datasheet_name(self, datasheet_name: str) -> Dict[str, Any]:
        """
        Convenience method: Delete all documents from a specific datasheet
        """
        return await self.delete_by_filter({"datasheet_name": datasheet_name})
    
    async def delete_by_page_range(
        self, 
        datasheet_name: str, 
        start_page: int, 
        end_page: int
    ) -> Dict[str, Any]:
        """
        Delete documents from specific pages of a datasheet
        """
        filter_dict = {
            "datasheet_name": datasheet_name,
            "page": {"$gte": start_page, "$lte": end_page}
        }
        return await self.delete_by_filter(filter_dict)
    
    # ===================== GET/INSPECT OPERATIONS =====================
    
    async def get_all(
        self, 
        limit: int = 100, 
        offset: int = 0,
        include_documents: bool = False
    ) -> Dict[str, Any]:
        """
        Get all documents with pagination
        
        Args:
            limit: Maximum number of documents to return
            offset: Starting offset for pagination
            include_documents: Whether to include document content
        """
        try:
            collection = self.vectorstore._collection
            
            # Get documents with pagination
            include_fields = ["metadatas", "embeddings"] if not include_documents else ["documents", "metadatas"]
            
            result = await self._run_in_thread(
                collection.get,
                limit=limit,
                offset=offset,
                include=include_fields
            )
            
            total_count = collection.count()
            returned_count = len(result.get('ids', []))
            
            # Format response
            documents = []
            for i, doc_id in enumerate(result.get('ids', [])):
                doc_data = {
                    "id": doc_id,
                    "metadata": result['metadatas'][i] if result.get('metadatas') else {},
                }
                
                if include_documents and result.get('documents'):
                    content = result['documents'][i]
                    # Clean content for display
                    for prefix in self.clean_prefixes:
                        content = content.replace(prefix, '')
                    content = re.sub(r'\s+', ' ', content).strip()
                    doc_data["content_preview"] = content[:200] + "..." if len(content) > 200 else content
                
                documents.append(doc_data)
            
            return {
                "success": True,
                "total_count": total_count,
                "returned_count": returned_count,
                "limit": limit,
                "offset": offset,
                "has_more": (offset + returned_count) < total_count,
                "documents": documents,
                "datasheets": list(set([doc['metadata'].get('datasheet_name', 'Unknown') for doc in documents])),
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Get all failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Get all failed: {str(e)}"
            )
    
    async def get_by_filter(
        self, 
        filter_dict: Dict[str, Any], 
        limit: int = 100,
        include_documents: bool = False
    ) -> Dict[str, Any]:
        """
        Get documents by metadata filter
        """
        try:
            collection = self.vectorstore._collection
            
            include_fields = ["metadatas"] if not include_documents else ["documents", "metadatas"]
            
            result = await self._run_in_thread(
                collection.get,
                where=filter_dict,
                limit=limit,
                include=include_fields
            )
            
            returned_count = len(result.get('ids', []))
            
            # Format response
            documents = []
            for i, doc_id in enumerate(result.get('ids', [])):
                doc_data = {
                    "id": doc_id,
                    "metadata": result['metadatas'][i] if result.get('metadatas') else {},
                }
                
                if include_documents and result.get('documents'):
                    content = result['documents'][i]
                    # Clean content for display
                    for prefix in self.clean_prefixes:
                        content = content.replace(prefix, '')
                    content = re.sub(r'\s+', ' ', content).strip()
                    doc_data["content"] = content
                    doc_data["content_preview"] = content[:200] + "..." if len(content) > 200 else content
                
                documents.append(doc_data)
            
            return {
                "success": True,
                "filter": filter_dict,
                "count": returned_count,
                "documents": documents,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Get by filter failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Get by filter failed: {str(e)}"
            )
    
    async def get_document_by_id(self, doc_id: str) -> Dict[str, Any]:
        """
        Get a specific document by its ID
        """
        try:
            collection = self.vectorstore._collection
            
            result = await self._run_in_thread(
                collection.get,
                ids=[doc_id],
                include=["documents", "metadatas", "embeddings"]
            )
            
            if not result.get('ids'):
                return {
                    "success": False,
                    "message": f"Document with ID '{doc_id}' not found",
                    "document": None
                }
            
            # Format document
            document = {
                "id": result['ids'][0],
                "metadata": result['metadatas'][0] if result.get('metadatas') else {},
                "content": result['documents'][0] if result.get('documents') else "",
            }
            
            return {
                "success": True,
                "document": document,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Get document by ID failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Get document by ID failed: {str(e)}"
            )
    
    async def list_datasheets(self) -> Dict[str, Any]:
        """
        List all unique datasheets in the collection
        """
        try:
            collection = self.vectorstore._collection
            
            # Get all metadatas
            result = await self._run_in_thread(
                collection.get,
                include=["metadatas"]
            )
            
            datasheets = {}
            for metadata in result.get('metadatas', []):
                datasheet_name = metadata.get('datasheet_name', 'Unknown')
                if datasheet_name not in datasheets:
                    datasheets[datasheet_name] = {
                        "count": 0,
                        "pages": set(),
                        "content_types": set()
                    }
                
                datasheets[datasheet_name]["count"] += 1
                if 'page' in metadata:
                    datasheets[datasheet_name]["pages"].add(metadata['page'])
                if 'content_type' in metadata:
                    datasheets[datasheet_name]["content_types"].add(metadata['content_type'])
            
            # Convert sets to lists for JSON serialization
            formatted_datasheets = []
            for name, info in datasheets.items():
                formatted_datasheets.append({
                    "name": name,
                    "document_count": info["count"],
                    "pages": sorted(list(info["pages"])) if info["pages"] else [],
                    "content_types": list(info["content_types"]) if info["content_types"] else []
                })
            
            return {
                "success": True,
                "datasheets": formatted_datasheets,
                "total_datasheets": len(formatted_datasheets),
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"List datasheets failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"List datasheets failed: {str(e)}"
            )
    
    # ===================== STATISTICS & METRICS =====================
    
    async def get_statistics(self) -> Dict[str, Any]:
        """
        Get collection statistics
        """
        try:
            collection = self.vectorstore._collection
            
            count = collection.count()
            
            # Get sample to determine embedding dimension
            sample = await self._run_in_thread(
                collection.get,
                limit=1,
                include=["embeddings"]
            )
            
            embedding_dim = len(sample.get('embeddings', [[]])[0]) if sample.get('embeddings') else 0
            
            return {
                "success": True,
                "statistics": {
                    "collection_name": self.collection_name,
                    "total_documents": count,
                    "embedding_dimension": embedding_dim,
                    "embedding_model": self.embedding_model,
                    "persist_directory": self.persist_directory,
                },
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Get statistics failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Get statistics failed: {str(e)}"
            )
    
    # ===================== UTILITY METHODS =====================
    
    async def close(self):
        """Cleanup resources"""
        if hasattr(self, '_thread_pool'):
            self._thread_pool.shutdown(wait=False)
        logger.info("ChromaDB client closed")
    
    def __del__(self):
        """Destructor for cleanup"""
        if hasattr(self, '_thread_pool'):
            self._thread_pool.shutdown(wait=False)


# ===================== SINGLETON & HELPER FUNCTIONS =====================

_chroma_client = None

async def get_chroma_client() -> FastAPIChromaClient:
    """Get or create ChromaDB client instance"""
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = FastAPIChromaClient()
    return _chroma_client

async def close_chroma_client():
    """Close ChromaDB client"""
    global _chroma_client
    if _chroma_client:
        await _chroma_client.close()
        _chroma_client = None


# ===================== HELPER FUNCTIONS FOR FASTAPI ROUTES =====================

def create_delete_response_template() -> Dict[str, Any]:
    """Template for delete operation responses"""
    return {
        "operation": "delete",
        "collection": None,
        "deleted_count": 0,
        "remaining_count": 0,
        "timestamp": datetime.now().isoformat()
    }

def create_get_response_template() -> Dict[str, Any]:
    """Template for get operation responses"""
    return {
        "operation": "get",
        "collection": None,
        "count": 0,
        "documents": [],
        "has_more": False,
        "timestamp": datetime.now().isoformat()
    }