# AgentFlow Architecture Note (Stage 1)

## Summary

AgentFlow has three layers. The React frontend talks to a FastAPI backend over HTTP. The backend keeps data in PostgreSQL and live state in Redis. It calls models through one adapter and calls tools through MCP.

## Layers

| Layer | Technology | Job |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS | All screens from the Figma design |
| API | FastAPI | Routes for agents, models, tools, MCP, runs |
| Orchestration | LangGraph (Stage 5) | Planner, assigner, executor, aggregator |
| Model adapter | httpx with the OpenAI chat format | One way to call OpenAI, Gemini, Ollama and vLLM |
| Tools | MCP Python SDK (Stage 4) | Connect, discover and create MCP servers |
| Storage | PostgreSQL with pgvector | Agents, tools, runs, memory |
| Live state | Redis | Task status and shared context during a run |
| Tracing | OpenTelemetry (Stage 8) | One span per model and tool call |

## Request flow

1. The user sends a request from the Playground.
2. The API stores a new run in PostgreSQL.
3. The orchestrator plans tasks and picks an agent for each task.
4. Each agent calls its model through the adapter and its tools through MCP.
5. Live progress goes to Redis and streams back to the screen.
6. The final answer, tokens and latency are saved with the run.

## Frozen decisions

- Python 3.12, FastAPI and LangGraph for the backend.
- React with TypeScript, Vite and Tailwind CSS for the frontend.
- PostgreSQL with pgvector instead of a separate vector database.
- Our own Monitoring screen instead of Prometheus and Grafana.
- Ollama on Windows and vLLM inside WSL2 on the RTX 5070 Ti.
