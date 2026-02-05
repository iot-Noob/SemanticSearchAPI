from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from App.api.v1 import app_router
from contextlib import asynccontextmanager
from App.core.LoggingInit import get_core_logger
 
@asynccontextmanager
async def lifespans(app:FastAPI):
    print("Main App start")
    yield
    print("Main App End")
    
app = FastAPI(title="Datasheet Search Engine", version="0.0.1",lifespan=lifespans)
logger=get_core_logger(__name__)

# CORS middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust this to your specific needs
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
 
app.include_router(app_router,prefix="/app/v1")
