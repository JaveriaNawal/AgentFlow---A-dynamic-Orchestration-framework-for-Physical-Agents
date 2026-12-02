"""Model registry API: save providers and models, and test any saved model.

Routes (all under /registry):
    GET    /providers                 list providers (API keys masked)
    POST   /providers                 add a provider
    PATCH  /providers/{id}            change a provider or its API key
    GET    /models                    list models (optional ?provider_id=)
    POST   /models                    add a model
    PATCH  /models/{id}               change a model or disable it
    POST   /models/{id}/test          send a test prompt to a saved model
"""

import uuid
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.security import EncryptionNotConfigured, decrypt, encrypt, mask
from app.db.models import LLMModel, Provider
from app.db.session import get_session
from app.llm.adapter import ProviderConfig, chat_with
from app.schemas.registry import (
    ModelCreate,
    ModelOut,
    ModelTestRequest,
    ModelUpdate,
    ProviderCreate,
    ProviderOut,
    ProviderUpdate,
)

router = APIRouter(prefix="/registry", tags=["model registry"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------- Helpers ----------

def _encrypt_or_400(api_key: str) -> str:
    try:
        return encrypt(api_key)
    except EncryptionNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _provider_out(p: Provider) -> ProviderOut:
    masked = None
    if p.api_key_encrypted:
        try:
            masked = mask(decrypt(p.api_key_encrypted))
        except Exception:  # wrong or missing ENCRYPTION_KEY
            masked = "****"
    return ProviderOut(
        id=p.id,
        name=p.name,
        kind=p.kind,
        base_url=p.base_url,
        is_enabled=p.is_enabled,
        has_api_key=bool(p.api_key_encrypted),
        api_key_masked=masked,
        created_at=p.created_at,
    )


def _model_out(m: LLMModel) -> ModelOut:
    return ModelOut(
        id=m.id,
        provider_id=m.provider_id,
        provider_name=m.provider.name,
        display_name=m.display_name,
        model_name=m.model_name,
        context_window=m.context_window,
        default_temperature=m.default_temperature,
        default_max_tokens=m.default_max_tokens,
        cost_input_per_1m=m.cost_input_per_1m,
        cost_output_per_1m=m.cost_output_per_1m,
        is_enabled=m.is_enabled,
        created_at=m.created_at,
    )


async def _get_provider(session: AsyncSession, provider_id: uuid.UUID) -> Provider:
    provider = await session.get(Provider, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    return provider


async def _get_model(session: AsyncSession, model_id: uuid.UUID) -> LLMModel:
    stmt = (
        select(LLMModel)
        .options(selectinload(LLMModel.provider))
        .where(LLMModel.id == model_id)
    )
    model = await session.scalar(stmt)
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found")
    return model


def _api_key_for(provider: Provider) -> str:
    """Saved key first, then the key in backend/.env, then a dummy key for local servers."""
    if provider.api_key_encrypted:
        try:
            return decrypt(provider.api_key_encrypted)
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail="Saved API key cannot be decrypted. Check ENCRYPTION_KEY"
            ) from exc
    settings = get_settings()
    env_keys = {"openai": settings.openai_api_key, "gemini": settings.gemini_api_key}
    if env_keys.get(provider.name):
        return env_keys[provider.name]
    if provider.kind == "local":
        return "local"
    raise HTTPException(status_code=400, detail=f"No API key saved for '{provider.name}'")


# ---------- Providers ----------

@router.get("/providers", response_model=list[ProviderOut])
async def list_providers(session: SessionDep):
    rows = await session.scalars(select(Provider).order_by(Provider.name))
    return [_provider_out(p) for p in rows.all()]


@router.post("/providers", response_model=ProviderOut, status_code=201)
async def create_provider(body: ProviderCreate, session: SessionDep):
    if await session.scalar(select(Provider).where(Provider.name == body.name)):
        raise HTTPException(status_code=409, detail=f"Provider '{body.name}' already exists")
    provider = Provider(
        name=body.name,
        kind=body.kind,
        base_url=body.base_url.rstrip("/"),
        is_enabled=body.is_enabled,
    )
    if body.api_key:
        provider.api_key_encrypted = _encrypt_or_400(body.api_key)
    session.add(provider)
    await session.commit()
    await session.refresh(provider)
    return _provider_out(provider)


@router.patch("/providers/{provider_id}", response_model=ProviderOut)
async def update_provider(provider_id: uuid.UUID, body: ProviderUpdate, session: SessionDep):
    provider = await _get_provider(session, provider_id)
    changes = body.model_dump(exclude_unset=True)
    if "api_key" in changes:
        new_key = changes.pop("api_key")
        provider.api_key_encrypted = _encrypt_or_400(new_key) if new_key else None
    if "base_url" in changes and changes["base_url"]:
        changes["base_url"] = changes["base_url"].rstrip("/")
    for field, value in changes.items():
        if value is not None:
            setattr(provider, field, value)
    await session.commit()
    await session.refresh(provider)
    return _provider_out(provider)


# ---------- Models ----------

@router.get("/models", response_model=list[ModelOut])
async def list_models(session: SessionDep, provider_id: uuid.UUID | None = None):
    stmt = select(LLMModel).options(selectinload(LLMModel.provider)).order_by(LLMModel.display_name)
    if provider_id:
        stmt = stmt.where(LLMModel.provider_id == provider_id)
    rows = await session.scalars(stmt)
    return [_model_out(m) for m in rows.all()]


@router.post("/models", response_model=ModelOut, status_code=201)
async def create_model(body: ModelCreate, session: SessionDep):
    await _get_provider(session, body.provider_id)
    duplicate = await session.scalar(
        select(LLMModel).where(
            LLMModel.provider_id == body.provider_id, LLMModel.model_name == body.model_name
        )
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="This provider already has that model")
    model = LLMModel(**body.model_dump())
    session.add(model)
    await session.commit()
    return _model_out(await _get_model(session, model.id))


@router.patch("/models/{model_id}", response_model=ModelOut)
async def update_model(model_id: uuid.UUID, body: ModelUpdate, session: SessionDep):
    model = await _get_model(session, model_id)
    nullable = {"cost_input_per_1m", "cost_output_per_1m"}
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None or field in nullable:
            setattr(model, field, value)
    await session.commit()
    await session.refresh(model)
    return _model_out(await _get_model(session, model_id))


@router.post("/models/{model_id}/test")
async def test_saved_model(model_id: uuid.UUID, body: ModelTestRequest, session: SessionDep):
    model = await _get_model(session, model_id)
    if not model.is_enabled or not model.provider.is_enabled:
        raise HTTPException(status_code=400, detail="This model or its provider is disabled")
    cfg = ProviderConfig(
        name=model.provider.name,
        base_url=model.provider.base_url,
        model=model.model_name,
        api_key=_api_key_for(model.provider),
    )
    try:
        result = await chat_with(
            cfg,
            [{"role": "user", "content": body.prompt}],
            temperature=model.default_temperature,
            max_tokens=min(model.default_max_tokens, 256),
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Provider error: {exc.response.text[:300]}") from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503, detail=f"Cannot reach {model.provider.name}: {exc.__class__.__name__}"
        ) from exc
    return result.to_dict()
