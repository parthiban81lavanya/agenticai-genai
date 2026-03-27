import json
class QAAgent:
    

    # ---------------------------------------
    # SUPPORT DICT + OBJECT (SAFE)
    # ---------------------------------------
    def _get(self, claim, field, default=0):
        try:
            if isinstance(claim, dict):
                return claim.get(field, default)
            return getattr(claim, field, default)
        except Exception:
            return default

    # ---------------------------------------
    # MAIN VALIDATION
    # ---------------------------------------
    def validate(self, claim, dev_result):

        fraud_score = dev_result.get("fraud_score", 0) or 0

        risk_level = "LOW"
        needs_human = False
        reasoning = []

        # ---------------------------------------
        # Rule 1: Fraud Score
        # ---------------------------------------
        if fraud_score >= 0.85:
            risk_level = "HIGH"
            reasoning.append("Fraud score extremely high.")

        elif fraud_score >= 0.60:
            risk_level = "MEDIUM"
            reasoning.append("Fraud score moderately high.")

        # ---------------------------------------
        # Rule 2: Claim Ratio (SAFE)
        # ---------------------------------------
        claim_amount = self._get(claim, "total_claim_amount", 0)
        premium = self._get(claim, "policy_annual_premium", 0)

        claim_ratio = (claim_amount / premium) if premium not in [0, None] else 0

        if claim_ratio > 12:
            risk_level = "HIGH"
            reasoning.append("Claim ratio unusually high.")

        # ---------------------------------------
        # Rule 3: Previous Claims
        # ---------------------------------------
        previous_claims = self._get(claim, "previous_claims_count", 0)

        if previous_claims > 5:
            needs_human = True
            reasoning.append("Multiple previous claims detected.")

        # ---------------------------------------
        # Rule 4: Age + Severity
        # ---------------------------------------
        age = self._get(claim, "insured_age", 0)
        severity = self._get(claim, "incident_severity", 0)

        if age < 23 and severity >= 3:
            needs_human = True
            reasoning.append("Young claimant with severe incident.")

        # ---------------------------------------
        # FINAL STATUS (STRICT FOR ORCHESTRATOR)
        # ---------------------------------------
        if risk_level == "HIGH":
            status = "REJECTED"

        elif needs_human:
            status = "PENDING"

        else:
            status = "APPROVED"

        # ---------------------------------------
        # FINAL RESPONSE (SAFE DEFAULTS)
        # ---------------------------------------
        # return {
        #     "status": status,
        #     "risk_level": risk_level,
        #     "needs_human_approval": needs_human,
        #     "reasoning": " | ".join(reasoning) if reasoning else "No major QA flags"
        # }
        output = {
            "status": status,
            "risk_level": risk_level,
            "needs_human_approval": needs_human,
            "reasoning": " | ".join(reasoning) if reasoning else "No major QA flags"
        }

        print(json.dumps(output, indent=4))

        return output
    