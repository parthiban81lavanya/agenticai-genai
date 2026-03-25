import os
import joblib
import numpy as np


class FraudModel:

    def __init__(self, model_path="ml/fraud_model.pkl"):

        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model not found at {model_path}")

        # LOAD PACKAGE
        self.package = joblib.load(model_path)

        #  Extract components
        self.model = self.package["model"]
        self.features = self.package.get("features", [])

        print(f" Fraud model loaded | version: {self.package.get('version')}")

#class FraudModel:

    # def __init__(
    #     self,
    #     model_path="ml/fraud_model.json",
    #     meta_path="ml/fraud_meta.pkl"
    # ):

    #     # -------------------------------
    #     # CHECK FILES
    #     # -------------------------------
    #     if not os.path.exists(model_path):
    #         raise FileNotFoundError(f"Model not found at {model_path}")

    #     if not os.path.exists(meta_path):
    #         raise FileNotFoundError(f"Metadata not found at {meta_path}")

    #     # -------------------------------
    #     # LOAD MODEL (SAFE WAY)
    #     # -------------------------------
    #     self.model = xgb.Booster()
    #     self.model.load_model(model_path)

    #     # -------------------------------
    #     # LOAD METADATA
    #     # -------------------------------
    #     meta = joblib.load(meta_path)

    #     self.features = meta.get("features", [])
    #     self.version = meta.get("version")

    #     print(f"Fraud model loaded | version: {self.version}")

    # ---------------------------------------
    # SAFE FIELD ACCESS
    # ---------------------------------------
    def _get(self, claim, field, default=0):
        if isinstance(claim, dict):
            return claim.get(field, default)
        return getattr(claim, field, default)

    # ---------------------------------------
    # FEATURE EXTRACTION (ORDER SAFE)
    # ---------------------------------------
    def _extract_features(self, claim):

        feature_map = {
            "total_claim_amount": float(self._get(claim, "total_claim_amount")),
            "insured_age": int(self._get(claim, "insured_age")),
            "policy_annual_premium": float(self._get(claim, "policy_annual_premium")),
            "incident_severity": self._get(claim, "incident_severity"),
            "policy_age_days": int(self._get(claim, "policy_age_days")),
            "previous_claims_count": int(self._get(claim, "previous_claims_count")),
            "hospital_risk_score": float(self._get(claim, "hospital_risk_score")),
            "is_emergency": int(self._get(claim, "is_emergency")),
        }

        # Handle severity
        severity_raw = feature_map["incident_severity"]
        if isinstance(severity_raw, str):
            severity_map = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
            feature_map["incident_severity"] = severity_map.get(severity_raw.upper(), 1)
        else:
            feature_map["incident_severity"] = int(severity_raw)

        #  Ensure correct feature order (CRITICAL)
        ordered_features = [feature_map[f] for f in self.features]

        return np.array([ordered_features])

    # ---------------------------------------
    # PREDICT
    # ---------------------------------------
    def predict(self, claim):

        try:
            X = self._extract_features(claim)

            prob = self.model.predict_proba(X)[0][1]

            print(" Fraud probability:", prob)

            return round(float(prob), 4)

        except Exception as e:
            print(" Prediction error:", str(e))
            return 0.0