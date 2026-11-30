"""Model test endpoint. Stage 2 replaces this with the full model registry."""

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.llm.adapter import PROVIDERS, ProviderNotConfigured, chat

router = APIRouter(prefix="/models", tags=["models"])


class TestRequest(BaseModel):
    provider: str = Field(examples=["ollama"])
    prompt: str = "Reply with one short sentence: who are you?"


@router.get("/providers")
async def list_providers() -> dict:
    return {"providers": list(PROVIDERS)}


@router.post("/test")
async def test_model(body: TestRequest) -> dict:
    try:
        result = await chat(body.provider, [{"role": "user", "content": body.prompt}])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Provider error: {exc.response.text[:300]}") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"Cannot reach provider: {exc.__class__.__name__}") from exc
    return result.to_dict()
