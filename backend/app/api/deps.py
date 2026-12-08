"""Shared FastAPI dependencies for login.

- get_current_user_optional: the logged in user, or None when no token was sent.
- get_current_user: the logged in user, or a 401 error.
- auth_guard: added to every protected router in main.py. It only blocks
  requests without a token when AUTH_REQUIRED=true in backend/.env.
- require_admin: only users with the admin role.
"""

import uuid
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthNotConfigured, decode_access_token
from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_session

_bearer = HTTPBearer(auto_error=False)


async def get_current_user_optional(
    session: Annotated[AsyncSession, Depends(get_session)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User | None:
    if credentials is None:
        return None
    try:
        data = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(data["sub"])
    except AuthNotConfigured as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except (jwt.InvalidTokenError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=401, detail="Invalid or expired token", headers={"WWW-Authenticate": "Bearer"}
        ) from exc
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")
    return user


async def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    if user is None:
        raise HTTPException(
            status_code=401, detail="Please log in", headers={"WWW-Authenticate": "Bearer"}
        )
    return user


async def auth_guard(user: Annotated[User | None, Depends(get_current_user_optional)]) -> None:
    if get_settings().auth_required and user is None:
        raise HTTPException(
            status_code=401, detail="Please log in", headers={"WWW-Authenticate": "Bearer"}
        )


async def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can do this")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_current_user_optional)]
