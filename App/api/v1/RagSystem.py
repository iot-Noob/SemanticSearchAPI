# app/api/routes/rag_routes.py - CLEANED & OPTIMIZED VERSION
from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from contextlib import asynccontextmanager
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import json

from App.core.LoggingInit import get_core_logger
from App.api.dependencies.auth import get_current_user, get_current_active_user
from App.repository.rag_system import rag_system
from App.repository.chroma_client import get_chroma_client
import datetime

logger = get_core_logger(__name__)

# ===================== ESSENTIAL REQUEST MODELS =====================

class RAGQueryRequest(BaseModel):
    """Main RAG query request"""
    question: str
    n_results: int = Field(8, ge=1, le=20)
    max_context_docs: int = Field(5, ge=1, le=10)
    system_prompt: Optional[str] = None

class DeleteRequest(BaseModel):
    """Base delete request with confirmation"""
    confirm: bool = False

# ===================== LIFESPAN =====================

@asynccontextmanager
async def rag_lifespan(app):
    """Initialize RAG system on startup"""
    logger.info("🚀 Initializing RAG System...")
    try:
        await rag_system.initialize()
        logger.info("✅ RAG System initialized successfully")
    except Exception as e:
        logger.error(f"❌ Failed to initialize RAG system: {e}")
    
    yield
    
    logger.info("👋 Shutting down RAG System")

# ===================== ROUTER =====================

rag_router = APIRouter(prefix="/rag", tags=["RAG Search"])

# ===================== ESSENTIAL HEALTH ENDPOINTS =====================

@rag_router.get("/health")
async def rag_health_check():
    """Check RAG system health"""
    try:
        health = await rag_system.health_check()
        return health
    except Exception as e:
        logger.error(f"Health check error: {e}")
        return {
            "status": "unhealthy",
            "error": str(e)
        }

# ===================== CORE QUERY ENDPOINTS =====================

@rag_router.post("/query")
async def rag_query(
    request: RAGQueryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Query RAG system for datasheet information
    """
    try:
        if not rag_system.is_available():
            await rag_system.initialize()
            
        result = await rag_system.query(
            question=request.question,
            n_results=request.n_results,
            max_context_docs=request.max_context_docs,
            system_prompt=request.system_prompt
        )
        
        logger.info(f"User {current_user.get('username', 'anonymous')} query: {request.question[:100]}...")
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"RAG query error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG query failed: {str(e)}"
        )

@rag_router.post("/query/stream")
async def rag_query_stream(
    request: RAGQueryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Stream RAG response
    """
    from fastapi.responses import StreamingResponse
    
    async def event_generator():
        """Generate Server-Sent Events"""
        try:
            if not rag_system.is_available():
                await rag_system.initialize()
            
            async for chunk in rag_system.query_stream(
                question=request.question,
                n_results=request.n_results,
                max_context_docs=request.max_context_docs,
                system_prompt=request.system_prompt
            ):
                yield f"data: {json.dumps(chunk)}\n\n"
                
        except Exception as e:
            error_chunk = {
                "type": "error",
                "error": str(e),
                "success": False
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )

# ===================== ESSENTIAL ADMIN ENDPOINTS =====================

@rag_router.get("/documents")
async def get_documents(
    limit: int = Query(50, ge=1, le=500),
    datasheet_name: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_active_user)
):
    """
    Get documents from vector store (Admin only)
    """
    try:
        chroma_client = await get_chroma_client()
        
        if datasheet_name:
            result = await chroma_client.get_by_filter(
                filter_dict={"datasheet_name": datasheet_name},
                limit=limit,
                include_documents=False
            )
        else:
            result = await chroma_client.get_all(
                limit=limit,
                offset=0,
                include_documents=False
            )
        
        return result
        
    except Exception as e:
        logger.error(f"Get documents error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get documents: {str(e)}"
        )

@rag_router.delete("/documents/all")
async def delete_all_documents(
    confirm: bool = Query(False, description="Must be True to confirm deletion"),
    current_user: Dict[str, Any] = Depends(get_current_active_user)
):
    """
    DELETE ALL documents from vector store (ADMIN ONLY)
    """
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation required. Set confirm=True to delete all documents."
        )
    
    try:
        chroma_client = await get_chroma_client()
        result = await chroma_client.delete_all()
        
        logger.warning(f"⚠️ User {current_user.get('username')} deleted ALL documents")
        return result
        
    except Exception as e:
        logger.error(f"Delete all error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete all documents: {str(e)}"
        )

@rag_router.delete("/documents/datasheet/{datasheet_name}")
async def delete_datasheet(
    datasheet_name: str,
    confirm: bool = Query(False, description="Confirm deletion"),
    current_user: Dict[str, Any] = Depends(get_current_active_user)
):
    """
    Delete documents from a specific datasheet
    """
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Confirmation required. Set confirm=True to delete datasheet '{datasheet_name}'."
        )
    
    try:
        chroma_client = await get_chroma_client()
        result = await chroma_client.delete_by_datasheet_name(datasheet_name)
        
        logger.warning(f"User {current_user.get('username')} deleted datasheet: {datasheet_name}")
        return result
        
    except Exception as e:
        logger.error(f"Delete datasheet error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete datasheet: {str(e)}"
        )

# ===================== UTILITY ENDPOINTS =====================

@rag_router.get("/datasheets")
async def list_datasheets(
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    List all datasheets in the vector store
    """
    try:
        chroma_client = await get_chroma_client()
        return await chroma_client.list_datasheets()
        
    except Exception as e:
        logger.error(f"List datasheets error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list datasheets: {str(e)}"
        )

@rag_router.get("/stats")
async def get_system_stats(
    current_user: Dict[str, Any] = Depends(get_current_active_user)
):
    """
    Get system statistics
    """
    try:
        chroma_client = await get_chroma_client()
        chroma_stats = await chroma_client.get_statistics()
        rag_health = await rag_system.health_check()
        
        return {
            "chromadb": chroma_stats,
            "rag_system": rag_health,
            "timestamp": datetime.datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"System stats error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system stats: {str(e)}"
        )

@rag_router.get("/test")
async def rag_test():
    """
    Simple test endpoint to verify RAG works
    """
    try:
        if not rag_system.is_available():
            await rag_system.initialize()
        
        result = await rag_system.query(
            question="What is ATMEGA48P?",
            n_results=2,
            max_context_docs=2
        )
        
        return {
            "status": "success",
            "rag_available": rag_system.is_available(),
            "answer_length": len(result.get('answer', '')),
            "sources_count": len(result.get('sources', []))
        }
        
    except Exception as e:
        return {
            "status": "error",
            "rag_available": rag_system.is_available(),
            "error": str(e)
        }