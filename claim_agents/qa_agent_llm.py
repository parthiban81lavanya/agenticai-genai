from dotenv import load_dotenv
import os
import json
import re
import google.generativeai as genai

load_dotenv()


class QAAgentLLM:

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            print("WARNING: GEMINI_API_KEY not found. LLM will not run.")

        #  Use REST to avoid gRPC issues
        genai.configure(api_key=api_key, transport="rest")

        self.model = genai.GenerativeModel("gemini-2.5-flash-lite")

    # ---------------------------------------
    # SUPPORT DICT + OBJECT
    # ---------------------------------------
    def _get(self, claim, field):
        if isinstance(claim, dict):
            return claim.get(field)
        return getattr(claim, field, None)

    # ---------------------------------------
    # SAFE JSON EXTRACTOR
    # ---------------------------------------
    def _extract_json(self, text):
        try:
            text = re.sub(r"```json|```", "", text).strip()
            match = re.search(r"\{.*\}", text, re.DOTALL)

            if match:
                return json.loads(match.group())

            return json.loads(text)

        except Exception:
            raise ValueError("Failed to parse JSON from LLM response")

    # ---------------------------------------
    # FALLBACK LOGIC
    # ---------------------------------------
    def _fallback(self, fraud_score):

        if fraud_score > 0.90:
            return {
                "status": "REJECTED",
                "risk_level": "HIGH",
                "needs_human_approval": False,
                "reasoning": "High fraud score detected (fallback)."
            }

        elif fraud_score > 0.75:
            return {
                "status": "PENDING_HUMAN_REVIEW",
                "risk_level": "HIGH",
                "needs_human_approval": True,
                "reasoning": "High risk - manual review required."
            }

        elif fraud_score > 0.60:
            return {
                "status": "PENDING_HUMAN_REVIEW",
                "risk_level": "MEDIUM",
                "needs_human_approval": True,
                "reasoning": "Moderate fraud score (fallback)."
            }

        else:
            return {
                "status": "APPROVED",
                "risk_level": "LOW",
                "needs_human_approval": False,
                "reasoning": "Low fraud score (fallback)."
            }

    # ---------------------------------------
    # MAIN VALIDATION FUNCTION
    # ---------------------------------------
    def validate(self, claim, dev_result, call_QALLM):

        fraud_score = dev_result.get("fraud_score", 0)
        dev_decision = dev_result.get("decision", "UNKNOWN")
        print("LLM QA is called to generate the reason")
        print(f"\n[QA] call_qa_llm = {call_QALLM}")

        # ---------------------------------------
        # HARD GATE (IMPORTANT)
        # ---------------------------------------
        if call_QALLM is not True:
            print(f"\n[QA] call_qa_llm (raw) = {call_QALLM}, type = {type(call_QALLM)}")
            print("[QA] Skipped → Using fallback")
            return self._fallback(fraud_score)

        # ---------------------------------------
        # EXTRACT CLAIM DATA
        # ---------------------------------------
        claim_amount = self._get(claim, "total_claim_amount")
        premium = self._get(claim, "policy_annual_premium")
        age = self._get(claim, "insured_age")
        severity = self._get(claim, "incident_severity")
        prev_claims = self._get(claim, "previous_claims_count")
        hospital_risk = self._get(claim, "hospital_risk_score")

        # ---------------------------------------
        # PROMPT
        # ---------------------------------------
        prompt = f"""
You are a senior Insurance QA Analyst.

Analyze this claim and return ONLY valid JSON.

Claim:
- Amount: {claim_amount}
- Premium: {premium}
- Age: {age}
- Severity: {severity}
- Previous Claims: {prev_claims}
- Hospital Risk: {hospital_risk}

Fraud Score: {fraud_score}
Dev Decision: {dev_decision}

Return STRICT JSON:

{{
    "status": "APPROVED or REJECTED or PENDING",
    "risk_level": "LOW or MEDIUM or HIGH",
    "needs_human_approval": true or false,
    "reasoning": "short explanation"
}}
"""

        # ---------------------------------------
        # LLM CALL
        # ---------------------------------------
        try:
            print("\n[QA] Calling Gemini LLM...")

            response = self.model.generate_content(prompt)
            content = response.text.strip()

            print("\n[QA] RAW OUTPUT:\n", content)

            qa_result = self._extract_json(content)

        except Exception as e:
            print("[QA] LLM Error:", e)
            print("[QA] Using fallback rules...")
            qa_result = self._fallback(fraud_score)

        # ---------------------------------------
        # SAFETY DEFAULTS
        # ---------------------------------------
        qa_result.setdefault("status", "PENDING")
        qa_result.setdefault("risk_level", "MEDIUM")
        qa_result.setdefault("needs_human_approval", False)
        qa_result.setdefault("reasoning", "QA validation completed")

        print("\n[QA] Final Result:", qa_result)

        return qa_result