# App/core/ai/groq_client.py - SIMPLIFIED VERSION
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from typing import Optional, Dict, Any, AsyncGenerator
import logging
from datetime import datetime
import asyncio

from App.core.settings import settings

logger = logging.getLogger(__name__)

class GroqClient:
    """Simple Groq client using LangChain directly"""
    
    def __init__(self):
        self.llm = None
        self._initialized = False
    
    async def initialize(self):
        """Initialize the Groq client"""
        if self._initialized:
            return
        
        try:
            # Get API key
            api_key = settings.GROQ_API_KEY.get_secret_value()
            
            if not api_key:
                logger.warning("⚠️ GROQ_API_KEY not configured")
                return
            
            # Create LangChain Groq client directly
            self.llm = ChatGroq(
                model=settings.GROQ_MODEL,
                temperature=0.1,
                max_tokens=getattr(settings, 'MAX_TOKENS', 4096),
                api_key=api_key,
                max_retries=2,
                timeout=30.0,
                streaming=True,  # Enable streaming
            )
            
            logger.info(f"✅ Groq client initialized: {settings.GROQ_MODEL}")
            self._initialized = True
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize Groq: {e}")
    
    def is_available(self) -> bool:
        """Check if client is available"""
        return self._initialized and self.llm is not None
    
    async def generate(
        self, 
        prompt: str, 
        system_prompt: Optional[str] = None
    ) -> Dict[str, Any]:
        """Generate response - LangChain handles async natively"""
        if not self.is_available():
            return {"error": "Groq not configured", "success": False}
        
        start_time = datetime.now()
        
        try:
            # Create prompt
            messages = []
            if system_prompt:
                messages.append(("system", system_prompt))
            messages.append(("human", prompt))
            
            prompt_template = ChatPromptTemplate.from_messages(messages)
            
            # Create chain and invoke ASYNC
            chain = prompt_template | self.llm
            
            # LangChain's ainvoke() is already async and non-blocking!
            response = await chain.ainvoke({"input": prompt})
            
            duration = (datetime.now() - start_time).total_seconds()
            
            return {
                "success": True,
                "content": response.content,
                "model": settings.GROQ_MODEL,
                "duration": duration,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Groq generation error: {e}")
            duration = (datetime.now() - start_time).total_seconds()
            return {
                "success": False,
                "error": str(e),
                "duration": duration
            }
    
    async def generate_stream(
        self, 
        prompt: str, 
        system_prompt: Optional[str] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream response - LangChain handles streaming natively"""
        if not self.is_available():
            yield {"error": "Groq not configured", "success": False}
            return
        
        start_time = datetime.now()
        full_response = ""
        
        try:
            # Create prompt
            messages = []
            if system_prompt:
                messages.append(("system", system_prompt))
            messages.append(("human", prompt))
            
            prompt_template = ChatPromptTemplate.from_messages(messages)
            
            # Create chain with streaming
            chain = prompt_template | self.llm.bind(streaming=True)
            
            # Stream using LangChain's native astream()
            async for chunk in chain.astream({"input": prompt}):
                if hasattr(chunk, 'content'):
                    content = chunk.content
                    full_response += content
                    
                    yield {
                        "type": "chunk",
                        "content": content,
                        "success": True
                    }
            
            duration = (datetime.now() - start_time).total_seconds()
            
            yield {
                "type": "complete",
                "full_response": full_response,
                "duration": duration,
                "success": True
            }
            
        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield {
                "type": "error",
                "error": str(e),
                "success": False
            }

# Singleton instance
groq_client = GroqClient()