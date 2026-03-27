from dotenv import load_dotenv
import os
import json
import re

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.prompts import ChatPromptTemplate

load_dotenv()


class HumanAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("WARNING: GEMINI_API_KEY not found. Fallback will be used.")

        # -------------------------------
        # LLM Setup (LangChain)
        # -------------------------------
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash-lite",
            temperature=0,
            api_key=api_key
        )

        self.prompt_template = ChatPromptTemplate.from_template("""
You are a senior Human Insurance Reviewer.

Make a FINAL decision for this claim.

Claim:
- Amount: {claim_amount}
- Premium: {premium}
- Age: {age}
- Severity: {severity}
- Previous Claims: {prev_claims}

Fraud Score: {fraud_score}
Risk Level: {risk_level}

Return ONLY JSON:

{{
    "status": "APPROVED or REJECTED or APPROVED_WITH_INVESTIGATION",
    "reasoning": "short explanation"
}}

Guidelines:
- High fraud → REJECT
- Medium risk → APPROVED_WITH_INVESTIGATION
- Low risk → APPROVED
""")

    # -------------------------------
    # Dict / Object support
    # -------------------------------
    def _get(self, claim, field, default=None):
        try:
            if isinstance(claim, dict):
                return claim.get(field, default)
            return getattr(claim, field, default)
        except Exception:
            return default

    # -------------------------------
    # Safe JSON extractor
    # -------------------------------
    def _extract_json(self, text):
        try:
            # remove code fences if present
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
    def _fallback(self, fraud_score, risk_level):
        if fraud_score > 0.85 or risk_level == "HIGH":
            return "REJECTED", "High fraud confidence. Rejected by fallback."
        elif fraud_score > 0.75 or risk_level == "MEDIUM":
            return "APPROVED_WITH_INVESTIGATION", "Approved with investigation (fallback)."
        else:
            return "APPROVED", "Low fraud risk. Approved by fallback."

    # -------------------------------
    # Main Human Review Method
    # -------------------------------
    def review(self, claim, dev_result, qa_result):
        fraud_score = dev_result.get("fraud_score", 0)
        risk_level = qa_result.get("risk_level", "LOW")
        claim_id = self._get(claim, "claim_id", "UNKNOWN")

        # Extract key claim fields
        claim_amount = self._get(claim, "total_claim_amount")
        premium = self._get(claim, "policy_annual_premium")
        age = self._get(claim, "insured_age")
        severity = self._get(claim, "incident_severity")
        prev_claims = self._get(claim, "previous_claims_count")

        # -------------------------------
        # Prepare prompt via LangChain template
        # -------------------------------
        prompt_input = {
            "claim_amount": claim_amount,
            "premium": premium,
            "age": age,
            "severity": severity,
            "prev_claims": prev_claims,
            "fraud_score": fraud_score,
            "risk_level": risk_level
        }

        # -------------------------------
        # Call LLM
        # -------------------------------
        try:
            llm_prompt = self.prompt_template.format(**prompt_input)
            response = self.llm.invoke(llm_prompt)
            content = response.content.strip()

            parsed = self._extract_json(content)
            status = parsed.get("status", "APPROVED")
            reasoning = parsed.get("reasoning", "Human decision applied.")

            print(f"HumanAgent LLM Decision: {status} - {reasoning}")

        except Exception as e:
            print("LLM Error:", e)
            status, reasoning = self._fallback(fraud_score, risk_level)
            print(f"HumanAgent Fallback Decision: {status} - {reasoning}")

        # -------------------------------
        # Return compatible with Orchestrator
        # -------------------------------
        return {
            "claim_id": claim_id,
            "status": status,
            "risk_level": risk_level,
            "needs_human_approval": False,
            "reasoning": reasoning,
            "reject_reason": reasoning,  # backward compatibility
            "reviewed_by": "HumanAgent",
            "fraud_score": fraud_score
        }