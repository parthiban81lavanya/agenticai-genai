import os
from dotenv import load_dotenv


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
from datetime import datetime

load_dotenv()

# ---------------------------------------------------
# ENV VARIABLES
# ---------------------------------------------------
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS")  # your local psql password
DB_NAME = os.getenv("DB_NAME", "claims_db")

# Environment: "local", "docker", "gcp"
ENV = os.getenv("ENV", "gcp").lower()

INSTANCE_CONNECTION_NAME = os.getenv(
    "INSTANCE_CONNECTION_NAME",
    "gcphic-projectid:us-central1:gchic-db"
)

# Optional override: DATABASE_URL (useful for Cloud Run)
DATABASE_URL = os.getenv("DATABASE_URL")

# ---------------------------------------------------
# DATABASE URL LOGIC
# ---------------------------------------------------
# ---------------- DATABASE URL LOGIC ----------------
if DATABASE_URL:
    db_url = DATABASE_URL
    print("Using DATABASE_URL")

elif ENV == "gcp":
    if not DB_PASS:
        raise ValueError(" DB_PASS not set in Cloud Run")
    # Cloud Run / Cloud SQL
    db_url = (
        f"postgresql+psycopg2://{DB_USER}:{DB_PASS}"
        f"@/{DB_NAME}?host=/cloudsql/{INSTANCE_CONNECTION_NAME}"
    )
    #db_url = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@/{DB_NAME}?host=/cloudsql/{INSTANCE_CONNECTION_NAME}"
    print("Using Cloud SQL via Unix socket")

elif ENV == "docker":
    # Docker container connecting to local DB
    db_host = os.getenv("DB_HOST", "host.docker.internal")
    db_port = os.getenv("DB_PORT", "5432")
    db_url = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{db_host}:{db_port}/{DB_NAME}"
    
    print("Using Docker DB")

else:
    # Local machine
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_url = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{db_host}:{db_port}/{DB_NAME}"
    print("Using Local DB")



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

print("Connecting to:", db_url)

# ---------------------------------------------------
# DB SESSION (IMPORTANT FOR AGENTS)
# ---------------------------------------------------

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ---------------------------------------------------
# COMMON BASE MODEL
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
# CLAIM TABLE (UPDATED)
# ---------------------------------------------------

class Claim(Base, BaseModel):
    __tablename__ = "claims"

    id = Column(Integer, primary_key=True, index=True)

    # REQUIRED FOR ORCHESTRATOR
    claim_id = Column(String(50), unique=True, index=True)
    customer_id = Column(String(50), index=True)

    # -----------------------------
    # INPUT FEATURES
    # -----------------------------
    total_claim_amount = Column(Float, nullable=False)
    insured_age = Column(Integer, nullable=False)
    policy_annual_premium = Column(Float, nullable=False)
    policy_duration_years = Column(Integer, nullable=False)

    # FIX: store numeric (compatible with rules)
    incident_severity = Column(Integer, nullable=False)

    previous_claims_count = Column(Integer, default=0)
    hospital_risk_score = Column(Float, default=0.0)
    is_emergency = Column(Boolean, default=False)
    

    # -----------------------------
    # DEV AGENT OUTPUT
    # -----------------------------
    fraud_probability = Column(Float)
    #decision = Column(String(10))

    # -----------------------------
    # QA AGENT OUTPUT
    # -----------------------------
    risk_level = Column(String(20))
    status = Column(String(50))  # APPROVED / REJECTED / PENDING

    # -----------------------------
    # HUMAN AGENT OUTPUT
    # -----------------------------
    final_decision = Column(String(50))

    # -----------------------------
    # QA FLAGS
    # -----------------------------
    needs_human_approval = Column(Boolean, default=False)

    # -----------------------------
    # AUDIT / REASONING
    # -----------------------------
    rejected_reason = Column(Text, nullable=True)

    # ---------------------------------------------------
    #  CONVERT TO DICT (VERY IMPORTANT)
    # ---------------------------------------------------
    def to_dict(self):
        return {
            "claim_id": self.claim_id,
            "customer_id": self.customer_id,
            "total_claim_amount": self.total_claim_amount,
            "insured_age": self.insured_age,
            "policy_annual_premium": self.policy_annual_premium,
            "policy_duration_years": self.policy_duration_years,  
            "incident_severity": self.incident_severity,
            "previous_claims_count": self.previous_claims_count,
            "hospital_risk_score": self.hospital_risk_score,
            "is_emergency": self.is_emergency, 
            "fraud_probability": self.fraud_probability,
            "risk_level": self.risk_level,
            "status": self.status,
            "final_decision": self.final_decision,
            "needs_human_approval": self.needs_human_approval,
            "rejected_reason": self.rejected_reason
        }

# ---------------------------------------------------
# ADMIN USERS
# ---------------------------------------------------

class AdminUser(Base, BaseModel):
    __tablename__ = "admin_users"

    id = Column(Integer, primary_key=True, index=True)

    email = Column(String(120), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)

    is_active = Column(Boolean, default=True)
    is_superadmin = Column(Boolean, default=False)

# ---------------------------------------------------
# INIT DB
# ---------------------------------------------------

def init_db(create_admin_user=True):

    Base.metadata.create_all(bind=engine)
    print("Tables created")

    if create_admin_user:
        try:
            from create_admin import create_admin
            create_admin()
        except Exception as e:
            print(" Admin creation skipped:", e)

            from datetime import datetime



class AuditLog(Base, BaseModel):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)

    claim_id = Column(String(50))
    customer_id = Column(String(50))
    claim_amount = Column(Float)

 # ---------------------------
    # DevAgent output
    # ---------------------------
    dev_decision = Column(String(20))       # APPROVE / REJECT / REVIEW
    fraud_score = Column(Float)             # DevAgent fraud probability
    dev_risk_level = Column(String(20))     # LOW / MEDIUM / HIGH
    dev_reasoning = Column(Text)            # DevAgent LLM reasoning

    # ---------------------------
    # QAAgent output
    # ---------------------------
    qa_status = Column(String(50))          # APPROVED / REJECTED / PENDING
    qa_risk_level = Column(String(20))      # QA evaluated risk
    qa_reasoning = Column(Text)             # QA reasoning

    # ---------------------------
    # Orchestrator / final
    # ---------------------------
    final_status = Column(String(50))
    agent_used = Column(String(50))
    reviewer = Column(String(50), default="System")