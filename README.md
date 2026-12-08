# Car Agent AI

An AI-powered customer assistance platform for Tata Motors passenger vehicles. This project combines multi-agent AI, Retrieval-Augmented Generation (RAG), customer authentication, and a support dashboard.

## Features

### AI Assistant
- Supervisor agent routes customer questions.
- Sales agent handles vehicle and product enquiries.
- Service agent handles service-related questions.
- RAG retrieves relevant information from vehicle documents.
- Local language model integration using Ollama.

### Customer Support
- Customer OTP authentication.
- Conversation and message management.
- Service request registration.
- Test-drive request registration.
- Complaint registration and management.

### Admin Dashboard
- Admin authentication.
- Support activity overview.
- View, search, and filter complaints.
- View and manage service requests.
- View and manage test-drive requests.
- Update supported request statuses.

### Security
- Environment-based configuration.
- Password hashing and authentication.
- OTP expiry, resend cooldown, and attempt limits.
- API rate limiting and payload validation.
- Protected administrative endpoints.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| AI orchestration | LangGraph |
| Language model | Ollama |
| RAG | ChromaDB, LangChain |
| Embeddings | Sentence Transformers |
| Testing | Pytest |

## Project Structure

```text
Car Agent AI/
├── backend/
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── sales/
│   │   │   ├── service/
│   │   │   └── supervisor/
│   │   ├── api/
│   │   ├── core/
│   │   ├── database/
│   │   ├── knowledge/
│   │   │   ├── documents/
│   │   │   ├── vector_store/
│   │   │   ├── document_loader.py
│   │   │   └── vector_store_manager.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   ├── requirements.txt
│   └── alembic.ini
├── frontend/
│   ├── src/
│   ├── package.json
│   └── vite.config.js
├── tests/
├── documents/
├── .env.example
├── .gitignore
└── README.md
```

## Prerequisites

Install:

- Python 3.10 or newer.
- Node.js 18 or newer.
- PostgreSQL.
- Ollama and the required local language model.

## Installation and Setup

### 1. Clone the repository

```powershell
git clone YOUR_GITHUB_REPOSITORY_URL
cd "Car Agent AI"
```

### 2. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Configure database credentials and other required settings in `.env`.

Never commit `.env` or expose real credentials.

### 3. Set up the backend

```powershell
cd backend

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 4. Configure PostgreSQL

Create a database named:

```text
car_agent_ai
```

Configure your database connection in `.env`.

Apply database migrations:

```powershell
alembic upgrade head
```

### 5. Start the backend

From the `backend` directory:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend health check:

http://127.0.0.1:8000/health

Swagger API documentation:

http://127.0.0.1:8000/docs

### 6. Set up the frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open:

http://localhost:5173

## AI Knowledge Base Setup

The RAG system reads PDF documents from:

```text
backend/app/knowledge/documents/
```

Add vehicle documents that you have permission to use.

The knowledge system uses:

- PyMuPDF for PDF extraction.
- LangChain for text splitting.
- Sentence Transformers for embeddings.
- ChromaDB for vector storage.

Generated vector data is stored locally in:

```text
backend/app/knowledge/vector_store/
```

The vector database is excluded from Git because it can be regenerated from source documents.

Use the project's existing knowledge-base creation workflow to generate embeddings after adding documents.

## Running Automated Tests

From the project root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest tests -v
```

The current development test suite has successfully completed with 59 passing tests.

## Security Notes

- Keep `.env` private.
- Use strong administrator passwords.
- Do not enable mock OTP delivery in production.
- Configure a real SMS provider before production deployment.
- Use HTTPS and production-grade database credentials.
- Review CORS origins and security settings before deployment.

## Project Status

The project includes:

- FastAPI backend and PostgreSQL integration.
- Multi-agent AI architecture.
- RAG-based vehicle knowledge retrieval.
- Customer and administrator authentication.
- Service, test-drive, and complaint workflows.
- React customer interface and administrative dashboard.
- Automated backend tests.

**Project:** Car Agent AI  
**Domain:** Automotive Customer Assistance  
**Focus:** Multi-Agent AI, RAG, Full-Stack Development, and Customer Support Automation
