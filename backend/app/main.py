"""AgentFlow API entry point.

Run from the backend folder:
    uvicorn app.main:app --reload --port 8000
Then open http://localhost:8000/docs
"""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, auth, groups, health, mcp, models, orchestrate, registry, runs, tools, workflows
from app.api.deps import auth_guard
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=f"{settings.app_name} API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Open routes: health check and login.
app.include_router(health.router)
app.include_router(auth.router)

# Protected routes: they need a login token once AUTH_REQUIRED=true in backend/.env.
protected = [Depends(auth_guard)]
app.include_router(models.router, dependencies=protected)
app.include_router(registry.router, dependencies=protected)
app.include_router(agents.router, dependencies=protected)
app.include_router(tools.router, dependencies=protected)
app.include_router(runs.router, dependencies=protected)
app.include_router(mcp.router, dependencies=protected)
app.include_router(orchestrate.router, dependencies=protected)
app.include_router(workflows.router, dependencies=protected)
app.include_router(groups.router, dependencies=protected)


@app.get("/")
async def root() -> dict:
    return {"name": settings.app_name, "version": "0.1.0", "docs": "/docs"}
