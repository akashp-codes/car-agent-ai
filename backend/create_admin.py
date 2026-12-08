"""Interactive CLI utility to create or update a staff admin user with a bcrypt password hash."""

from getpass import getpass
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.admin_user import AdminUser


def main() -> int:
    username = input("Admin username: ").strip().lower()
    if len(username) < 2:
        print("Error: username must be at least 2 characters.")
        return 1

    full_name = input("Full name (optional): ").strip() or None
    password = getpass("Password (min 8 chars): ")
    if len(password) < 8:
        print("Error: password must be at least 8 characters.")
        return 1

    confirm = getpass("Confirm password: ")
    if password != confirm:
        print("Error: passwords do not match.")
        return 1

    db = SessionLocal()
    try:
        existing = db.scalar(select(AdminUser).where(AdminUser.username == username))
        if existing is not None:
            existing.password_hash = hash_password(password)
            existing.full_name = full_name or existing.full_name
            existing.is_active = True
            db.commit()
            print(f"Updated password for admin user '{username}'.")
        else:
            admin = AdminUser(
                username=username,
                password_hash=hash_password(password),
                full_name=full_name,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            print(f"Created admin user '{username}'.")
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
