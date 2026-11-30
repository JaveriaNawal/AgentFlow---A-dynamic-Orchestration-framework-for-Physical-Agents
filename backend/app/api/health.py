"""Health check for the API, PostgreSQL and Redis. The Dashboard reads this."""

from fastapi import APIRouter
from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine

router = APIRouter(tags=["health"])


async def check_database() -> str:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:  # report the error instead of crashing
        return f"error: {exc.__class__.__name__}"


async def check_redis() -> str:
    client = Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
    try:
        await client.ping()
        return "ok"
    except Exception as exc:
        return f"error: {exc.__class__.__name__}"
    finally:
        await client.aclose()


@router.get("/health")
async def health() -> dict:
    db, cache = await check_database(), await check_redis()
    status = "ok" if db == "ok" and cache == "ok" else "degraded"
    return {"status": status, "api": "ok", "database": db, "redis": cache}
