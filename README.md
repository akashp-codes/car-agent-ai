# Car Agent AI

An AI-powered customer assistance platform for **Tata Motors passenger vehicles**. Car Agent AI combines multi-agent AI, Retrieval-Augmented Generation (RAG), customer authentication, and a support dashboard to assist customers with vehicle enquiries, sales, service requests, test drives, and complaints.

**GitHub Repository:** https://github.com/akashp-codes/car-agent-ai

---

## Features

### 1. AI Assistant
- Supervisor agent routes customer questions to the appropriate specialist.
- Sales agent handles vehicle and product enquiries.
- Service agent assists with service-related questions.
- RAG retrieves relevant information from vehicle documents.
- Local LLM integration using Ollama.

### 2. Customer Support
- Customer OTP authentication.
- Conversation and message management.
- Service request registration and tracking.
- Test-drive request registration.
- Complaint registration and management.

### 3. Admin Dashboard
- Secure admin authentication.
- Overview of customer support activities.
- View and search complaints, service requests, and test-drive requests.
- Filter records by status.
- Update supported request statuses.

### 4. Security
- Environment-based configuration.
- Password hashing and authentication.
- OTP expiry, resend cooldown, and attempt limits.
- API rate limiting.
- Request payload validation.
- Protected administrative endpoints.

---

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| AI Orchestration | LangGraph |
| Language Model | Ollama |
| RAG | ChromaDB, LangChain |
| Embeddings | Sentence Transformers |
| Testing | Pytest |

---

## Project Structure

```text
car-agent-ai/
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
│   │   ├── App.jsx
│   │   ├── SupportDashboard.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── package.json
│   └── vite.config.js
├── tests/
├── documents/
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

Install the following:

- Python 3.10 or newer.
- Node.js 18 or newer.
- PostgreSQL.
- Ollama.
- Git.

---

## Installation and Setup

### 1. Clone the Repository

```powershell
git clone https://github.com/akashp-codes/car-agent-ai.git

cd car-agent-ai
```

### 2. Configure Environment Variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Configure your local database credentials and other required settings in `.env`.

**Important:** Never commit `.env` or expose passwords, API keys, or authentication secrets.

### 3. Set Up the PostgreSQL Database

Create a PostgreSQL database named:

```text
car_agent_ai
```

Configure the database connection using the variables in your `.env` file.

### 4. Set Up the Backend

From the project root:

```powershell
cd backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Apply database migrations:

```powershell
alembic upgrade head
```

### 5. Start the Backend

From the `backend` directory:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend health check:

http://127.0.0.1:8000/health

Swagger API documentation:

http://127.0.0.1:8000/docs

### 6. Set Up the Frontend

Open a second terminal:

```powershell
cd frontend

npm install

npm run dev
```

Open the application:

http://localhost:5173

---

## AI Knowledge Base Setup

The RAG system reads vehicle PDF documents from:

```text
backend/app/knowledge/documents/
```

Add vehicle brochures, manuals, and other documents that you have permission to use.

The knowledge-base implementation uses:

- PyMuPDF for PDF extraction.
- LangChain for document splitting.
- Sentence Transformers for embeddings.
- ChromaDB for vector storage.

Generated vector data is stored locally in:

```text
backend/app/knowledge/vector_store/
```

The vector database is excluded from Git because it can be regenerated from the source documents.

Use the project's existing knowledge-base creation workflow to generate embeddings after adding documents.

---

## Running Automated Tests

From the project root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest tests -v
```

**Current test status:** 59 tests passed in the previously verified backend test run.

---

## Security Notes

- Keep `.env` private.
- Use strong passwords for administrative accounts.
- Do not enable mock OTP delivery in production.
- Configure a real SMS provider before production deployment.
- Use HTTPS and production-grade database credentials.
- Review CORS origins and security settings before deployment.
- Never commit customer data, credentials, or private documents.

---

## Current Project Status

Car Agent AI currently includes:

- Multi-agent AI architecture.
- Vehicle knowledge retrieval using RAG.
- FastAPI backend and PostgreSQL integration.
- Customer OTP authentication.
- Admin authentication.
- Service request management.
- Test-drive request management.
- Complaint management.
- React-based customer interface.
- Administrative support dashboard.
- Automated backend tests.

---

## Future Enhancements

Potential improvements include:

- Real SMS OTP integration.
- Voice-based customer assistance.
- Multilingual conversations.
- Vehicle image recognition.
- Advanced analytics and reporting.
- Production deployment and monitoring.

---

**Project:** Car Agent AI  
**Domain:** Automotive Customer Assistance  
**Focus:** Multi-Agent AI, RAG, Full-Stack Development, and Customer Support Automation

**Repository:** https://github.com/akashp-codes/car-agent-ai