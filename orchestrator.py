import inspect
from typing import TypedDict, Dict, Any

from langgraph.graph import StateGraph

# Import your agents
from claim_agents.dev_agent import DevAgent
from claim_agents.qa_agent import QAAgent
from claim_agents.qa_agent_llm import QAAgentLLM
from claim_agents.human_agent import HumanAgent
from claim_agents.audit_agent import AuditAgent


# ====================================================
# GRAPH STATE
# ====================================================
class ClaimState(TypedDict):
    claim: Dict[str, Any]

    dev_result: Dict[str, Any]
    qa_result: Dict[str, Any]

    decision_agent: str
    final_status: str
    risk_level: str
    fraud_score: float
    reject_reason: str

    call_qa_llm: bool   #  FLAG


# ====================================================
# ORCHESTRATOR
# ====================================================
class Orchestrator:

    print("DevAgent loaded from:", inspect.getfile(DevAgent))

    def __init__(self):
        self.dev_agent = DevAgent()
        self.rule_qa = QAAgent()
        print("QA_Agent_loaded")

        self.llm_qa = QAAgentLLM()
        print("QA_LLM_Agent_loaded")

        self.human_agent = HumanAgent()
        print("Human_Agent_loaded")

        self.audit_agent = AuditAgent()
        print("Audit_Agent_loaded")

        self.app = self._build_graph()

    # ====================================================
    # NODE 1 → DEV (SET FLAG HERE )
    # ====================================================
    def dev_node(self, state: ClaimState):

        dev_result = self.dev_agent.evaluate_claim(state["claim"])

        risk = dev_result.get("risk_level", "LOW")
        decision = dev_result.get("decision")

        # FLAG SET HERE (PERSISTS)
        call_qa_llm = (risk == "MEDIUM" or decision == "REVIEW")

        print(f"[DEV NODE] Risk={risk}, Decision={decision}, call_qa_llm={call_qa_llm}")

        return {
            "dev_result": dev_result,
            "risk_level": risk,
            "fraud_score": dev_result.get("fraud_score", 0),
            "call_qa_llm": call_qa_llm   # IMPORTANT
        }

    # ====================================================
    # ROUTER (ONLY ROUTING )
    # ====================================================
    def route_after_dev(self, state: ClaimState):

        risk = state["risk_level"]
        decision = state["dev_result"].get("decision")

        if risk == "HIGH" or decision == "REJECT":
            route = "human"

        elif risk == "MEDIUM" or decision == "REVIEW":
            route = "llm_qa"

        else:
            route = "rule_qa"

        print(f"[ROUTER] Risk={risk}, Decision={decision}, Route={route}")

        return route   # ONLY RETURN STRING

    # ====================================================
    # NODE 2A → HUMAN
    # ====================================================
    def human_node(self, state: ClaimState):

        qa_result = {
            "status": "PENDING_HUMAN_REVIEW",
            "risk_level": "HIGH",
            "needs_human_approval": True,
            "reasoning": "High fraud risk detected"
        }

        result = self.human_agent.review(
            state["claim"],
            state["dev_result"],
            qa_result
        )

        return {
            "qa_result": result,
            "decision_agent": "HUMAN_AGENT"
        }

    # ====================================================
    # NODE 2B → LLM QA (READ FLAG )
    # ====================================================
    def llm_node(self, state: ClaimState):

        call_flag = state.get("call_qa_llm", False)

        print(f"[LLM NODE] call_qa_llm = {call_flag}")

        qa_result = self.llm_qa.validate(
            state["claim"],
            state["dev_result"],
            call_flag   #  PASS FLAG
        )

        return {
            "qa_result": qa_result,
            "decision_agent": "QA_LLM_AGENT"
        }

    # ====================================================
    # NODE 2C → RULE QA
    # ====================================================
    def rule_node(self, state: ClaimState):

        qa_result = self.rule_qa.validate(
            state["claim"],
            state["dev_result"]
        )

        return {
            "qa_result": qa_result,
            "decision_agent": "RULE_QA_AGENT"
        }

    # ====================================================
    # NODE 3 → FINAL
    # ====================================================
    def final_node(self, state: ClaimState):

        qa = state["qa_result"]

        qa.setdefault("status", "APPROVED")
        qa.setdefault("needs_human_approval", False)
        qa.setdefault("reasoning", "")

        status = qa["status"]
        needs_human = qa["needs_human_approval"]
        reasoning = qa.get("reject_reason") or qa.get("reasoning", "")

        if status == "REJECTED":
            final_status = "REJECTED"

        elif status == "APPROVED_WITH_INVESTIGATION":
            final_status = "APPROVED_WITH_INVESTIGATION"

        elif needs_human:
            final_status = "PENDING"

        else:
            final_status = "APPROVED"

        return {
            "final_status": final_status,
            "reject_reason": reasoning
        }

    # ====================================================
    # NODE 4 → AUDIT
    # ====================================================
    def audit_node(self, state: ClaimState):

        self.audit_agent.log_decision(
            state["claim"],
            state["dev_result"],
            state["qa_result"],
            state["final_status"],
            state["decision_agent"]
        )

        return state

    # ====================================================
    # BUILD GRAPH
    # ====================================================
    def _build_graph(self):

        graph = StateGraph(ClaimState)

        graph.add_node("dev", self.dev_node)
        graph.add_node("human", self.human_node)
        graph.add_node("llm_qa", self.llm_node)
        graph.add_node("rule_qa", self.rule_node)
        graph.add_node("final", self.final_node)
        graph.add_node("audit", self.audit_node)

        graph.set_entry_point("dev")

        graph.add_conditional_edges(
            "dev",
            self.route_after_dev,
            {
                "human": "human",
                "llm_qa": "llm_qa",
                "rule_qa": "rule_qa"
            }
        )

        graph.add_edge("human", "final")
        graph.add_edge("llm_qa", "final")
        graph.add_edge("rule_qa", "final")

        graph.add_edge("final", "audit")

        graph.set_finish_point("audit")

        return graph.compile()

    # ====================================================
    # PUBLIC METHOD
    # ====================================================
    def process_claim(self, claim: Dict):

        result = self.app.invoke({
            "claim": claim
        })

        return {
            "agent_used": result["decision_agent"],
            "dev_result": result["dev_result"],
            "qa_result": result["qa_result"],
            "status": result["final_status"],
            "risk_level": result["risk_level"],
            "fraud_score": result["fraud_score"],
            "reject_reason": result["reject_reason"],
            "needs_human": result["final_status"] == "PENDING"
        }