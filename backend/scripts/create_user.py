"""Create a user from the command line. The first user ever created is an admin.

Run from the backend folder:
    python -m scripts.create_user
It asks for the email, name, password and role. The password is not shown while typing.
"""

import asyncio
import getpass

from sqlalchemy import func, select

from app.core.auth import hash_password
from app.db.models import User
from app.db.session import SessionLocal


async def main() -> None:
    email = input("Email: ").strip().lower()
    full_name = input("Full name: ").strip()
    password = getpass.getpass("Password (at least 8 characters): ")
    if len(password) < 8:
        print("Password is too short. Nothing was saved.")
        return
    if getpass.getpass("Type the password again: ") != password:
        print("The passwords do not match. Nothing was saved.")
        return

    async with SessionLocal() as session:
        if await session.scalar(select(User).where(User.email == email)):
            print(f"A user with {email} already exists. Nothing was saved.")
            return
        is_first = not await session.scalar(select(func.count()).select_from(User))
        role = "admin" if is_first else (input("Role (admin, developer or viewer) [developer]: ").strip() or "developer")
        if role not in {"admin", "developer", "viewer"}:
            print("Unknown role. Nothing was saved.")
            return
        session.add(User(email=email, full_name=full_name, password_hash=hash_password(password), role=role))
        await session.commit()
    print(f"Created {role} user {email}. Log in with POST /auth/login")


if __name__ == "__main__":
    asyncio.run(main())
