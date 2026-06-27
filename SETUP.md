# Setup and Installation

Follow these steps to configure, install, and run the Engineering Intelligence Platform locally.

## 1. Prerequisites
*   Python 3.10+
*   pip / virtualenv

---

## 2. Environment Configuration

Create a `.env` file in the project root:
```env
# NVIDIA NIM API Configuration
NVIDIA_API_KEY="nvapi-your-key-here"

# Model Routing Overrides (Optional)
MODEL_PLANNING="z-ai/glm-5.1"
MODEL_REASONING="z-ai/glm-5.1"
MODEL_EXTRACTION="z-ai/glm-5.1"
MODEL_CODING="deepseek-ai/deepseek-v4-pro"
EMBEDDING_MODEL="baai/bge-m3"

# System Settings
DATABASE_URL="sqlite:///engineering_platform.db"
PLATFORM_WORKSPACE_ROOT="/path/to/target/repository"
```

---

## 3. Install Dependencies
```bash
python -m venv venv
source venv/bin/activate  # On Windows: .\venv\Scripts\activate
pip install -r requirements.txt
```

---

## 4. Ingest a Repository
Before querying, scan a workspace to populate the graph:
```bash
# Start the FastAPI server
uvicorn backend.main:app --reload

# Ingest workspace repository
curl -X POST http://localhost:8000/api/ingest \
  -H "Content-Type: application/json" \
  -d '{"repo_path": "/path/to/my/workspace"}'
```

---

## 5. Query the Platform
```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Why was the caching system changed?"}'
```
