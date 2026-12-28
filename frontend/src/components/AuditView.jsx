import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowLeft, Download } from "lucide-react";
import { api } from "../lib/api.js";
import { Button, Loading, ErrorBox, SEV, sevColor } from "./ui.jsx";

const when = (t) => (t ? new Date(t).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "");

export default function AuditView({ id }) {
  const [tab, setTab] = useState("audit");
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["findings", id], queryFn: () => api.getFindings(id) });

  if (isLoading) return <div className="px-10"><Loading /></div>;
  if (error) return <div className="px-10"><ErrorBox error={error} onRetry={refetch} /></div>;

  const headings = Object.fromEntries(data.findings.map((f) => [f.id, f.heading]));
  const tabClass = (t) => `rounded-md px-3 py-1.5 font-medium ${tab === t ? "bg-sunk" : "text-muted hover:text-ink"}`;

  return (
    <div className="max-w-[1100px] px-10 py-7">
      <Link to="/contracts" className="mb-3 flex items-center gap-1.5 text-[13px] text-muted hover:text-ink"><ArrowLeft size={14} />Contracts</Link>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-disp text-[26px] font-medium tracking-tight">{data.filename}</h1>
        <a href={api.exportUrl(id)}><Button variant="primary"><Download size={16} />Download redline</Button></a>
      </div>
      <div className="mb-5 flex gap-1">
        <button className={tabClass("audit")} onClick={() => setTab("audit")}>Audit</button>
        <button className={tabClass("findings")} onClick={() => setTab("findings")}>Findings ({data.findings.length})</button>
      </div>

      {tab === "audit" && (
        <ol className="border-l border-rule">
          {data.audit_log.map((a) => (
            <li key={a.id} className="relative pb-4 pl-5 before:absolute before:-left-1 before:top-1.5 before:h-2 before:w-2 before:rounded-full before:bg-accent">
              <p><b className="font-medium">{a.actor}</b> · {a.action}{headings[a.entity_id] ? ` · ${headings[a.entity_id]}` : ""}</p>
              <p className="text-xs text-muted">{when(a.created_at)}</p>
              {a.payload?.comment && <p className="text-[13px] text-muted">{a.payload.comment}</p>}
              {a.payload?.flags?.length > 0 && <p className="text-[13px] text-muted">{a.payload.flags.join("; ")}</p>}
            </li>
          ))}
        </ol>
      )}

      {tab === "findings" && (
        data.findings.length === 0 ? <p className="text-muted">No findings. Every clause met the policy.</p> : (
          <table className="w-full text-left align-top">
            <thead className="text-xs text-muted">
              <tr>{["Clause", "Severity", "Issue", "Decision", "Final wording", "Reviewer"].map((h) => <th key={h} className="py-2 pr-4 font-normal">{h}</th>)}</tr>
            </thead>
            <tbody>
              {data.findings.map((f) => (
                <tr key={f.id} className="border-t border-rule align-top">
                  <td className="py-3 pr-4 font-medium">{f.heading ?? `Clause ${f.position + 1}`}</td>
                  <td className={`py-3 pr-4 ${sevColor[f.severity]}`}>{SEV[f.severity]}</td>
                  <td className="py-3 pr-4">{f.issue}</td>
                  <td className="py-3 pr-4">{f.review_status}</td>
                  <td className="py-3 pr-4 font-serif text-[14px]">{f.final_redline ?? <span className="text-muted">Unchanged</span>}</td>
                  <td className="py-3 text-[13px] text-muted">{f.reviewer}<br />{when(f.reviewed_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      )}
    </div>
  );
}
