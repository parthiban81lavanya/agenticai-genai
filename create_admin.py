# from db.database import SessionLocal, AdminUser
# from werkzeug.security import generate_password_hash

# db = SessionLocal()

# admin = AdminUser(
#     email="admin@example.com",
#     password_hash=generate_password_hash("admin123"),
#     is_superadmin=True
# )

# db.add(admin)
# db.commit()
# db.close()

# print("Admin user created successfully!")

from db.database import SessionLocal, AdminUser
from werkzeug.security import generate_password_hash

def create_admin():
    """Create default admin user if not exists."""
    db = SessionLocal()
    try:
        if not db.query(AdminUser).filter_by(email="admin@example.com").first():
            admin = AdminUser(
                email="admin@example.com",
                password_hash=generate_password_hash("admin123"),
                is_superadmin=True
            )
            db.add(admin)
            db.commit()
            print("Admin user created successfully!")
    except Exception as e:
        db.rollback()
        print("Failed to create admin:", e)
    finally:
        db.close()