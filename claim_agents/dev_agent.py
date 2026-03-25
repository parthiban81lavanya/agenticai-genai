import joblib
import numpy as np

# Gemini (LangChain)
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.prompts import ChatPromptTemplate

from dotenv import load_dotenv
import os

load_dotenv()

class DevAgent:

    def __init__(self):

        # -------------------------------
        # LOAD ML MODEL
        # -------------------------------
        model_package = joblib.load("ml/fraud_model.pkl")

        print("Saved model loaded")

        self.model = None
        self.scaler = None

        if hasattr(model_package, "predict_proba"):
            self.model = model_package

        elif isinstance(model_package, dict):

            if isinstance(model_package.get("model"), dict):
                inner = model_package["model"]
                self.model = inner.get("classifier")
                self.scaler = inner.get("scaler")

            elif hasattr(model_package.get("model"), "predict_proba"):
                self.model = model_package.get("model")
                self.scaler = model_package.get("scaler")

            elif hasattr(model_package.get("classifier"), "predict_proba"):
                self.model = model_package.get("classifier")
                self.scaler = model_package.get("scaler")

        if not hasattr(self.model, "predict_proba"):
            raise ValueError("Invalid model")

        # -------------------------------
        # GEMINI LLM SETUP
        # -------------------------------
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash-lite",
            #model="gemini-2.5-flash",
            #model="gemini-1.5-flash-002", 
            #model="gemini-1.5-flash",        #stable version
            #model="gemini-1.5-pro-latest", 
            temperature=0,
            #google_api_key=os.getenv("GEMINI_API_KEY") 
            api_key=os.getenv("GEMINI_API_KEY")
        )

        self.prompt = ChatPromptTemplate.from_template("""
You are an expert insurance fraud analyst.

Claim Details:
{claim}

Fraud Score: {fraud_score}
Risk Level: {risk_level}

Explain briefly:
1. Why this claim is risky or safe
2. Key factors influencing decision

Keep it concise (2-3 lines).
""")

    # -------------------------------
    # SUPPORT DICT + OBJECT INPUT
    # -------------------------------
    def _get(self, claim, field):
        if isinstance(claim, dict):
            return claim.get(field)
        return getattr(claim, field)

    # -------------------------------------------------
    # MAIN FUNCTION (ORCHESTRATOR SAFE)
    # -------------------------------------------------
    def evaluate_claim(self, claim):

        # Extract features
        total_claim_amount = self._get(claim, "total_claim_amount")
        insured_age = self._get(claim, "insured_age")
        policy_annual_premium = self._get(claim, "policy_annual_premium")
        incident_severity = self._get(claim, "incident_severity")
        policy_duration_years = self._get(claim, "policy_duration_years")
        previous_claims_count = self._get(claim, "previous_claims_count")
        hospital_risk_score = self._get(claim, "hospital_risk_score")
        is_emergency = self._get(claim, "is_emergency")

        features = np.array([[

            total_claim_amount,
            insured_age,
            policy_annual_premium,
            incident_severity,
            policy_duration_years,
            previous_claims_count,
            hospital_risk_score,
            is_emergency

        ]])

        if self.scaler is not None:
            features = self.scaler.transform(features)

        fraud_probability = float(
            self.model.predict_proba(features)[0][1]
        )

        # -------------------------------
        # DECISION LOGIC (UNCHANGED)
        # -------------------------------
        if fraud_probability >= 0.90:
            decision = "REJECT"
            risk_level = "HIGH"

        elif fraud_probability >= 0.65:
            decision = "REVIEW"
            risk_level = "MEDIUM"

        else:
            decision = "APPROVE"
            risk_level = "LOW"

        # -------------------------------
        # GEMINI LLM REASONING
        # -------------------------------
        try:
            llm_input = self.prompt.format(
                claim=str(claim),
                fraud_score=fraud_probability,
                risk_level=risk_level
            )

            response = self.llm.invoke(llm_input)
            reasoning = response.content
            print("dev decision:" , decision)

        except Exception as e:
            reasoning = f"LLM unavailable: {str(e)}"

        # -------------------------------
        # RETURN (SAFE FOR ORCHESTRATOR)
        # -------------------------------
        return {
            "decision": decision,
            "fraud_score": fraud_probability,
            "risk_level": risk_level,
            "reasoning": reasoning  # extra field (safe)
        }


# -------------------------------------------------
# TEST
# -------------------------------------------------
if __name__ == "__main__":

    class DummyClaim:
        def __init__(self):
            self.total_claim_amount = 110000
            self.insured_age = 37
            self.policy_annual_premium = 15000
            self.incident_severity = 3
            self.policy_duration_years = 2
            self.previous_claims_count = 2
            self.hospital_risk_score = 0.7
            self.is_emergency = 1

    agent = DevAgent()
    claim = DummyClaim()

    result = agent.evaluate_claim(claim)
    print("\nRESULT:\n", result)