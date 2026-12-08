import getpass
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models.admin_user import AdminUser
from app.core.security import hash_password

username = input("Enter admin username: ").strip()

if not username:
    raise SystemExit("Username cannot be empty.")

new_password = getpass.getpass("Enter NEW password: ")
confirm_password = getpass.getpass("Confirm NEW password: ")

if len(new_password) < 12:
    raise SystemExit("Password must contain at least 12 characters.")

if len(new_password.encode("utf-8")) > 72:
    raise SystemExit("Password must not exceed 72 UTF-8 bytes.")

if new_password != confirm_password:
    raise SystemExit("Passwords do not match.")

confirmation = input(
    f"Type YES to reset the password for '{username}': "
)

if confirmation != "YES":
    raise SystemExit("Password reset cancelled.")

db = SessionLocal()

try:
    admin = db.scalar(
        select(AdminUser).where(AdminUser.username == username)
    )

    if admin is None:
        raise SystemExit("Admin account not found.")

    admin.password_hash = hash_password(new_password)
    db.commit()

    print("SUCCESS: Admin password changed.")

except Exception:
    db.rollback()
    raise

finally:
    db.close()
    new_password = None
    confirm_password = None
