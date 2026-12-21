from langgraph.graph import END, START, StateGraph

from app.agent.nodes import analyze_clauses, finalize, human_review, ingest_contract
from app.agent.state import AgentState


def build_graph(checkpointer):
    g = StateGraph(AgentState)
    g.add_node("ingest_contract", ingest_contract)
    g.add_node("analyze_clauses", analyze_clauses)
    g.add_node("human_review", human_review)
    g.add_node("finalize", finalize)

    g.add_edge(START, "ingest_contract")
    g.add_edge("ingest_contract", "analyze_clauses")
    g.add_edge("analyze_clauses", "human_review")
    g.add_edge("human_review", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)