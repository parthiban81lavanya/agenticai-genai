import os
from db.database import SessionLocal, AdminUser
from werkzeug.security import generate_password_hash


def create_admin(
    email=None,
    password=None,
    is_superadmin=True
):
    """
    Create admin user safely.
    Compatible with:
    - Docker (.env)
    - GCP deployment
    - Orchestrator startup
    """

    # ---------------------------------------
    # LOAD FROM ENV (BEST PRACTICE)
    # ---------------------------------------
    email = email or os.getenv("ADMIN_EMAIL", "admin@example.com")
    password = password or os.getenv("ADMIN_PASSWORD", "admin123")

    db = SessionLocal()

    try:
        # ---------------------------------------
        # CHECK IF EXISTS
        # ---------------------------------------
        existing = db.query(AdminUser).filter_by(email=email).first()

        if existing:
            print(f" Admin already exists: {email}")
            return existing

        # ---------------------------------------
        # CREATE ADMIN
        # ---------------------------------------
        admin = AdminUser(
            email=email,
            password_hash=generate_password_hash(password),
            is_superadmin=is_superadmin
        )

        db.add(admin)
        db.commit()

        print(f" Admin user created: {email}")

        return admin

    except Exception as e:
        db.rollback()
        print(" Failed to create admin:", str(e))

    finally:
        db.close()