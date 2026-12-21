from typing import TypedDict


class AgentState(TypedDict, total=False):
    file_path: str          # input
    contract_id: str        # set by ingest_contract
    finding_ids: list[str]  # set by analyze_clauses
    decisions: list[dict]   # set by human_review (the human's answers)