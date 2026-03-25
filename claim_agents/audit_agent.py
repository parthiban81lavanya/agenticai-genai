from db.database import SessionLocal, AuditLog

class AuditAgent:

    def log_decision(
        self,
        claim,
        dev_result,
        qa_result,
        final_status,
        agent_used,
        reviewer="System"
    ):

        db = SessionLocal()

        try:
            record = AuditLog(
                claim_id=getattr(claim, "claim_id", None),
                customer_id=getattr(claim, "customer_id", None),
                claim_amount=getattr(claim, "claim_amount", 0),

                fraud_score=dev_result.get("fraud_score", 0),
                risk_level=qa_result.get("risk_level", "LOW"),

                qa_status=qa_result.get("status", "UNKNOWN"),
                qa_reasoning=qa_result.get("reasoning", ""),

                final_status=final_status,
                agent_used=agent_used,
                reviewer=reviewer
            )

            db.add(record)
            db.commit()

            print("Audit log saved to DB")

        except Exception as e:
            db.rollback()
            print(" Audit log failed:", str(e))

        finally:
            db.close()

    # -----------------------------------
    # FETCH LOGS
    # -----------------------------------
    #def get_logs(self, limit=50):
    def get_all_logs(self, limit=50):

        db = SessionLocal()

        try:
            logs = (
                db.query(AuditLog)
                .order_by(AuditLog.id.desc())
                .limit(limit)
                .all()
            )

            return logs

        finally:
            db.close()