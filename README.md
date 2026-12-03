# DevAssist Chatbot V2

A programming-focused AI assistant that uses **Retrieval-Augmented Generation (RAG)** to answer questions using uploaded documents. It supports real-time responses through WebSockets, conversation persistence, and an Nginx reverse proxy.

## Tech Stack

- **Frontend:** Vue 3, Vite, Tailwind CSS
- **Backend:** Python 3.11, FastAPI, Uvicorn
- **AI:** Groq Cloud API (`openai/gpt-oss-120b`)
- **Embeddings:** Sentence Transformers (`all-MiniLM-L6-v2`)
- **Vector Search:** TurboVec (in-memory)
- **Database:** SQLite
- **Proxy:** Nginx

## Getting Started

### 1. Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy ..\.env.example .env
```

Add your `GROQ_API_KEY` to the `.env` file, then run:

```powershell
venv\Scripts\uvicorn main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**

## Features

- AI-powered programming assistance
- RAG-based answers from uploaded PDF, TXT and Markdown files
- Real-time WebSocket response streaming
- Multi-document retrieval
- Persistent conversations and uploaded-document metadata
- Document upload and management
- Nginx reverse proxy support

## Run Tests

Backend:

```powershell
cd backend
venv\Scripts\pytest -q
```

Frontend production build:

```powershell
cd frontend
npm run build
```

## Notes

- Python 3.11+ and Node.js 20.19+ or 22.12+ are required.
- A valid Groq API key is required.
- Uploaded files and conversation data are stored locally.
- The TurboVec index is in-memory and is rebuilt when the backend restarts.
- Nginx must be installed separately.
