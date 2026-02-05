# API Testing Guide

This guide provides comprehensive instructions for testing all endpoints of the Semantic Search API.

## Prerequisites

1. Ensure the API is running: `uvicorn main:app --reload`
2. API should be accessible at `http://localhost:8000`
3. Have a REST client ready (cURL, Postman, or Python requests)

## Test Data

### Test User Credentials
```json
{
  "email": "test@example.com",
  "password": "TestPass123!"
}
```

### Sample Questions for RAG Testing
- "What is the maximum operating voltage?"
- "What are the pin configurations?"
- "What is the typical application circuit?"
- "What are the electrical characteristics?"

## Testing Workflow

### Step 1: User Registration

**Endpoint:** `POST /app/v1/auth/basic_auth/signup`

**cURL:**
```bash
curl -X POST "http://localhost:8000/app/v1/auth/basic_auth/signup" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Test User",
    "email": "test@example.com",
    "password": "TestPass123!",
    "profile_pic": "https://example.com/avatar.jpg"
  }'
```

**Python:**
```python
import requests

response = requests.post(
    "http://localhost:8000/app/v1/auth/basic_auth/signup",
    json={
        "name": "Test User",
        "email": "test@example.com",
        "password": "TestPass123!",
        "profile_pic": "https://example.com/avatar.jpg"
    }
)
print(response.json())
```

**Expected Response:**
```json
{
  "id": 1,
  "name": "Test User",
  "email": "test@example.com",
  "profile_pic": "https://example.com/avatar.jpg"
}
```

### Step 2: User Login

**Endpoint:** `POST /app/v1/auth/basic_auth/login`

**cURL:**
```bash
curl -X POST "http://localhost:8000/app/v1/auth/basic_auth/login" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "test@example.com",
    "password": "TestPass123!"
  }'
```

**Python:**
```python
response = requests.post(
    "http://localhost:8000/app/v1/auth/basic_auth/login",
    json={
        "username": "test@example.com",
        "password": "TestPass123!"
    }
)
token_data = response.json()
access_token = token_data["access_token"]
print(f"Access Token: {access_token}")
```

**Expected Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

**Save the access_token for subsequent requests!**

### Step 3: Upload a Datasheet (PDF)

**Endpoint:** `POST /app/v1/add_datasheet/add_datasheets/upload_pdf`

**cURL:**
```bash
curl -X POST "http://localhost:8000/app/v1/add_datasheet/add_datasheets/upload_pdf" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -F "file=@/path/to/your/datasheet.pdf"
```

**Python:**
```python
with open("datasheet.pdf", "rb") as f:
    response = requests.post(
        "http://localhost:8000/app/v1/add_datasheet/add_datasheets/upload_pdf",
        headers={"Authorization": f"Bearer {access_token}"},
        files={"file": f}
    )
print(response.json())
```

**Expected Response:**
```json
{
  "status": "success",
  "message": "PDF processed successfully",
  "datasheet_name": "datasheet.pdf",
  "chunks_created": 45
}
```

### Step 4: Check RAG System Health

**Endpoint:** `GET /app/v1/rag_system/rag/health`

**cURL:**
```bash
curl -X GET "http://localhost:8000/app/v1/rag_system/rag/health"
```

**Python:**
```python
response = requests.get("http://localhost:8000/app/v1/rag_system/rag/health")
print(response.json())
```

**Expected Response:**
```json
{
  "status": "healthy",
  "chroma_connected": true,
  "collection_exists": true,
  "document_count": 45
}
```

### Step 5: List Available Datasheets

**Endpoint:** `GET /app/v1/rag_system/rag/datasheets`

**cURL:**
```bash
curl -X GET "http://localhost:8000/app/v1/rag_system/rag/datasheets" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Python:**
```python
response = requests.get(
    "http://localhost:8000/app/v1/rag_system/rag/datasheets",
    headers={"Authorization": f"Bearer {access_token}"}
)
print(response.json())
```

**Expected Response:**
```json
{
  "datasheets": [
    {
      "name": "datasheet.pdf",
      "document_count": 45,
      "uploaded_at": "2024-01-15T10:30:00Z"
    }
  ],
  "total": 1
}
```

### Step 6: Query RAG System

**Endpoint:** `POST /app/v1/rag_system/rag/query`

**cURL:**
```bash
curl -X POST "http://localhost:8000/app/v1/rag_system/rag/query" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is the maximum operating voltage?",
    "n_results": 5,
    "max_context_docs": 3
  }'
```

**Python:**
```python
response = requests.post(
    "http://localhost:8000/app/v1/rag_system/rag/query",
    headers={"Authorization": f"Bearer {access_token}"},
    json={
        "question": "What is the maximum operating voltage?",
        "n_results": 5,
        "max_context_docs": 3
    }
)
print(response.json())
```

**Expected Response:**
```json
{
  "answer": "Based on the datasheet, the maximum operating voltage is 35V...",
  "sources": [
    {
      "datasheet_name": "datasheet.pdf",
      "page": 3,
      "content": "Maximum input voltage: 35V",
      "similarity_score": 0.92
    }
  ],
  "metadata": {
    "query_time": 1.23,
    "model": "llama-3.3-70b-versatile",
    "documents_retrieved": 3
  }
}
```

### Step 7: Stream RAG Response

**Endpoint:** `POST /app/v1/rag_system/rag/query/stream`

**Python (with SSE):**
```python
import requests

response = requests.post(
    "http://localhost:8000/app/v1/rag_system/rag/query/stream",
    headers={"Authorization": f"Bearer {access_token}"},
    json={
        "question": "Explain the pin configuration",
        "n_results": 5
    },
    stream=True
)

for line in response.iter_lines():
    if line:
        print(line.decode('utf-8'))
```

### Step 8: Get System Statistics (Admin Only)

**Endpoint:** `GET /app/v1/rag_system/rag/stats`

**cURL:**
```bash
curl -X GET "http://localhost:8000/app/v1/rag_system/rag/stats" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Python:**
```python
response = requests.get(
    "http://localhost:8000/app/v1/rag_system/rag/stats",
    headers={"Authorization": f"Bearer {access_token}"}
)
print(response.json())
```

### Step 9: Get Documents (Admin Only)

**Endpoint:** `GET /app/v1/rag_system/rag/documents`

**cURL:**
```bash
curl -X GET "http://localhost:8000/app/v1/rag_system/rag/documents?limit=10" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Python:**
```python
response = requests.get(
    "http://localhost:8000/app/v1/rag_system/rag/documents",
    headers={"Authorization": f"Bearer {access_token}"},
    params={"limit": 10}
)
print(response.json())
```

### Step 10: Delete Datasheet (Admin Only)

**Endpoint:** `DELETE /app/v1/rag_system/rag/datasheet/{datasheet_name}`

**cURL:**
```bash
curl -X DELETE "http://localhost:8000/app/v1/rag_system/rag/datasheet/datasheet.pdf?confirm=true" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Python:**
```python
response = requests.delete(
    "http://localhost:8000/app/v1/rag_system/rag/datasheet/datasheet.pdf",
    headers={"Authorization": f"Bearer {access_token}"},
    params={"confirm": True}
)
print(response.json())
```

## Complete Python Test Script

```python
import requests
import time

BASE_URL = "http://localhost:8000"

def test_complete_workflow():
    """Complete API testing workflow"""
    
    # 1. Signup
    print("1. Testing Signup...")
    signup_response = requests.post(
        f"{BASE_URL}/app/v1/auth/basic_auth/signup",
        json={
            "name": "Test User",
            "email": f"test_{int(time.time())}@example.com",
            "password": "TestPass123!",
            "profile_pic": "https://example.com/avatar.jpg"
        }
    )
    print(f"Signup: {signup_response.status_code}")
    print(signup_response.json())
    
    # 2. Login
    print("\n2. Testing Login...")
    login_response = requests.post(
        f"{BASE_URL}/app/v1/auth/basic_auth/login",
        json={
            "username": signup_response.json()["email"],
            "password": "TestPass123!"
        }
    )
    print(f"Login: {login_response.status_code}")
    token = login_response.json()["access_token"]
    print(f"Token received: {token[:50]}...")
    
    headers = {"Authorization": f"Bearer {token}"}
    
    # 3. Health Check
    print("\n3. Testing Health Check...")
    health_response = requests.get(f"{BASE_URL}/app/v1/rag_system/rag/health")
    print(f"Health: {health_response.status_code}")
    print(health_response.json())
    
    # 4. List Datasheets
    print("\n4. Testing List Datasheets...")
    datasheets_response = requests.get(
        f"{BASE_URL}/app/v1/rag_system/rag/datasheets",
        headers=headers
    )
    print(f"Datasheets: {datasheets_response.status_code}")
    print(datasheets_response.json())
    
    # 5. Query RAG
    print("\n5. Testing RAG Query...")
    query_response = requests.post(
        f"{BASE_URL}/app/v1/rag_system/rag/query",
        headers=headers,
        json={
            "question": "What is the maximum operating voltage?",
            "n_results": 5
        }
    )
    print(f"Query: {query_response.status_code}")
    print(query_response.json())
    
    print("\n✅ All tests completed!")

if __name__ == "__main__":
    test_complete_workflow()
```

## Interactive Testing with Swagger UI

The easiest way to test the API is using the built-in Swagger UI:

1. Navigate to `http://localhost:8000/docs`
2. Click on any endpoint to expand it
3. Click "Try it out"
4. Fill in the required parameters
5. Click "Execute"

### Authenticating in Swagger UI

1. First, use the `/signup` endpoint to create a user
2. Then use the `/login` endpoint to get a token
3. Click the "Authorize" button at the top right
4. Enter: `Bearer YOUR_ACCESS_TOKEN`
5. Click "Authorize"
6. Now all protected endpoints will include your token

## Common Test Scenarios

### Scenario 1: First-Time User Journey
1. Signup → Login → Upload PDF → Query RAG

### Scenario 2: Returning User
1. Login → List Datasheets → Query RAG

### Scenario 3: Admin Operations
1. Login (as admin) → Get Stats → Get Documents → Delete Datasheet

## Error Testing

### Test Invalid Credentials
```bash
curl -X POST "http://localhost:8000/app/v1/auth/basic_auth/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"wrong@email.com","password":"WrongPass123!"}'
```

**Expected:** 401 Unauthorized

### Test Weak Password
```bash
curl -X POST "http://localhost:8000/app/v1/auth/basic_auth/signup" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test","email":"test@test.com","password":"weak"}'
```

**Expected:** 400 Bad Request

### Test Unauthorized Access
```bash
curl -X GET "http://localhost:8000/app/v1/rag_system/rag/datasheets"
```

**Expected:** 401 Unauthorized

### Test Invalid File Upload
```bash
curl -X POST "http://localhost:8000/app/v1/add_datasheet/add_datasheets/upload_pdf" \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@document.txt"
```

**Expected:** 400 Bad Request (Only PDF files allowed)

## Performance Testing

### Test Response Time
```python
import time
import requests

start = time.time()
response = requests.post(
    "http://localhost:8000/app/v1/rag_system/rag/query",
    headers={"Authorization": f"Bearer {token}"},
    json={"question": "What is the operating voltage?", "n_results": 5}
)
end = time.time()

print(f"Response time: {end - start:.2f} seconds")
```

### Test Concurrent Requests
```python
import concurrent.futures
import requests

def make_request(question):
    return requests.post(
        "http://localhost:8000/app/v1/rag_system/rag/query",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": question, "n_results": 5}
    )

questions = [
    "What is the operating voltage?",
    "What are the pin configurations?",
    "What is the typical application?",
    "What are the electrical characteristics?",
    "What is the package type?"
]

with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
    futures = [executor.submit(make_request, q) for q in questions]
    results = [f.result() for f in concurrent.futures.as_completed(futures)]

print(f"Completed {len(results)} concurrent requests")
```

## Troubleshooting

### Issue: "401 Unauthorized"
- **Cause:** Missing or invalid token
- **Solution:** Ensure you're including the Authorization header with a valid token

### Issue: "422 Unprocessable Entity"
- **Cause:** Invalid request body
- **Solution:** Check the request body matches the expected schema

### Issue: "500 Internal Server Error"
- **Cause:** Server-side error
- **Solution:** Check server logs in `./logs/` directory

### Issue: No documents returned
- **Cause:** No datasheets uploaded
- **Solution:** Upload a PDF first using the upload endpoint

## Best Practices

1. **Always test signup/login first** to get a valid token
2. **Save your token** for subsequent requests
3. **Upload test data** before testing RAG queries
4. **Check health endpoint** before running tests
5. **Use meaningful test data** for better results
6. **Test error cases** to ensure proper error handling
7. **Monitor logs** for debugging information

---

**Happy Testing! 🚀**
