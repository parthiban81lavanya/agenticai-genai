from dotenv import load_dotenv
import os
import json
import re

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.prompts import ChatPromptTemplate

load_dotenv()


class QAAgentLLM:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("WARNING: GEMINI_API_KEY not found. LLM will not run; fallback only.")

        # -------------------------------
        # LangChain LLM setup
        # -------------------------------
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash-lite",
            temperature=0,
            api_key=api_key
        )

        self.prompt_template = ChatPromptTemplate.from_template("""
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
""")

    # -------------------------------
    # Dict / Object support
    # -------------------------------
    def _get(self, claim, field, default=None):
        if isinstance(claim, dict):
            return claim.get(field, default)
        return getattr(claim, field, default)

    # -------------------------------
    # Safe JSON parser
    # -------------------------------
    def _extract_json(self, text):
        try:
            text = re.sub(r"```json|```", "", text).strip()
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                return json.loads(match.group())
            return json.loads(text)
        except Exception:
            raise ValueError(f"Invalid JSON from LLM: {text}")

    # -------------------------------
    # Fallback logic
    # -------------------------------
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
                "reasoning": "High risk - manual review required (fallback)."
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

    # -------------------------------
    # Main LLM QA validation
    # -------------------------------
    def validate(self, claim, dev_result, call_qa_llm):
        fraud_score = dev_result.get("fraud_score", 0)
        dev_decision = dev_result.get("decision", "UNKNOWN")

        print(f"[QA] call_qa_llm = {call_qa_llm}")

        # -------------------------------
        # Skip LLM if flag is False
        # -------------------------------
        if not call_qa_llm:
            print("[QA] Skipping LLM → Using fallback")
            return self._fallback(fraud_score)

        # -------------------------------
        # Extract claim features
        # -------------------------------
        claim_amount = self._get(claim, "total_claim_amount")
        premium = self._get(claim, "policy_annual_premium")
        age = self._get(claim, "insured_age")
        severity = self._get(claim, "incident_severity")
        prev_claims = self._get(claim, "previous_claims_count")
        hospital_risk = self._get(claim, "hospital_risk_score")

        prompt_input = {
            "claim_amount": claim_amount,
            "premium": premium,
            "age": age,
            "severity": severity,
            "prev_claims": prev_claims,
            "fraud_score": fraud_score,
            "dev_decision": dev_decision,
            "hospital_risk": hospital_risk
        }

        # -------------------------------
        # Call LangChain LLM
        # -------------------------------
        try:
            llm_prompt = self.prompt_template.format(**prompt_input)
            response = self.llm.invoke(llm_prompt)
            content = response.content.strip()

            print("\n[QA] LLM RAW OUTPUT:\n", content)
            qa_result = self._extract_json(content)

        except Exception as e:
            print("[QA] LLM Error:", e)
            print("[QA] Using fallback")
            qa_result = self._fallback(fraud_score)

        # -------------------------------
        # Safety defaults
        # -------------------------------
        qa_result.setdefault("status", "PENDING")
        qa_result.setdefault("risk_level", "MEDIUM")
        qa_result.setdefault("needs_human_approval", False)
        qa_result.setdefault("reasoning", "QA validation completed")

        print("[QA] Final Result:", qa_result)

        return qa_result