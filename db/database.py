import os
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    Float,
    String,
    DateTime,
    Text,
    Boolean
)
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.sql import func
#from sqlalchemy import create_engine

# ---------------------------------------------------
# ENV VARIABLES
# ---------------------------------------------------

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "password")
DB_NAME = os.getenv("DB_NAME", "claims_db")

DB_HOST = os.getenv("DB_HOST", "host.docker.internal")
DB_PORT = os.getenv("DB_PORT", "5433")

INSTANCE_CONNECTION_NAME = os.getenv(
    "INSTANCE_CONNECTION_NAME",
    "gcphic-projectid:us-central1:gchic-db"
)

DATABASE_URL = os.getenv("DATABASE_URL")

# ---------------------------------------------------
# DATABASE URL LOGIC
# ---------------------------------------------------

if DATABASE_URL:
    db_url = DATABASE_URL
    print("Using DATABASE_URL from environment")

elif os.path.exists("/cloudsql"):
    db_url = (
        f"postgresql+psycopg2://{DB_USER}:{DB_PASS}"
        f"@/{DB_NAME}?host=/cloudsql/{INSTANCE_CONNECTION_NAME}"
    )
    print("Using Cloud SQL socket connection")

else:
    db_url = (
        f"postgresql+psycopg2://{DB_USER}:{DB_PASS}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
    print("Using Local/Docker database")

print("Database URL:", db_url)

# ---------------------------------------------------
# ENGINE
# ---------------------------------------------------

engine = create_engine(
    db_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=2
)

SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# ---------------------------------------------------
# COMMON BASE MODEL (Auto Timestamp)
# ---------------------------------------------------

class BaseModel:
    @declared_attr
    def created_at(cls):
        return Column(DateTime(timezone=True), server_default=func.now())

    @declared_attr
    def updated_at(cls):
        return Column(
            DateTime(timezone=True),
            server_default=func.now(),
            onupdate=func.now()
        )

# ---------------------------------------------------
# CLAIM TABLE
# ---------------------------------------------------

class Claim(Base, BaseModel):
    __tablename__ = "claims"

    id = Column(Integer, primary_key=True, index=True)

    # -----------------------------
    # INPUT FEATURES (index.html)
    # -----------------------------

    total_claim_amount = Column(Float, nullable=False)
    insured_age = Column(Integer, nullable=False)
    policy_annual_premium = Column(Float, nullable=False)

    # HIGH / MEDIUM / LOW (store as string)
    incident_severity = Column(String(20), nullable=False)

    previous_claims_count = Column(Integer, default=0)

    hospital_risk_score = Column(Float, default=0.0)

    # -----------------------------
    # ML OUTPUTS
    # -----------------------------

    fraud_probability = Column(Float)
    risk_level = Column(String(20))

    # APPROVED / REJECTED / INVESTIGATION
    status = Column(String(50))

    # Final decision after HumanAgent
    final_decision = Column(String(50))

    # -----------------------------
    # HUMAN / QA FIELDS
    # -----------------------------

    needs_human_approval = Column(Boolean, default=False)

    rejected_reason = Column(Text, nullable=True)

# ---------------------------------------------------
# ADMIN USERS TABLE
# ---------------------------------------------------

class AdminUser(Base, BaseModel):
    __tablename__ = "admin_users"

    id = Column(Integer, primary_key=True, index=True)

    email = Column(String(120), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)

    is_active = Column(Boolean, default=True)
    is_superadmin = Column(Boolean, default=False)

# ---------------------------------------------------
# CREATE TABLES
# ---------------------------------------------------

def init_db(create_admin_user=True):
    """Initialize DB tables. Optionally create admin."""
    Base.metadata.create_all(bind=engine)

    # Import create_admin but call only if explicitly requested
    if create_admin_user:
        try:
            from create_admin import create_admin
            create_admin()
        except Exception as e:
            # Log but don't crash on import/startup
            print("Admin creation skipped or failed:", e)
            
#def init_db():
    
   # Base.metadata.create_all(bind=engine)

# import here to avoid circular import
   # from create_admin import create_admin
    #create_admin()