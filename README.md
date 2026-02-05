# Semantic Search API - Datasheet Search Engine

A powerful FastAPI-based semantic search engine that uses RAG (Retrieval-Augmented Generation) to search and query technical datasheets. Built with ChromaDB for vector storage, LangChain for RAG orchestration, and Groq's LLM for intelligent responses.

## 🚀 Features

- **Semantic Search**: Advanced vector-based search using embeddings
- **RAG System**: Retrieval-Augmented Generation for intelligent Q&A
- **PDF Upload**: Upload and process technical datasheets automatically
- **User Authentication**: JWT-based authentication with role-based access control
- **Vector Database**: ChromaDB for efficient similarity search
- **Streaming Responses**: Real-time streaming of LLM responses
- **Admin Dashboard**: Manage documents and view system statistics

## 📋 Table of Contents

- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [API Endpoints](#api-endpoints)
- [Testing](#testing)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)

## 🔧 Prerequisites

- **Python 3.9+**
- **PostgreSQL 12+** (for user management)
- **Groq API Key** (for LLM integration)
- **Git** (for version control)

## 📦 Installation

### 1. Clone the Repository

```bash
git clone <your-repo-url>
cd SemanticSearchAPI
```

### 2. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up PostgreSQL Database

Create a PostgreSQL database for user management:

```sql
CREATE DATABASE learn;
CREATE USER talha WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE learn TO talha;
```

### 5. Configure Environment Variables

Create a `.env` file in the project root:

```env
# Security
SECRET_KEY="your-secret-key-here"
ALGORITHM="HS256"
ACCESS_TOKEN_EXPIRE_MINUTES=790

# Database - PostgreSQL Configuration
DATABASE_HOST="127.0.0.1"
DATABASE_PORT="5432"
DATABASE_USER="your_db_user"
DATABASE_PASSWORD="your_db_password"
DATABASE_NAME="learn"
DATABASE_SCHEMA="public"

# Async settings
ASYNC_MODE=true

# Connection Pool Settings
DATABASE_POOL_SIZE=20
DATABASE_MAX_OVERFLOW=40
DATABASE_POOL_RECYCLE=3600
DATABASE_POOL_TIMEOUT=30
DATABASE_ECHO=false

# Logging
LOG_FILEPATH="./logs/"

# Argon2 Hashing
MEMORY_COST=65536
PARALLELISM=2
HASH_LENGTH=32
SALT_LENGTH=32

# Groq API Configuration
GROQ_API_KEY="your-groq-api-key"
GROQ_MODEL="llama-3.3-70b-versatile"
MAX_TOKENS=5000

# ChromaDB Configuration
CHROMADB_PATH="./App/chromadb/chroma_unified_datasheets"
COLLECTION_NAME="all_datasheets"
HUGGINGFACE_MODEL="BAAI/bge-base-en-v1.5"

# PDF Storage
PDF_DIR="./PDF"
```

**Important Configuration Notes:**
- `SECRET_KEY`: Generate a secure random key using `openssl rand -hex 32`
- `GROQ_API_KEY`: Get your free API key from [Groq Console](https://console.groq.com)
- `DATABASE_*`: Update with your PostgreSQL credentials

## 🏃 Running the Application

### Development Mode

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Production Mode

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

The API will be available at:
- **API Base URL**: `http://localhost:8000`
- **Interactive Docs**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

## 📚 API Endpoints

### Authentication Endpoints

#### 1. User Signup
**POST** `/app/v1/auth/basic_auth/signup`

Register a new user account.

**Request Body:**
```json
{
  "name": "John Doe",
  "email": "john@example.com",
  "password": "SecurePass123!",
  "profile_pic": "https://example.com/pic.jpg"
}
```

**Response:**
```json
{
  "id": 1,
  "name": "John Doe",
  "email": "john@example.com",
  "profile_pic": "https://example.com/pic.jpg"
}
```

**Password Requirements:**
- Minimum 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one digit
- At least one special character

#### 2. User Login
**POST** `/app/v1/auth/basic_auth/login`

Authenticate and receive access tokens.

**Request Body:**
```json
{
  "username": "john@example.com",
  "password": "SecurePass123!"
}
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

### RAG Search Endpoints

#### 3. Query RAG System
**POST** `/app/v1/rag_system/rag/query`

Search datasheets and get AI-powered answers.

**Headers:**
```
Authorization: Bearer <your_access_token>
```

**Request Body:**
```json
{
  "question": "What is the maximum voltage for the LM7805 regulator?",
  "n_results": 8,
  "max_context_docs": 5,
  "system_prompt": "You are a helpful electronics expert."
}
```

**Response:**
```json
{
  "answer": "The LM7805 voltage regulator has a maximum input voltage of 35V...",
  "sources": [
    {
      "datasheet_name": "LM7805_datasheet.pdf",
      "page": 3,
      "content": "Maximum input voltage: 35V",
      "similarity_score": 0.92
    }
  ],
  "metadata": {
    "query_time": 1.23,
    "model": "llama-3.3-70b-versatile",
    "documents_retrieved": 5
  }
}
```

#### 4. Stream RAG Response
**POST** `/app/v1/rag_system/rag/query/stream`

Get streaming responses for real-time output.

**Headers:**
```
Authorization: Bearer <your_access_token>
```

**Request Body:** Same as Query RAG System

**Response:** Server-Sent Events (SSE) stream

#### 5. List Datasheets
**GET** `/app/v1/rag_system/rag/datasheets`

Get a list of all available datasheets.

**Headers:**
```
Authorization: Bearer <your_access_token>
```

**Response:**
```json
{
  "datasheets": [
    {
      "name": "LM7805_datasheet.pdf",
      "document_count": 45,
      "uploaded_at": "2024-01-15T10:30:00Z"
    }
  ],
  "total": 1
}
```

### Document Management Endpoints

#### 6. Upload Datasheet
**POST** `/app/v1/add_datasheet/add_datasheets/upload_pdf`

Upload a PDF datasheet for processing.

**Headers:**
```
Authorization: Bearer <your_access_token>
Content-Type: multipart/form-data
```

**Form Data:**
- `file`: PDF file (required)

**Response:**
```json
{
  "status": "success",
  "message": "PDF processed successfully",
  "datasheet_name": "LM7805_datasheet.pdf",
  "chunks_created": 45
}
```

#### 7. Get Documents (Admin Only)
**GET** `/app/v1/rag_system/rag/documents`

Retrieve documents from the vector store.

**Query Parameters:**
- `limit`: Number of documents (1-500, default: 50)
- `datasheet_name`: Filter by datasheet name (optional)

**Headers:**
```
Authorization: Bearer <your_access_token>
```

#### 8. Delete Datasheet (Admin Only)
**DELETE** `/app/v1/rag_system/rag/datasheet/{datasheet_name}`

Delete all documents from a specific datasheet.

**Query Parameters:**
- `confirm`: Must be `true` to confirm deletion

**Headers:**
```
Authorization: Bearer <your_access_token>
```

#### 9. Delete All Documents (Admin Only)
**DELETE** `/app/v1/rag_system/rag/documents/all`

Delete all documents from the vector store.

**Query Parameters:**
- `confirm`: Must be `true` to confirm deletion

**Headers:**
```
Authorization: Bearer <your_access_token>
```

### System Endpoints

#### 10. RAG Health Check
**GET** `/app/v1/rag_system/rag/health`

Check the health status of the RAG system.

**Response:**
```json
{
  "status": "healthy",
  "chroma_connected": true,
  "collection_exists": true,
  "document_count": 450
}
```

#### 11. System Statistics (Admin Only)
**GET** `/app/v1/rag_system/rag/stats`

Get detailed system statistics.

**Headers:**
```
Authorization: Bearer <your_access_token>
```

**Response:**
```json
{
  "total_documents": 450,
  "total_datasheets": 10,
  "collection_name": "all_datasheets",
  "embedding_model": "BAAI/bge-base-en-v1.5",
  "llm_model": "llama-3.3-70b-versatile"
}
```

## 🧪 Testing

### Test Data

Sample datasheets are provided in the `test/` directory for evaluation purposes.

### Running Tests

#### 1. Test Authentication

```bash
python test.py
```

This will test the authentication flow with sample credentials.

#### 2. Test RAG System via API

**Using cURL:**

```bash
# Login
curl -X POST "http://localhost:8000/app/v1/auth/basic_auth/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"your@email.com","password":"YourPassword123!"}'

# Query RAG (replace TOKEN with your access token)
curl -X POST "http://localhost:8000/app/v1/rag_system/rag/query" \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the operating voltage?","n_results":5}'
```

**Using Python:**

```python
import requests

# Login
response = requests.post(
    "http://localhost:8000/app/v1/auth/basic_auth/login",
    json={"username": "your@email.com", "password": "YourPassword123!"}
)
token = response.json()["access_token"]

# Query RAG
response = requests.post(
    "http://localhost:8000/app/v1/rag_system/rag/query",
    headers={"Authorization": f"Bearer {token}"},
    json={
        "question": "What is the maximum operating temperature?",
        "n_results": 5
    }
)
print(response.json())
```

#### 3. Upload Test Datasheet

```bash
curl -X POST "http://localhost:8000/app/v1/add_datasheet/add_datasheets/upload_pdf" \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@/path/to/datasheet.pdf"
```

### Interactive API Testing

Visit `http://localhost:8000/docs` for the interactive Swagger UI where you can:
1. Test all endpoints
2. View request/response schemas
3. Authenticate and use protected endpoints

## 🛠️ Technology Stack

### Core Framework
- **FastAPI**: Modern, fast web framework for building APIs
- **Uvicorn**: ASGI server for running FastAPI applications

### Database & Storage
- **PostgreSQL**: Relational database for user management
- **SQLAlchemy**: ORM for database operations
- **ChromaDB**: Vector database for semantic search
- **Alembic**: Database migration tool

### AI & Machine Learning
- **LangChain**: Framework for LLM application development
- **LangChain-Groq**: Integration with Groq's LLM API
- **HuggingFace Transformers**: Embedding models
- **Sentence Transformers**: Text embedding generation
- **BAAI/bge-base-en-v1.5**: Embedding model for semantic search

### Authentication & Security
- **Python-JOSE**: JWT token creation and validation
- **Argon2-CFFI**: Password hashing
- **Passlib**: Password hashing utilities
- **Python-Multipart**: File upload handling

### Utilities
- **Pydantic**: Data validation and settings management
- **Python-dotenv**: Environment variable management
- **Rich**: Beautiful terminal output
- **Asyncio**: Asynchronous programming support

## 📁 Project Structure

```
SemanticSearchAPI/
├── App/
│   ├── api/
│   │   ├── dependencies/      # Auth dependencies
│   │   └── v1/                # API version 1 routes
│   │       ├── UserAuth.py    # Authentication endpoints
│   │       ├── RagSystem.py   # RAG search endpoints
│   │       ├── UploadDatasheet.py  # PDF upload endpoints
│   │       ├── Admin.py       # Admin endpoints
│   │       └── Users.py       # User management
│   ├── core/                  # Core utilities
│   │   ├── Connector.py       # Database connection
│   │   └── LoggingInit.py     # Logging configuration
│   ├── models/                # Pydantic models
│   ├── repository/            # Data access layer
│   │   ├── rag_system.py      # RAG system logic
│   │   └── chroma_client.py   # ChromaDB client
│   ├── schemas/               # Response schemas
│   └── Security.py            # Security utilities
├── chromadb/                  # Vector database storage
├── logs/                      # Application logs
├── test/                      # Test files and sample data
├── main.py                    # Application entry point
├── requirements.txt           # Python dependencies
├── .env                       # Environment variables
└── README.md                  # This file
```

## 🔑 Key Design Decisions

### Why These Technologies?

1. **FastAPI**: Chosen for its high performance, automatic API documentation, and native async support
2. **ChromaDB**: Lightweight, easy-to-use vector database perfect for semantic search applications
3. **LangChain**: Simplifies RAG implementation with pre-built components and abstractions
4. **Groq**: Provides fast, cost-effective LLM inference with excellent performance
5. **PostgreSQL**: Robust, scalable relational database for user management
6. **Argon2**: Industry-standard password hashing algorithm, more secure than bcrypt
7. **JWT**: Stateless authentication ideal for API services

### Architecture Highlights

- **Async/Await**: Full async support for better concurrency and performance
- **Dependency Injection**: FastAPI's dependency system for clean, testable code
- **Repository Pattern**: Separation of data access logic from business logic
- **Streaming Responses**: Real-time LLM output for better user experience
- **Role-Based Access Control**: Admin and user roles for secure document management

## 📝 Environment Variables Reference

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `SECRET_KEY` | JWT signing key | - | ✅ |
| `ALGORITHM` | JWT algorithm | HS256 | ✅ |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiration | 790 | ✅ |
| `DATABASE_HOST` | PostgreSQL host | 127.0.0.1 | ✅ |
| `DATABASE_PORT` | PostgreSQL port | 5432 | ✅ |
| `DATABASE_USER` | Database user | - | ✅ |
| `DATABASE_PASSWORD` | Database password | - | ✅ |
| `DATABASE_NAME` | Database name | - | ✅ |
| `GROQ_API_KEY` | Groq API key | - | ✅ |
| `GROQ_MODEL` | LLM model name | llama-3.3-70b-versatile | ❌ |
| `CHROMADB_PATH` | Vector DB path | ./App/chromadb/... | ❌ |
| `COLLECTION_NAME` | ChromaDB collection | all_datasheets | ❌ |
| `HUGGINGFACE_MODEL` | Embedding model | BAAI/bge-base-en-v1.5 | ❌ |
| `MAX_TOKENS` | Max LLM tokens | 5000 | ❌ |

## 🚀 Deployment

### Docker Deployment (Recommended)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Environment Setup for Production

1. Use a production-grade PostgreSQL instance
2. Set `DATABASE_ECHO=false` to reduce logging
3. Use a reverse proxy (Nginx/Caddy) for HTTPS
4. Set appropriate CORS origins in `main.py`
5. Use environment-specific `.env` files

## 🤝 Contributing

This is a private project for evaluation purposes.

## 📄 License

Private project - All rights reserved.

## 👤 Author

**Talha**
- Project: SemanticSearchAPI
- Version: 0.0.1

## 🆘 Troubleshooting

### Common Issues

**Issue**: Database connection fails
- **Solution**: Verify PostgreSQL is running and credentials in `.env` are correct

**Issue**: ChromaDB initialization error
- **Solution**: Ensure `CHROMADB_PATH` directory exists and has write permissions

**Issue**: Groq API errors
- **Solution**: Verify your `GROQ_API_KEY` is valid and has sufficient credits

**Issue**: PDF upload fails
- **Solution**: Check file size limits and ensure only PDF files are uploaded

## 📞 Support

For questions or issues, please contact the development team or talhakhalid2018@gmail.com. 

---

**Built with ❤️ using FastAPI, LangChain, and ChromaDB**