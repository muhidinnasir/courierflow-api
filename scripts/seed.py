"""Seed local development users for quick API exploration.

Refuses to run when APP_ENV=production. Passwords are supplied via environment
variables or generated with random local-only defaults printed to stdout.
"""

import os
import secrets
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import User, UserRole
from app.db.session import get_session_factory


def main() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        print("Refusing to run seed script in production.", file=sys.stderr)
        sys.exit(1)

    # `.example` is reserved for documentation, and unlike `.local` the login accepts it.
    seed_accounts = [
        ("admin@courierflow.example", "Demo Admin", UserRole.ADMIN),
        ("dispatcher@courierflow.example", "Demo Dispatcher", UserRole.DISPATCHER),
        ("courier@courierflow.example", "Demo Courier", UserRole.COURIER),
        ("customer@courierflow.example", "Demo Customer", UserRole.CUSTOMER),
    ]
    configured_password = os.environ.get("SEED_DEFAULT_PASSWORD")

    session_factory = get_session_factory()
    with session_factory() as db:
        for email, full_name, role in seed_accounts:
            existing = db.scalar(select(User).where(User.email == email))
            if existing is not None:
                print(f"exists  {role.value:10s} {email}")
                continue
            password = configured_password or secrets.token_urlsafe(12)
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    password_hash=hash_password(password),
                    role=role,
                )
            )
            db.commit()
            print(f"created {role.value:10s} {email}  password={password}")


if __name__ == "__main__":
    main()
