import os
import jwt
import datetime
from functools import wraps
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    make_response,
    jsonify
)
from werkzeug.security import check_password_hash

from orchestrator import Orchestrator
from db.database import SessionLocal, init_db, Claim, AdminUser
from claim_agents.audit_agent import AuditAgent   

# ---------------------------------------------------
# APP CONFIG
# ---------------------------------------------------

app = Flask(__name__)

SECRET_KEY = os.getenv("JWT_SECRET", "change-this-in-production")
JWT_EXPIRATION_MINUTES = 30

# Initialize DB + Agents
init_db()
orchestrator = Orchestrator()
audit_agent = AuditAgent()

# ---------------------------------------------------
# HEALTH CHECK (FOR GCP)
# ---------------------------------------------------

@app.route("/health")
def health():
    return {"status": "OK"}, 200

# ---------------------------------------------------
# JWT AUTH
# ---------------------------------------------------

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.cookies.get("admin_token")

        if not token:
            return redirect(url_for("login"))

        try:
            jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        except Exception:
            return redirect(url_for("login"))

        return f(*args, **kwargs)

    return decorated

# ---------------------------------------------------
# HOME
# ---------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")

# ---------------------------------------------------
# SUBMIT CLAIM
# ---------------------------------------------------

@app.route("/submit", methods=["POST"])
def submit_claim():

    db = SessionLocal()

    try:
        # -----------------------------
        # INPUTS
        # -----------------------------
        total_claim_amount = float(request.form.get("total_claim_amount", 0))
        insured_age = int(request.form.get("insured_age", 0))
        policy_annual_premium = float(request.form.get("policy_annual_premium", 0))
        incident_severity = int(request.form.get("incident_severity", 0))
        policy_duration = int(request.form.get("policy_duration", 0))
        previous_claims_count = int(request.form.get("previous_claims_count", 0))
        hospital_risk_score = float(request.form.get("hospital_risk_score", 0))
        is_emergency = int(request.form.get("is_emergency") or 0)

        # -----------------------------
        # TEMP CLAIM OBJECT
        # -----------------------------
        class TempClaim:
            pass

        claim_obj = TempClaim()
        claim_obj.claim_id = f"CLM-{int(datetime.datetime.now().timestamp())}"
        claim_obj.customer_id = "CUS001"
        claim_obj.claim_amount = total_claim_amount
        claim_obj.total_claim_amount = total_claim_amount
        claim_obj.insured_age = insured_age
        claim_obj.policy_annual_premium = policy_annual_premium
        claim_obj.incident_severity = incident_severity
        claim_obj.policy_duration_years = policy_duration
        claim_obj.previous_claims_count = previous_claims_count
        claim_obj.hospital_risk_score = hospital_risk_score
        claim_obj.is_emergency = is_emergency

        # -----------------------------
        # AI ORCHESTRATION
        # -----------------------------
        result = orchestrator.process_claim(claim_obj)

        #final_status = result.get("status", "PENDING")
        final_status = (result.get("status", "PENDING") or "PENDING").strip().upper()
        fraud_prob = result.get("fraud_score", 0)
        risk_level = result.get("risk_level", "LOW")
        reject_reason = result.get("reject_reason", "N/A")
        agent_used = result.get("agent_used", "SYSTEM")

        # -----------------------------
        # SAVE TO DB
        # -----------------------------
        claim_record = Claim(
            total_claim_amount=total_claim_amount,
            policy_annual_premium=policy_annual_premium,
            insured_age=insured_age,
            incident_severity=str(incident_severity),  #  FIX (DB expects string)
            policy_duration_years = policy_duration,
            previous_claims_count=previous_claims_count,
            hospital_risk_score=hospital_risk_score,
            is_emergency=is_emergency,
            fraud_probability=fraud_prob,
            status=final_status,
            final_decision=final_status,
            risk_level=risk_level,
            rejected_reason=reject_reason,
            needs_human_approval=(final_status == "PENDING")
        )

        db.add(claim_record)
        db.commit()
        db.refresh(claim_record)

        # -----------------------------
        # AUDIT LOG
        # -----------------------------
        audit_agent.log_decision(
            claim=claim_obj,
            dev_result={"fraud_score": fraud_prob},
            qa_result={
                "status": final_status,
                "risk_level": risk_level,
                "reasoning": reject_reason
            },
            final_status=final_status,
            agent_used=agent_used
        )

        # -----------------------------
        # RESPONSE
        # -----------------------------
        return render_template(
            "result.html",
            final_status=final_status,
            fraud_prob=round(fraud_prob, 4),
            risk_level=risk_level,
            rejected_reason=reject_reason
        )

    except Exception as e:
        db.rollback()
        return f"Error: {str(e)}"

    finally:
        db.close()

# ---------------------------------------------------
# LOGIN
# ---------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        db = SessionLocal()

        try:
            email = request.form["email"]
            password = request.form["password"]

            admin = db.query(AdminUser).filter_by(email=email).first()

            if admin and check_password_hash(admin.password_hash, password):

                token = jwt.encode(
                    {
                        "admin_id": admin.id,
                        "exp": datetime.datetime.utcnow()
                        + datetime.timedelta(minutes=JWT_EXPIRATION_MINUTES)
                    },
                    SECRET_KEY,
                    algorithm="HS256"
                )

                response = make_response(redirect(url_for("admin_dashboard")))
                response.set_cookie(
                    "admin_token",
                    token,
                    httponly=True,
                    samesite="Lax"
                )

                return response

            return render_template("login.html", error="Invalid credentials")

        finally:
            db.close()

    return render_template("login.html")

# ---------------------------------------------------
# ADMIN DASHBOARD
# ---------------------------------------------------
@app.route("/admin")
@token_required
def admin_dashboard():

    db = SessionLocal()

    try:
        #  Always fetch latest data
        claims = db.query(Claim).order_by(Claim.id.desc()).all()

                # Normalize status safely
        def get_status(claim):
            #return (claim.status or "").strip().upper()
            status = (claim.status or "").strip().upper()
            # Map extra statuses to supported ones
            if status in ["PENDING_HUMAN_REVIEW", "PENDING_REVIEW", "UNDER_REVIEW"]:
             return "PENDING"

            return status

        pending_claims = [c for c in claims if get_status(c) == "PENDING"]
        approved_claims = [c for c in claims if get_status(c) == "APPROVED"]
        rejected_claims = [c for c in claims if get_status(c) == "REJECTED"]

        other_claims = [
            c for c in claims
            if get_status(c) not in ["PENDING", "APPROVED", "REJECTED"]
        ]


        #  Debug logs (important)
        print("---- DASHBOARD DEBUG ----")
        print("Total:", len(claims))
        print("Pending:", len(pending_claims))
        print("Approved:", len(approved_claims))
        print("Rejected:", len(rejected_claims))
        print("Others:", len(other_claims))

        response = make_response(render_template(
            "admin.html",
            claims=claims,
            pending_claims=pending_claims,
            rejected_claims=rejected_claims,
            approved_claims=approved_claims,
            other_claims=other_claims  # optional
        ))

        #  Prevent caching (VERY IMPORTANT )
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

        return response

    except Exception as e:
        print("Dashboard Error:", str(e))
        return "Error loading dashboard"

    finally:
        db.close()
        
# @app.route("/admin")
# @token_required
# def admin_dashboard():

#     db = SessionLocal()

#     try:
#         claims = db.query(Claim).order_by(Claim.id.desc()).all()

#         pending_claims = [c for c in claims if c.status == "PENDING"]
#         rejected_claims = [c for c in claims if c.status == "REJECTED"]
#         approved_claims = [c for c in claims if c.status == "APPROVED"]

#         return render_template(
#             "admin.html",
#             pending_claims=pending_claims,
#             rejected_claims=rejected_claims,
#             approved_claims=approved_claims,
#         )

#     finally:
#         db.close()

# ---------------------------------------------------
# APPROVE / REJECT
# ---------------------------------------------------

@app.route("/approve/<int:claim_id>", methods=["POST"])
@token_required
def approve_claim(claim_id):

    db = SessionLocal()

    try:
        claim = db.query(Claim).filter(Claim.id == claim_id).first()

        if claim:
            claim.status = "APPROVED"
            claim.final_decision = "APPROVED"
            claim.needs_human_approval = False

            db.commit()

        return redirect(url_for("admin_dashboard"))

    finally:
        db.close()


@app.route("/reject/<int:claim_id>", methods=["POST"])
@token_required
def reject_claim(claim_id):

    db = SessionLocal()

    try:
        claim = db.query(Claim).filter(Claim.id == claim_id).first()

        if claim:
            claim.status = "REJECTED"
            claim.final_decision = "REJECTED"
            claim.needs_human_approval = False
            claim.rejected_reason = "Rejected by Admin"

            db.commit()

        return redirect(url_for("admin_dashboard"))

    finally:
        db.close()

# ---------------------------------------------------
# AUDIT LOGS
# ---------------------------------------------------

# @app.route("/audit_logs", methods=["GET"])
# def view_audit_logs():
#     return jsonify(audit_agent.get_all_logs())

# @app.route("/audit_logs")
# @token_required
# def audit_dashboard():

#     logs = audit_agent.get_logs(100)

#     return render_template("c_audit_logs.html", logs=logs)

@app.route("/api/audit_logs", methods=["GET"])
def view_audit_logs():
    logs = audit_agent.get_all_logs()

    def to_dict(log):
        return {
            "id": log.id,
            "claim_id": log.claim_id,
            "customer_id": log.customer_id,
            "claim_amount": float(log.claim_amount or 0),
            "fraud_score": float(log.fraud_score or 0),
            "risk_level": log.risk_level,
            "qa_status": log.qa_status,
            "qa_reasoning": log.qa_reasoning,
            "final_status": log.final_status,
            "agent_used": log.agent_used,
            "reviewer": log.reviewer,
            "created_at": log.created_at.isoformat() if log.created_at else None
        }

    return jsonify([to_dict(l) for l in logs])

@app.route("/audit_logs")
@token_required
def audit_dashboard():
    logs = audit_agent.get_all_logs(100)
    return render_template("audit_logs.html", logs=logs)

# ---------------------------------------------------
# LOGOUT
# ---------------------------------------------------

@app.route("/logout", methods=["POST"])
def logout():
    response = make_response(redirect(url_for("login")))
    response.set_cookie("admin_token", "", expires=0)
    return response

# @app.route("/fix-statuses")
# def fix_statuses():

#     db = SessionLocal()

#     try:
#         claims = db.query(Claim).all()

#         for c in claims:
#             if c.status:
#                 c.status = c.status.strip().upper()

#         db.commit()

#         return "Statuses cleaned successfully!"

#     finally:
#         db.close()
# ---------------------------------------------------
# RUN
# ---------------------------------------------------

if __name__ == "__main__":
    #port = int(os.getenv("PORT", 8080))  #  Cloud Run compatible
    
    #app.run(host="0.0.0.0", port=port, debug=True)
    
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)