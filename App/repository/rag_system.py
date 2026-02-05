# App/core/ai/rag_system.py
"""
RAG System for Datasheet Querying
Combines ChromaDB vector search with Groq LLM
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, AsyncGenerator
from datetime import datetime
import re
import json

from fastapi import HTTPException

from App.repository.chroma_client import get_chroma_client, FastAPIChromaClient
from App.repository.groq_client import groq_client
from App.core.settings import settings
logger = logging.getLogger(__name__)

class RAGSystem:
    """
    RAG System for technical datasheet queries
    """
    
    def __init__(self):
        self.chroma_client = None
        self._initialized = False
        
    async def initialize(self):
        """Initialize RAG system"""
        if self._initialized:
            return
        
        try:
            # Initialize Chroma client
            self.chroma_client = await get_chroma_client()
            
            # Initialize Groq client
            await groq_client.initialize()
            
            logger.info("✅ RAG System initialized")
            self._initialized = True
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize RAG system: {e}")
            raise
    
    def is_available(self) -> bool:
        """Check if RAG system is available"""
        return (self._initialized and 
                self.chroma_client is not None and 
                groq_client.is_available())
    
    def _create_rag_prompt(
        self, 
        question: str, 
        context: str,
        system_prompt: Optional[str] = None
    ) -> str:
        """Create RAG prompt with context"""
        
        if system_prompt is None:
            system_prompt = """You are an expert electrical engineer and microcontroller specialist analyzing technical datasheets.

Your task is to answer technical questions based ONLY on the provided datasheet excerpts.

**INSTRUCTIONS:**
1. Answer based ONLY on the provided context from datasheets
2. Be precise, technical, and accurate
3. Include specific values, parameters, and specifications when available
4. Reference the source datasheet and page numbers
5. If information is not in the context, say: "The provided datasheet excerpts do not contain this information"
6. For technical questions: Include numerical values, specifications, pin/bit functions
7. Format your answer clearly with sections if appropriate

**ANSWER STRUCTURE:**
- Start with a clear direct answer
- Provide technical details from the datasheets
- Include specifications/parameters if available
- Mention limitations or important notes
- Reference datasheet sources"""
        
        prompt = f"""{system_prompt}

**CONTEXT FROM DATASHEETS:**
{context}

**USER QUESTION:**
{question}

**Now provide your expert analysis:**"""
        
        return prompt
    
    def _format_context_for_rag(
        self, 
        documents: List[str], 
        metadatas: List[Dict[str, Any]],
        max_documents: int = 10
    ) -> str:
        """Format retrieved documents for RAG context"""
        
        formatted = []
        
        for i, (doc, meta) in enumerate(zip(documents[:max_documents], metadatas[:max_documents])):
            # Get metadata
            source = meta.get('datasheet_name', 'Unknown')
            page = meta.get('page', 'N/A')
            content_type = meta.get('content_type', 'text')
            
            # Clean document content
            content = doc
            if len(content) > 500:
                content = content[:500] + "..."
            
            formatted.append(
                f"[Source: {source} | Page: {page} | Type: {content_type}]\n"
                f"{content}\n"
                f"{'-'*60}"
            )
        
        return "\n\n".join(formatted)
    
    async def query(
        self,
        question: str,
        n_results: int = 8,
        max_context_docs: int = 5,
        system_prompt: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Complete RAG query: Search + LLM generation
        
        Args:
            question: User question
            n_results: Number of documents to retrieve
            max_context_docs: Maximum documents to include in context
            system_prompt: Custom system prompt
        """
        start_time = datetime.now()
        
        if not self.is_available():
            raise HTTPException(
                status_code=503,
                detail="RAG system not available. Check ChromaDB and Groq configuration."
            )
        
        try:
            # Step 1: Retrieve relevant documents
            retrieval_start = datetime.now()
            search_result = await self.chroma_client.query(
                query_text=question,
                n_results=n_results
            )
            retrieval_time = (datetime.now() - retrieval_start).total_seconds()
            
            if search_result['count'] == 0:
                return {
                    "success": False,
                    "question": question,
                    "answer": "No relevant information found in the datasheet database.",
                    "sources": [],
                    "retrieval_count": 0,
                    "retrieval_time": retrieval_time,
                    "generation_time": 0,
                    "total_time": (datetime.now() - start_time).total_seconds()
                }
            
            # Step 2: Format context for LLM
            context = self._format_context_for_rag(
                documents=search_result['documents'],
                metadatas=search_result['metadatas'],
                max_documents=max_context_docs
            )
            
            # Step 3: Generate prompt
            prompt = self._create_rag_prompt(
                question=question,
                context=context,
                system_prompt=system_prompt
            )
            
            # Step 4: Generate answer with LLM
            generation_start = datetime.now()
            llm_result = await groq_client.generate(prompt=prompt)
            generation_time = (datetime.now() - generation_start).total_seconds()
            
            if not llm_result['success']:
                raise HTTPException(
                    status_code=500,
                    detail=f"LLM generation failed: {llm_result.get('error', 'Unknown error')}"
                )
            
            total_time = (datetime.now() - start_time).total_seconds()
            
            # Format sources for response
            sources = []
            for i, meta in enumerate(search_result['metadatas'][:max_context_docs]):
                sources.append({
                    "datasheet": meta.get('datasheet_name', 'Unknown'),
                    "page": meta.get('page', 'N/A'),
                    "content_type": meta.get('content_type', 'text'),
                    "excerpt": search_result['documents'][i][:200] + "..." if len(search_result['documents'][i]) > 200 else search_result['documents'][i]
                })
            
            return {
                "success": True,
                "question": question,
                "answer": llm_result['content'],
                "sources": sources,
                "context_length": len(context),
                "retrieval_count": search_result['count'],
                "retrieval_time": round(retrieval_time, 3),
                "generation_time": round(generation_time, 3),
                "total_time": round(total_time, 3),
                "model": llm_result.get('model', 'unknown'),
                "datasheets": search_result.get('datasheets', [])
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"RAG query error: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"RAG query failed: {str(e)}"
            )
    
    async def query_stream(
        self,
        question: str,
        n_results: int = 8,
        max_context_docs: int = 5,
        system_prompt: Optional[str] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream RAG response
        
        Args:
            question: User question
            n_results: Number of documents to retrieve
            max_context_docs: Maximum documents to include in context
            system_prompt: Custom system prompt
        """
        start_time = datetime.now()
        
        if not self.is_available():
            yield {
                "type": "error",
                "error": "RAG system not available. Check ChromaDB and Groq configuration.",
                "success": False
            }
            return
        
        try:
            # Step 1: Retrieve relevant documents (send as initial message)
            retrieval_start = datetime.now()
            search_result = await self.chroma_client.query(
                query_text=question,
                n_results=n_results
            )
            retrieval_time = (datetime.now() - retrieval_start).total_seconds()
            
            if search_result['count'] == 0:
                yield {
                    "type": "complete",
                    "question": question,
                    "answer": "No relevant information found in the datasheet database.",
                    "sources": [],
                    "success": True,
                    "retrieval_count": 0,
                    "retrieval_time": retrieval_time
                }
                return
            
            # Step 2: Format context for LLM
            context = self._format_context_for_rag(
                documents=search_result['documents'],
                metadatas=search_result['metadatas'],
                max_documents=max_context_docs
            )
            
            # Step 3: Create prompt
            prompt = self._create_rag_prompt(
                question=question,
                context=context,
                system_prompt=system_prompt
            )
            
            # Format sources for response
            sources = []
            for i, meta in enumerate(search_result['metadatas'][:max_context_docs]):
                sources.append({
                    "datasheet": meta.get('datasheet_name', 'Unknown'),
                    "page": meta.get('page', 'N/A'),
                    "content_type": meta.get('content_type', 'text'),
                    "excerpt": search_result['documents'][i][:150] + "..." if len(search_result['documents'][i]) > 150 else search_result['documents'][i]
                })
            
            # Send retrieval info first
            yield {
                "type": "retrieval_complete",
                "question": question,
                "retrieval_count": search_result['count'],
                "retrieval_time": round(retrieval_time, 3),
                "datasheets": search_result.get('datasheets', []),
                "sources": sources,
                "context_length": len(context)
            }
            
            # Step 4: Stream LLM response
            full_response = ""
            generation_start = datetime.now()
            
            async for chunk in groq_client.generate_stream(prompt=prompt):
                if chunk.get('type') == 'chunk' and chunk.get('success'):
                    content = chunk.get('content', '')
                    full_response += content
                    yield {
                        "type": "chunk",
                        "content": content,
                        "success": True
                    }
                elif chunk.get('type') == 'complete':
                    generation_time = (datetime.now() - generation_start).total_seconds()
                    total_time = (datetime.now() - start_time).total_seconds()
                    
                    yield {
                        "type": "complete",
                        "full_response": full_response,
                        "generation_time": round(generation_time, 3),
                        "total_time": round(total_time, 3),
                        "model": settings.GROQ_MODEL if hasattr(settings, 'GROQ_MODEL') else 'unknown',
                        "success": True
                    }
                elif chunk.get('type') == 'error':
                    yield chunk
                    
        except Exception as e:
            logger.error(f"RAG stream error: {e}")
            yield {
                "type": "error",
                "error": str(e),
                "success": False
            }
    
    async def debug_query(
        self,
        question: str,
        n_results: int = 8
    ) -> Dict[str, Any]:
        """
        Debug query - shows retrieval results without LLM generation
        """
        if not self.is_available():
            raise HTTPException(
                status_code=503,
                detail="RAG system not available"
            )
        
        try:
            # Retrieve documents
            search_result = await self.chroma_client.query(
                query_text=question,
                n_results=n_results
            )
            
            # Format detailed results
            detailed_results = []
            for i, (raw_doc, clean_doc, meta) in enumerate(zip(
                search_result.get('raw_documents', []),
                search_result.get('documents', []),
                search_result.get('metadatas', [])
            )):
                detailed_results.append({
                    "rank": i + 1,
                    "datasheet": meta.get('datasheet_name', 'Unknown'),
                    "page": meta.get('page', 'N/A'),
                    "content_type": meta.get('content_type', 'text'),
                    "is_technical": meta.get('is_technical', False),
                    "is_heading": meta.get('is_heading', False),
                    "raw_content": raw_doc[:300] + "..." if len(raw_doc) > 300 else raw_doc,
                    "clean_content": clean_doc,
                    "metadata": meta
                })
            
            return {
                "question": question,
                "retrieval_count": search_result['count'],
                "datasheets": search_result.get('datasheets', []),
                "results": detailed_results,
                "prompt_preview": self._create_rag_prompt(
                    question=question,
                    context=self._format_context_for_rag(
                        documents=search_result['documents'],
                        metadatas=search_result['metadatas'],
                        max_documents=min(3, len(search_result['documents']))
                    )
                )[:500] + "..."  # Preview of what would be sent to LLM
            }
            
        except Exception as e:
            logger.error(f"Debug query error: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Debug query failed: {str(e)}"
            )
    
    async def health_check(self) -> Dict[str, Any]:
        """Health check for RAG system"""
        try:
            # Check ChromaDB
            chroma_health = await self.chroma_client.health_check()
            
            # Check Groq
            groq_available = groq_client.is_available()
            
            return {
                "status": "healthy" if chroma_health.get('status') == 'healthy' and groq_available else "degraded",
                "chromadb": chroma_health,
                "groq_available": groq_available,
                "initialized": self._initialized,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

# Singleton RAG system
rag_system = RAGSystem()