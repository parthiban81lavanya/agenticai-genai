from db.database import SessionLocal, AuditLog

class AuditAgent:

    @staticmethod
    def log_decision(
        claim,
        dev_result,
        qa_result,
        final_status,
        agent_used,
        reviewer="System"
    ):
        """
        Logs the decision of DevAgent + QAAgent for a claim.
        Stores both DevAgent reasoning and QA reasoning.
        """
        db = SessionLocal()

        try:
            record = AuditLog(
                # ---------------------------
                # Claim / Customer Info
                # ---------------------------
                claim_id=getattr(claim, "claim_id", None),
                customer_id=getattr(claim, "customer_id", None),
                claim_amount=getattr(claim, "total_claim_amount", 0),

                # ---------------------------
                # DevAgent fields
                # ---------------------------
                fraud_score=dev_result.get("fraud_score", 0),
                dev_risk_level=dev_result.get("risk_level", "LOW"),
                dev_reasoning=dev_result.get("reasoning", ""),

                # ---------------------------
                # QAAgent fields
                # ---------------------------
                qa_status=qa_result.get("status", "UNKNOWN"),
                qa_risk_level=qa_result.get("risk_level", "LOW"),
                qa_reasoning=qa_result.get("reasoning", ""),

                # ---------------------------
                # Final / Orchestrator Info
                # ---------------------------
                final_status=final_status,
                agent_used=agent_used,
                reviewer=reviewer
            )

            db.add(record)
            db.commit()
            print("Audit log saved to DB")

        except Exception as e:
            db.rollback()
            print("Audit log failed:", str(e))

        finally:
            db.close()

    # -----------------------------------
    # FETCH LOGS
    # -----------------------------------
    def get_all_logs(self, limit=50):
        """
        Fetch the most recent audit logs.
        """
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