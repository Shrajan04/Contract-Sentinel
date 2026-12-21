import sys
import uuid

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from app.agent.graph import build_graph
from app.config import settings

# LangGraph's saver wants a plain libpq URL, without SQLAlchemy's "+psycopg"
PG_URL = settings.database_url.replace("+psycopg", "")

with PostgresSaver.from_conn_string(PG_URL) as checkpointer:
    checkpointer.setup()  # creates LangGraph's own tables the first time
    graph = build_graph(checkpointer)

    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = graph.invoke({"file_path": sys.argv[1]}, config)

    interrupts = result.get("__interrupt__")
    if not interrupts:
        print("No violations found.")
        sys.exit(0)

    findings = interrupts[0].value["findings"]
    decisions = []
    for i, f in enumerate(findings, 1):
        print(f"\n--- Finding {i}/{len(findings)}  [{f['severity'].upper()}] ---")
        print("CLAUSE:  ", f["clause"].replace("\n", " ")[:300])
        print("ISSUE:   ", f["issue"])
        print("REDLINE: ", f["suggested_redline"])
        choice = input("[a]pprove / [e]dit / [r]eject: ").strip().lower()
        d = {"finding_id": f["finding_id"], "reviewer": "cli-user"}
        if choice == "a":
            d["action"] = "approve"
        elif choice == "e":
            d["action"] = "edit"
            d["final_redline"] = input("Your redline: ")
        else:
            d["action"] = "reject"
        decisions.append(d)

    graph.invoke(Command(resume=decisions), config)
    print("\nDone. Decisions saved.")