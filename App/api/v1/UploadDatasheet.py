from fastapi import APIRouter, Depends, HTTPException, status, Query, Body,File,UploadFile
from contextlib import asynccontextmanager
from typing import Dict, Any 
from App.core.LoggingInit import get_core_logger
from App.api.dependencies.auth import get_current_user, get_current_active_user
from App.models.uploadPDF import upload_pdfs,PDFDatasheetUploadService
from App.schemas.uploadPDFschema import UploadPDFS
ds_upload_route=APIRouter(prefix="/add_datasheets")
logfunc=None
@asynccontextmanager
async def cmuds(app=APIRouter):
    global logfunc
    logfunc=get_core_logger(__name__)
    print("datasheet start ")
    yield
    print("datasheet end ")

 
@ds_upload_route.post("/upload_pdf")
async def get_pdf(  updf:PDFDatasheetUploadService=Depends(PDFDatasheetUploadService),token:Dict[str,Any]=Depends(get_current_user), file: UploadFile = File(...)):
    try:
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(400, "Only .pdf files allowed")
        cuid=token["id"]
        res=await updf.upload_and_process_pdf(file,cuid )
        return res
      
        
    except Exception:
        raise
    except Exception as e:
        logfunc.error(f"Account deletion error: {e}")
        raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"RAG Fail: {str(e)}"
                )
 