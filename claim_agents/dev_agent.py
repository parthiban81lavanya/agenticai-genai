import joblib
import numpy as np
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
            temperature=0,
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

    # -------------------------------
    # MAIN FUNCTION
    # -------------------------------
    def evaluate_claim(self, claim):

        # Extract features
        features = np.array([[
            self._get(claim, "total_claim_amount"),
            self._get(claim, "insured_age"),
            self._get(claim, "policy_annual_premium"),
            self._get(claim, "incident_severity"),
            self._get(claim, "policy_duration_years"),
            self._get(claim, "previous_claims_count"),
            self._get(claim, "hospital_risk_score"),
            self._get(claim, "is_emergency")
        ]])

        if self.scaler is not None:
            features = self.scaler.transform(features)

        fraud_probability = float(
            self.model.predict_proba(features)[0][1]
        )

        # -------------------------------
        # DECISION LOGIC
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
        # GEMINI LLM REASONING (conditional)
        # -------------------------------
        reasoning = None

        if risk_level in ["MEDIUM", "HIGH"]:
            try:
                llm_input = self.prompt.format(
                    claim=str(claim),
                    fraud_score=fraud_probability,
                    risk_level=risk_level
                )

                # Print prompt for debugging
                print("\n--- LLM Prompt ---")
                print(llm_input)
                print("------------------\n")

                response = self.llm.invoke(llm_input)
                reasoning = response.content

                # Only print if LLM is triggered
                print(f"Risk Level: {risk_level}")
                print(f"Reasoning: {reasoning}")

            except Exception as e:
                reasoning = f"LLM unavailable: {str(e)}"
                print(f"Risk Level: {risk_level}")
                print(f"Reasoning: {reasoning}")

        # -------------------------------
        # RETURN
        # -------------------------------
        return {
            "decision": decision,
            "fraud_score": fraud_probability,
            "risk_level": risk_level,
            "reasoning": reasoning
        }


# -------------------------------
# TEST
# -------------------------------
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