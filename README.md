# DevAssist Chatbot V2

Programming-only AI assistant with RAG, WebSocket streaming, and Nginx reverse proxy.

## Stack
- Frontend: Vue 3 + Vite + TailwindCSS
- Backend: FastAPI + Uvicorn (Python 3.11)
- AI: Groq Cloud API (default model `openai/gpt-oss-120b`)
- RAG: sentence-transformers/all-MiniLM-L6-v2 + TurboVec IdMapIndex (in-memory, 4-bit quantized)
- Proxy: Nginx

## SRS model note
The SRS references Llama 3 70B / Mixtral 8x7B. Those identifiers are deprecated/enterprise-only on Groq's current tiers, so the default is `openai/gpt-oss-120b`. Override via `GROQ_MODEL` in `.env`.

## Prerequisites
- Python 3.11+
- Node.js 20.19+ or 22.12+
- Nginx (Windows binary) for reverse-proxy testing

## Backend setup
```bash
cd backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy ..\.env.example .env
# edit .env and set GROQ_API_KEY
venv\Scripts\uvicorn main:app --host 127.0.0.1 --port 8000
```

## Frontend dev
```bash
cd frontend
npm install
npm run dev
```
Dev server: http://localhost:5173 (API and WebSocket requests are proxied to the backend at :8000 by `vite.config.js`).

## Production build
```bash
cd frontend
npm run build
```
Output: `frontend/dist`.

## Nginx (Windows)
1. Download nginx for Windows and extract (e.g. `C:\nginx`).
2. Ensure `frontend/dist` is built.
3. Replace `<project-root>` below with this checkout's absolute path, using forward slashes.
4. Test the project config: `C:\nginx\nginx.exe -p "<project-root>/" -c "<project-root>/nginx.conf" -t`
5. Start: `C:\nginx\nginx.exe -p "<project-root>/" -c "<project-root>/nginx.conf"`
6. Open http://localhost:8080
7. Reload: run the start command with `-s reload`.
8. Stop: run the start command with `-s quit`.

Notes:
- `client_max_body_size 6m` allows 5 MB uploads.
- Backend HTTP endpoints and `/ws/chat` are proxied to FastAPI.
- Frontend SPA fallback enabled.

## Testing
Backend:
```bash
cd backend
venv\Scripts\pytest -q
```
Tests cover startup, uploads (pdf/txt/md), validation, size limit, chunking, embeddings, TurboVec retrieval, WebSocket streaming/disconnect, rate-limit handling.
SQLite conversation/document metadata is stored in `backend/devassist.sqlite3`; uploaded files are stored in `backend/uploads/`. The TurboVec vector index is in-memory and transient (no index files). Existing `conversations.json` and `documents.json` files are imported without being deleted.

Frontend:
```bash
cd frontend
npm run build
```
Manual UI checks: chat, streaming, markdown, highlighting, copy, upload, errors, responsive.

## API
- `GET /health`
- `POST /upload` (multipart/form-data, field `file`)
- `GET /documents`
- `WS /ws/chat` (send `{"message": "..."}`, receive `{"token":..., "status":"streaming"}` then `{"status":"done"}`)

## Persistence
- Conversations, ordered messages, titles, pin state, and uploaded-document metadata are stored in SQLite.
- Uploaded files are kept under `backend/`; the TurboVec index is in-memory and transient and cleared at backend startup.
- The frontend reloads conversation history and the uploaded-document list from the backend when opened.

## Limitations
- Groq requires a valid API key; tests that need it are skipped/not run without credentials.
- Nginx must be installed separately (not bundled).
