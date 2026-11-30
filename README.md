# AgentFlow

A dynamic orchestration layer for Agentic AI. AgentFlow coordinates LLMs, agents, tools, MCP servers and external services at runtime.

**Team:** Javeria Nawal and Ghazia Arshad (BSCS 2023, Namal University Mianwali)
**Supervisor:** Dr. Muzammil Ahmed · **Co Supervisor:** Shah Haseeb Ahmad Khan
**Project ID:** FYP-CS-02

## Folder layout

```
agentflow/
├── backend/            FastAPI app (Python 3.12)
│   ├── app/
│   │   ├── api/        HTTP routes (health, models)
│   │   ├── core/       settings
│   │   ├── db/         database engine and Base class
│   │   └── llm/        one adapter for OpenAI, Gemini, Ollama and vLLM
│   ├── scripts/        command line checks
│   └── tests/          pytest tests
├── frontend/           React + TypeScript + Vite + Tailwind CSS
│   └── src/
│       ├── components/ layout (sidebar, top bar, app shell)
│       ├── lib/        API client and navigation list
│       └── pages/      one file per screen
├── docker/             database init script
├── docs/               architecture note and daily notes (used for the report)
└── docker-compose.yml  PostgreSQL with pgvector, and Redis
```

## What you need installed

| Tool | Why |
| --- | --- |
| Git and a GitHub account | Version control |
| Docker Desktop | Runs PostgreSQL and Redis |
| Python 3.12 | Backend |
| Node.js 20 or newer | Frontend |
| Ollama for Windows | Local model for quick tests |
| WSL2 with Ubuntu | Needed for vLLM later in Stage 1 |

## First run (Windows PowerShell)

### 1. Start the database and Redis

```powershell
docker compose up -d
docker compose ps        # both should say "healthy"
```

### 2. Run the backend

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env      # then open .env and fill in your keys
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs to see the API. Open http://localhost:8000/health and check that database and redis both say `ok`.

If PowerShell blocks the activate script, run this once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 3. Run the frontend (new terminal)

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

Open http://localhost:5173. The Dashboard shows the system status and a model test box.

### 4. Test the models

Ollama (Windows):

```powershell
ollama pull llama3.1:8b
```

vLLM (inside WSL2 Ubuntu). We use port 8001 because the backend uses 8000:

```bash
python3 -m venv ~/vllm-env && source ~/vllm-env/bin/activate
pip install -U vllm
vllm serve Qwen/Qwen2.5-3B-Instruct --port 8001 --max-model-len 8192
```

Then, from the backend folder with the virtual environment active:

```powershell
python -m scripts.test_models
```

**Stage 1 is done** when one local model and one cloud model answer.

### 5. Run the tests

```powershell
cd backend
pytest
```

## Daily Git routine

```powershell
git pull                        # start of day
git add .
git commit -m "short message about what you did"
git push                        # end of day
```

Work on a branch for each task (for example `git checkout -b feature/mcp-client`) and open a pull request so your partner can review.

## Ports used

| Service | Port |
| --- | --- |
| Backend API | 8000 |
| vLLM | 8001 |
| Frontend | 5173 |
| PostgreSQL | 5432 |
| Redis | 6379 |
| Ollama | 11434 |
