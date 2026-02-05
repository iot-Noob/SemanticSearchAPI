from fastapi import APIRouter,Depends,HTTPException,status
from App.repository.chroma_client import get_chroma_client,close_chroma_client 
from contextlib import asynccontextmanager
from App.models.ChromaTestQuery import ChromaQuery
from App.api.dependencies.auth import (
    get_current_user,
)
from typing import Dict,Any
from App.core.LoggingInit import get_core_logger

logfunc=None

@asynccontextmanager
def chroma_context(app:APIRouter):
    global logfunc
    logfunc=get_core_logger(__name__)
    print("start chroma")
    yield
    print("end chroma")

chroma_test_router=APIRouter(prefix="/chroma_tests",tags=["chroma_test"])

@chroma_test_router.post("/query")
async def get_query(data:ChromaQuery,cc=Depends(get_chroma_client),token: Dict[str, Any]=Depends(get_current_user)):
    try:
        res=await cc.direct_query(data.query,data.res)
        return res
        pass
    except Exception:
        raise
    except Exception as e:
        logfunc.error(f"Account deletion error: {e}")
        raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"RAG Fail: {str(e)}"
                )
 

@chroma_test_router.get("/get_health")
async def get_health(cc=Depends(get_chroma_client),token: Dict[str, Any]=Depends(get_current_user)):
    try:
        res=await cc.health_check()
        return res
    except Exception:
        raise
    except Exception as e:
        logfunc.error(f"Account deletion error: {e}")
        raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"RAG Fail: {str(e)}"
                )
