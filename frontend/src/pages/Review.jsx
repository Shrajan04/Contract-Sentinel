import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { diffWords } from "diff";
import { Check, X, Pencil, ShieldCheck, Loader2, ArrowLeft, SkipForward } from "lucide-react";
import { api } from "../lib/api.js";
import { normalizeClauses, SEVERITIES } from "../lib/normalize.js";
import { askReviewer, getReviewer } from "../lib/reviewer.js";
import { Button, Loading, ErrorBox, SEV, sevColor, sevDot } from "../components/ui.jsx";
import AuditView from "../components/AuditView.jsx";

// One side of a tracked change: the original shows removals, the new text shows additions.
function Side({ from, to, side }) {
  return (
    <p className="whitespace-pre-line rounded-md bg-sunk px-3.5 py-3 font-serif text-[15px] leading-[1.75]">
      {diffWords(from, to).map((p, i) => {
        if (p.added) return side === "new" ? <ins key={i}>{p.value}</ins> : null;
        if (p.removed) return side === "old" ? <del key={i}>{p.value}</del> : null;
        return <span key={i}>{p.value}</span>;
      })}
    </p>
  );
}

const Label = ({ children }) => <h3 className="mb-1.5 text-xs font-medium tracking-wide text-muted">{children}</h3>;

export default function Review() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [selId, setSelId] = useState(null);
  const [filter, setFilter] = useState("all");
  const [decisions, setDecisions] = useState({});   // findingId -> { action, edited_text }
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["contract", id],
    queryFn: () => api.getContract(id),
    refetchInterval: (q) => (q.state.data?.status === "processing" ? 2000 : false),
  });

  const clauses = useMemo(() => normalizeClauses(data?.review_payload), [data]);
  const visible = filter === "all" ? clauses : clauses.filter((c) => c.severity === filter);
  const cur = visible.find((c) => c.id === selId) ?? visible[0];
  const index = visible.indexOf(cur);

  const submit = useMutation({
    mutationFn: () =>
      api.submitReview(id, clauses.map((c) => ({
        clause_id: c.id,
        action: decisions[c.id].action,
        edited_text: decisions[c.id].edited_text ?? null,
      }))),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["contract", id] }); qc.invalidateQueries({ queryKey: ["contracts"] }); },
  });
  const onSubmit = () => { if (getReviewer() || askReviewer()) submit.mutate(); };

  const select = (c) => { if (c) { setSelId(c.id); setEditing(false); } };
  const move = (step) => select(visible[Math.max(0, Math.min(index + step, visible.length - 1))]);

  // next finding without a decision, wrapping around; drops the filter if nothing is left in it
  const nextUndecided = (done = decisions) => {
    const after = (list) => {
      const at = list.findIndex((c) => c.id === cur?.id);
      return [...list.slice(at + 1), ...list.slice(0, at + 1)].find((c) => !done[c.id]);
    };
    const found = after(visible);
    if (found) return select(found);
    const other = after(clauses);
    if (other) { setFilter("all"); select(other); }
  };

  const decide = (action, edited_text) => {
    if (!cur) return;
    setDecisions({ ...decisions, [cur.id]: { action, edited_text } });
    setEditing(false);
    setSelId(visible[Math.min(index + 1, visible.length - 1)].id);
  };
  // Blocked findings have no suggestion, so editing starts from the original clause.
  const startEdit = () => { if (cur) { setDraft(decisions[cur.id]?.edited_text || cur.suggested || cur.contract); setEditing(true); } };

  // Keyboard: J/K move, N next undecided, A approve, E edit, R reject. Ignored while typing.
  useEffect(() => {
    const onKey = (e) => {
      if (data?.status !== "awaiting_review") return;
      if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
      const k = e.key.toLowerCase();
      if (k === "j") move(1);
      else if (k === "k") move(-1);
      else if (k === "n") nextUndecided();
      else if (k === "a") decide("approve");
      else if (k === "r") decide("reject");
      else if (k === "e") { e.preventDefault(); startEdit(); }
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });

  if (isLoading) return <div className="px-10"><Loading /></div>;
  if (error) return <div className="px-10"><ErrorBox error={error} onRetry={refetch} /></div>;

  if (data.status === "processing")
    return <div className="px-10 py-7"><Loading label="Working on the contract. This page updates by itself." /></div>;
  if (data.status === "failed")
    return <div className="px-10 py-7"><ErrorBox error={{ message: data.error }} /></div>;
  if (data.status === "completed") return <AuditView id={id} />;

  const decidedCount = clauses.filter((c) => decisions[c.id]).length;
  const all = clauses.length > 0 && decidedCount === clauses.length;

  if (!clauses.length)
    return (
      <div className="px-10 py-7">
        <p className="mb-2 font-medium">No flagged clauses were recognised.</p>
        <pre className="max-h-96 overflow-auto rounded bg-sunk p-3 text-xs">{JSON.stringify(data.review_payload, null, 2)}</pre>
      </div>
    );

  return (
    <div className="grid h-full grid-cols-[290px_minmax(0,1fr)] max-md:grid-cols-1">
      <aside className="overflow-auto bg-sunk py-6 pl-5 pr-2">
        <Link to="/contracts" className="mb-3 flex items-center gap-1.5 px-2.5 text-[13px] text-muted hover:text-ink"><ArrowLeft size={14} />Contracts</Link>
        <h2 className="px-2.5 font-disp text-[17px] font-medium">{clauses.length} findings</h2>
        <p className="px-2.5 text-xs text-muted">{decidedCount} of {clauses.length} decided</p>
        <div role="progressbar" aria-valuenow={decidedCount} aria-valuemin={0} aria-valuemax={clauses.length}
          className="mx-2.5 mb-3 mt-2 h-[6px] overflow-hidden rounded bg-rule">
          <i className="block h-full bg-accent transition-[width] duration-200" style={{ width: `${(decidedCount / clauses.length) * 100}%` }} />
        </div>
        <select aria-label="Filter by severity" value={filter} onChange={(e) => { setFilter(e.target.value); setEditing(false); }}
          className="mx-2.5 mb-3 rounded-md bg-bg px-2 py-1 text-[13px]">
          <option value="all">All severities</option>
          {SEVERITIES.map((s) => <option key={s} value={s}>{SEV[s]} ({clauses.filter((c) => c.severity === s).length})</option>)}
        </select>
        {visible.map((c) => (
          <button key={c.id} onClick={() => select(c)}
            className={`grid w-full grid-cols-[8px_1fr_auto] items-baseline gap-2.5 rounded-md px-2.5 py-2.5 text-left transition-colors hover:bg-rule ${c === cur ? "bg-bg" : ""}`}>
            <i className={`h-2 w-2 self-center rounded-sm ${sevDot[c.severity]}`} />
            <span>{c.heading}</span>
            <span className="text-xs text-muted">{decisions[c.id] && <Check size={14} />}</span>
          </button>
        ))}
      </aside>

      <section className="relative flex flex-col overflow-auto">
        <div className="max-w-[980px] flex-1 px-12 py-7">
          {!cur ? <p className="text-muted">No findings with this severity.</p> : (
            <>
              <div className="flex items-center gap-3 text-[13px] text-muted">
                <span className={`font-medium ${sevColor[cur.severity]}`}>{SEV[cur.severity]}</span>
                <span>{index + 1} of {visible.length}</span>
              </div>
              <h2 className="mb-5 mt-1 font-disp text-[26px] font-medium">{cur.heading}</h2>

              <div className="grid grid-cols-2 gap-6 max-md:grid-cols-1">
                <div>
                  <Label>Original</Label>
                  <Side from={cur.contract} to={cur.suggested || cur.contract} side="old" />
                </div>
                <div>
                  <Label>{editing ? "Your wording" : "Suggested"}</Label>
                  {editing ? (
                    <textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={8} autoFocus
                      className="w-full rounded-md bg-sunk px-3.5 py-3 font-serif text-[15px] leading-[1.75]" />
                  ) : cur.suggested ? (
                    <Side from={cur.contract} to={cur.suggested} side="new" />
                  ) : (
                    <p className="text-muted">No automatic suggestion. Check this clause by hand.</p>
                  )}
                </div>
              </div>

              {cur.issue && (
                <div className="mt-6">
                  <Label>Finding</Label>
                  <p>{cur.issue}</p>
                  {cur.policy && !cur.issue.startsWith("[LOW CONFIDENCE]") && (
                    <p className="mt-1.5 flex items-center gap-2 text-[13px] text-muted"><ShieldCheck size={16} className="text-accent" />Policy quote checked by the grounding guardrail.</p>
                  )}
                </div>
              )}

              <div className="mt-6">
                <Label>{cur.policyRef || "Policy"}</Label>
                <p className="whitespace-pre-line font-serif text-[15px] leading-[1.65]">{cur.policy || "No policy clause was matched to this finding."}</p>
              </div>
            </>
          )}
        </div>

        <div className="sticky bottom-0 flex flex-wrap items-center gap-2 bg-bg px-12 py-3 shadow-[0_-1px_0_var(--rule)]">
          {editing ? (
            <>
              <Button variant="primary" disabled={!draft.trim()} onClick={() => decide("edit", draft)}><Check size={16} />Save edit</Button>
              <Button onClick={() => setEditing(false)}>Cancel</Button>
            </>
          ) : (
            <>
              <Button variant="primary" disabled={!cur} onClick={() => decide("approve")}><Check size={16} />Approve <kbd className="text-[11px] opacity-60">A</kbd></Button>
              <Button disabled={!cur} onClick={startEdit}><Pencil size={16} />Edit <kbd className="text-[11px] opacity-60">E</kbd></Button>
              <Button disabled={!cur} onClick={() => decide("reject")}><X size={16} />Reject <kbd className="text-[11px] opacity-60">R</kbd></Button>
              <Button disabled={all} onClick={() => nextUndecided()}><SkipForward size={16} />Next undecided <kbd className="text-[11px] opacity-60">N</kbd></Button>
            </>
          )}
          {cur && decisions[cur.id] && <span className="flex items-center gap-1.5 font-medium text-accent"><Check size={16} />{decisions[cur.id].action}</span>}
          <span className="flex-1" />
          {submit.error && <span className="text-high">{submit.error.message}</span>}
          <Button variant={all ? "primary" : "plain"} disabled={!all || submit.isPending} onClick={onSubmit}>
            {submit.isPending && <Loader2 size={16} className="animate-spin" />}Submit review
          </Button>
        </div>
      </section>
    </div>
  );
}
