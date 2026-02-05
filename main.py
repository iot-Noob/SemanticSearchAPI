from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from App.api.v1 import app_router
from contextlib import asynccontextmanager
from App.core.LoggingInit import get_core_logger
from App.core.Connector import get_db
from App.repository.chroma_client import FastAPIChromaClient
from sqlalchemy import text
from datetime import datetime, timezone
import asyncio
import time
import os

# Rate limiting
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Circuit breaker
from circuitbreaker import circuit, CircuitBreakerError
from typing import Any, Dict

# Prometheus metrics
from prometheus_fastapi_instrumentator import Instrumentator
from prometheus_client import Counter, Histogram, Gauge, generate_latest

logger = get_core_logger(__name__)

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address, default_limits=["100/minute"])

# Initialize ChromaDB client singleton
chroma_client = None

# ===================== PROMETHEUS METRICS =====================
instrumentator = Instrumentator()

# Request counters
http_requests_total = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status_code']
)

http_request_duration_seconds = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration in seconds',
    ['method', 'endpoint'],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

active_connections = Gauge(
    'active_connections',
    'Number of active connections'
)

rag_queries_total = Counter(
    'rag_queries_total',
    'Total RAG queries',
    ['status']
)

pdf_uploads_total = Counter(
    'pdf_uploads_total',
    'Total PDF uploads',
    ['status']
)


# ===================== CIRCUIT BREAKER =====================
CIRCUIT_BREAKER_FAILURE_THRESHOLD = 5
CIRCUIT_BREAKER_RECOVERY_TIMEOUT = 60  # seconds


@circuit(failure_threshold=CIRCUIT_BREAKER_FAILURE_THRESHOLD, 
         recovery_timeout=CIRCUIT_BREAKER_RECOVERY_TIMEOUT)
async def check_database_health() -> bool:
    """Check database health with circuit breaker protection"""
    try:
        async for db in get_db():
            await db.execute(text("SELECT 1"))
            return True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        raise


@circuit(failure_threshold=CIRCUIT_BREAKER_FAILURE_THRESHOLD, 
         recovery_timeout=CIRCUIT_BREAKER_RECOVERY_TIMEOUT)
async def check_chromadb_health() -> Dict[str, Any]:
    """Check ChromaDB health with circuit breaker protection"""
    global chroma_client
    if chroma_client is None:
        chroma_client = FastAPIChromaClient()
    return await chroma_client.health_check()


@asynccontextmanager
async def lifespans(app: FastAPI):
    global chroma_client
    logger.info("🚀 Main App starting...")
    
    # Initialize ChromaDB client
    try:
        chroma_client = FastAPIChromaClient()
        logger.info("✅ ChromaDB client initialized")
    except Exception as e:
        logger.warning(f"⚠️ ChromaDB initialization failed: {e}")
    
    yield
    
    # Cleanup
    logger.info("🛑 Main App shutting down...")


app = FastAPI(
    title="Datasheet Search Engine", 
    version="1.0.0",
    lifespan=lifespans,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add rate limiter to app state
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ===================== CORS CONFIGURATION =====================
# Get allowed origins from environment or use defaults
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

if ENVIRONMENT == "production":
    # Production: Restrict to specific domains
    ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "").split(",")
    if not ALLOWED_ORIGINS or ALLOWED_ORIGINS == [""]:
        ALLOWED_ORIGINS = ["https://yourdomain.com"]  # Fallback
else:
    # Development: Allow localhost and common dev origins
    ALLOWED_ORIGINS = [
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
        "http://localhost:5173",  # Vite
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["*"],
    max_age=3600,
)

# ===================== MIDDLEWARE =====================

# Request timeout middleware
@app.middleware("http")
async def timeout_middleware(request: Request, call_next):
    """Add timeout to all requests to prevent hanging"""
    try:
        timeout = float(os.getenv("REQUEST_TIMEOUT", "30"))
        return await asyncio.wait_for(call_next(request), timeout=timeout)
    except asyncio.TimeoutError:
        logger.warning(f"Request timeout: {request.url.path}")
        return JSONResponse(
            status_code=504,
            content={"detail": "Request timeout - operation took too long"}
        )

# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses"""
    start_time = time.time()
    response = await call_next(request)
    
    # Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    
    # Performance header
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(round(process_time, 3))
    
    return response

# Metrics middleware
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Track request metrics"""
    start_time = time.time()
    
    # Track active connections
    active_connections.inc()
    
    response = await call_next(request)
    
    # Track metrics
    duration = time.time() - start_time
    method = request.method
    endpoint = request.url.path
    status_code = response.status_code
    
    http_requests_total.labels(
        method=method,
        endpoint=endpoint,
        status_code=str(status_code)
    ).inc()
    
    http_request_duration_seconds.labels(
        method=method,
        endpoint=endpoint
    ).observe(duration)
    
    active_connections.dec()
    
    return response

# ===================== HEALTH CHECK ENDPOINTS =====================

@app.get("/health/liveness", tags=["Health"])
async def liveness():
    """Kubernetes liveness probe - checks if app is running"""
    return {
        "status": "alive",
        "service": "datasheet-search-engine",
        "version": "1.0.0"
    }

@app.get("/health/readiness", tags=["Health"])
async def readiness():
    """
    Kubernetes readiness probe - checks if app is ready to serve traffic.
    Verifies database and ChromaDB connectivity.
    """
    checks = {}
    overall_healthy = True
    
    # Check database
    try:
        db_healthy = await check_database_health()
        checks["database"] = {"status": "healthy" if db_healthy else "unhealthy"}
        if not db_healthy:
            overall_healthy = False
    except CircuitBreakerError:
        checks["database"] = {"status": "open", "message": "Circuit breaker open - service unavailable"}
        overall_healthy = False
    except Exception as e:
        checks["database"] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    # Check ChromaDB
    try:
        chroma_health = await check_chromadb_health()
        checks["chromadb"] = {
            "status": chroma_health.get("status", "unknown"),
            "document_count": chroma_health.get("document_count", 0)
        }
        if chroma_health.get("status") != "healthy":
            overall_healthy = False
    except CircuitBreakerError:
        checks["chromadb"] = {"status": "open", "message": "Circuit breaker open - service unavailable"}
        overall_healthy = False
    except Exception as e:
        checks["chromadb"] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    response = {
        "status": "ready" if overall_healthy else "not_ready",
        "checks": checks,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if not overall_healthy:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail=response)
    
    return response

@app.get("/health/details", tags=["Health"])
async def health_details():
    """Detailed health information"""
    details = {
        "service": "datasheet-search-engine",
        "version": "1.0.0",
        "environment": ENVIRONMENT,
        "checks": {}
    }
    
    # Database details
    try:
        async for db in get_db():
            result = await db.execute("SELECT version()")
            db_version = result.scalar()
            details["checks"]["database"] = {
                "status": "healthy",
                "version": db_version
            }
    except Exception as e:
        details["checks"]["database"] = {
            "status": "unhealthy",
            "error": str(e)
        }
    
    # ChromaDB details
    try:
        chroma_health = await check_chromadb_health()
        details["checks"]["chromadb"] = {
            "status": chroma_health.get("status"),
            "collection": chroma_health.get("collection"),
            "document_count": chroma_health.get("document_count"),
            "embedding_model": chroma_health.get("embedding_model")
        }
    except Exception as e:
        details["checks"]["chromadb"] = {
            "status": "unhealthy",
            "error": str(e)
        }
    
    # Memory info
    import psutil
    process = psutil.Process()
    memory_info = process.memory_info()
    details["memory"] = {
        "rss_mb": round(memory_info.rss / 1024 / 1024, 2),
        "vms_mb": round(memory_info.vms / 1024 / 1024, 2)
    }
    
    details["timestamp"] = datetime.now(timezone.utc).isoformat()
    
    return details

# ===================== METRICS ENDPOINT =====================

@app.get("/metrics", tags=["Monitoring"])
async def metrics():
    """Prometheus metrics endpoint"""
    from fastapi.responses import Response
    return Response(
        content=generate_latest(),
        media_type="text/plain"
    )


# ===================== ROOT ENDPOINT =====================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information"""
    return {
        "service": "Datasheet Search Engine",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "metrics": "/metrics"
    }


# ===================== ERROR HANDLERS =====================

@app.exception_handler(CircuitBreakerError)
async def circuit_breaker_exception_handler(request: Request, exc: CircuitBreakerError):
    """Handle circuit breaker open errors"""
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Service temporarily unavailable - circuit breaker is open",
            "retry_after": CIRCUIT_BREAKER_RECOVERY_TIMEOUT
        }
    )


app.include_router(app_router, prefix="/app/v1")
