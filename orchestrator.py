from claim_agents.dev_agent import DevAgent
from claim_agents.qa_agent import QAAgent
from claim_agents.qa_agent_llm import QAAgentLLM
from claim_agents.human_agent import HumanAgent
from claim_agents.audit_agent import AuditAgent
import inspect


class Orchestrator:

    print("DevAgent loaded from:", inspect.getfile(DevAgent))

    def __init__(self):

        self.dev_agent = DevAgent()

        self.rule_qa = QAAgent()
        print("QAAgent loaded")

        self.llm_qa = QAAgentLLM()
        print("QA_LLM_Agent loaded")

        self.human_agent = HumanAgent()
        print("HumanAgent loaded")

        self.audit_agent = AuditAgent()
        print("AuditAgent loaded")

    # ====================================================
    # MAIN AI PIPELINE
    # ====================================================
    def process_claim(self, claim):

        # -----------------------------------
        # 1) Dev Agent (Fraud Detection ML)
        # -----------------------------------
        dev_result = self.dev_agent.evaluate_claim(claim)

        dev_decision = dev_result.get("decision", "APPROVED")
        fraud_score = dev_result.get("fraud_score", 0)
        risk_level = dev_result.get("risk_level", "LOW")

        print("DevAgent Decision:", dev_decision)
        print("Fraud Score:", fraud_score)
        print("Risk Level:", risk_level)

        # -----------------------------------
        # 2) ROUTING LOGIC
        # -----------------------------------

        # HIGH RISK → HUMAN AGENT
        if risk_level == "HIGH" or dev_decision == "REVIEW":

            print("Routing to HUMAN_AGENT")

            qa_result = {
                "status": "PENDING_HUMAN_REVIEW",
                "risk_level": "HIGH",
                "needs_human_approval": True,
                "reasoning": "High fraud risk detected"
            }
     
            decision_agent = "HUMAN_AGENT"
            human_result = self.human_agent.review(claim, dev_result, qa_result)
            #return human_result   # Code changed to continue the process
            qa_result = human_result

        # MEDIUM RISK → LLM QA
        elif risk_level in ["MEDIUM", "HIGH"] or dev_decision == "REJECTED":
        #elif dev_decision == "APPROVE":

            print("Routing to QA_LLM_AGENT")

            qa_result = self.llm_qa.validate(claim, dev_result)
            decision_agent = "QA_LLM_AGENT"

        # LOW RISK → RULE QA
        else:

            print("Routing to RULE_QA_AGENT")

            qa_result = self.rule_qa.validate(claim, dev_result)
            decision_agent = "RULE_QA_AGENT"

        # -----------------------------------
        # 3) Normalize QA Output
        # -----------------------------------

        qa_result.setdefault("status", "APPROVED")
        qa_result.setdefault("needs_human_approval", False)
        qa_result.setdefault("risk_level", risk_level)
        qa_result.setdefault("reasoning", "")

        qa_status = qa_result["status"]
        needs_human_flag = qa_result["needs_human_approval"]
        qa_reasoning = qa_result["reasoning"]

        # -----------------------------------
        # 4) FINAL DECISION ENGINE
        # -----------------------------------
        qa_status = qa_result["status"]
        needs_human_flag = qa_result["needs_human_approval"]
        qa_reasoning = qa_result.get("reject_reason") or qa_result.get("reasoning", "")

        if qa_status == "REJECTED":
            final_status = "REJECTED"
            reject_reason = qa_reasoning

        elif qa_status == "APPROVED_WITH_INVESTIGATION":
            final_status = "APPROVED_WITH_INVESTIGATION"
            reject_reason = qa_reasoning

        elif needs_human_flag:
            final_status = "PENDING_HUMAN_REVIEW"
            reject_reason = qa_reasoning

        else:
            final_status = "APPROVED"
            reject_reason = None

        # -----------------------------------
        # 5) AUDIT LOGGING
        # -----------------------------------

        self.audit_agent.log_decision(
            claim,
            dev_result,
            qa_result,
            final_status,
            decision_agent
        )

        # -----------------------------------
        # 6) FINAL RETURN
        # -----------------------------------

        return {
            "agent_used": decision_agent,
            "dev_result": dev_result,
            "qa_result": qa_result,
            "status": final_status,
            "risk_level": risk_level,
            "fraud_score": fraud_score,
            "reject_reason": reject_reason,
            "needs_human": final_status == "PENDING_HUMAN_REVIEW"
        }

    # ====================================================
    #  HUMAN REVIEW ENTRY POINT
    # ====================================================
    def process_human_review(self, claim, dev_result, qa_result):

        human_result = self.human_agent.review(
            claim,
            dev_result,
            qa_result
        )

        return human_result