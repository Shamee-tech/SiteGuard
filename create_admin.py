
from getpass import getpass

from sqlalchemy.orm import Session
from pwdlib import PasswordHash

from database.connection import SessionLocal
from database.models import User, Website


password_hash = PasswordHash.recommended()


def create_admin():

    db: Session = SessionLocal()

    try:
        print("===== SiteGuard Admin Setup =====")

        username = input("Enter admin username: ").strip()
        email = input("Enter admin email: ").strip().lower()

        password = getpass("Create admin password: ")
        confirm_password = getpass("Confirm admin password: ")

        if not username or not email:
            print("Username and email are required.")
            return

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            return

        if password != confirm_password:
            print("Passwords do not match.")
            return

        existing_user = db.query(User).filter(
            (User.username == username)
            | (User.email == email)
        ).first()

        if existing_user:
            print("Username or email already exists.")
            return

        admin = User(
            username=username,
            email=email,
            password_hash=password_hash.hash(password),
            identity_provider="local",
            external_id=None,
            role="ADMIN",
            is_active=True
        )

        db.add(admin)
        db.flush()

        websites = db.query(Website).filter(
            Website.owner_id.is_(None)
        ).all()

        for website in websites:
            website.owner_id = admin.id

        db.commit()

        print("\nAdmin account created successfully!")
        print("Admin username:", admin.username)
        print("Websites assigned:", len(websites))

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
