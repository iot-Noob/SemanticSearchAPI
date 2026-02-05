from fastapi import APIRouter
from .UserAuth import router
from .Admin import admin_router
from .Users import user_router
from .ChromaTestAPI import chroma_test_router
from .RagSystem import rag_router
from .UploadDatasheet import ds_upload_route
app_router=APIRouter()
app_router.include_router(router,prefix="/auth",tags=["Authentication"])
app_router.include_router(admin_router,prefix="/admin")
app_router.include_router(user_router,prefix="/users")
app_router.include_router(chroma_test_router,prefix="/chroma")
app_router.include_router(rag_router,prefix="/rag_system",tags=["RAG Search"])
app_router.include_router(ds_upload_route,prefix="/add_datasheet",tags=["Add Documentstion"])