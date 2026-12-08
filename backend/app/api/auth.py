"""Login and user routes.

    POST /auth/login             email + password -> token
    GET  /auth/me                the logged in user
    POST /auth/change-password   change your own password
    GET  /auth/users             all users (admin only)
    POST /auth/users             add a user (admin only, or anyone while no user exists)

The very first user must be created with: python -m scripts.create_user
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, OptionalUser
from app.core.auth import AuthNotConfigured, create_access_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_session
from app.schemas.auth import LoginRequest, PasswordChange, TokenOut, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        role=u.role,
        last_login_at=u.last_login_at,
        created_at=u.created_at,
    )


@router.post("/login", response_model=TokenOut)
async def login(body: LoginRequest, session: SessionDep):
    user = await session.scalar(select(User).where(User.email == body.email))
    # Same message for a wrong email and a wrong password, so emails cannot be guessed.
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    try:
        token, expires_in = create_access_token(user.id, user.role)
    except AuthNotConfigured as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(user)
    return TokenOut(access_token=token, expires_in=expires_in, user=_user_out(user))


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return _user_out(user)


@router.post("/change-password", status_code=204)
async def change_password(body: PasswordChange, user: CurrentUser, session: SessionDep):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    await session.commit()


@router.get("/users", response_model=list[UserOut])
async def list_users(user: CurrentUser, session: SessionDep):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can see all users")
    rows = await session.scalars(select(User).order_by(User.created_at))
    return [_user_out(u) for u in rows.all()]


@router.post("/users", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, user: OptionalUser, session: SessionDep):
    user_count = await session.scalar(select(func.count()).select_from(User))
    if user_count:  # after the first user, only an admin may add users
        if user is None or user.role != "admin":
            raise HTTPException(status_code=403, detail="Only an admin can add users")
    if await session.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    new_user = User(
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role if user_count else "admin",  # the first user is always admin
    )
    session.add(new_user)
    await session.commit()
    await session.refresh(new_user)
    return _user_out(new_user)
