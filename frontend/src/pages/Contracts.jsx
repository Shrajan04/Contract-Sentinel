import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { Upload, Inbox, Trash2, RotateCcw } from "lucide-react";
import { api } from "../lib/api.js";
import { Button, Loading, ErrorBox } from "../components/ui.jsx";

const STATUS = {
  processing: ["Analysing", "bg-accent"],
  awaiting_review: ["Needs review", "bg-med"],
  completed: ["Completed", "bg-muted/50"],
  failed: ["Failed", "bg-high"],
};

export default function Contracts() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["contracts"],
    queryFn: api.listContracts,
    refetchInterval: (q) => (q.state.data?.some((c) => c.status === "processing") ? 3000 : false),
  });

  const del = useMutation({
    mutationFn: api.deleteContract,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["contracts"] }),
  });

  const retry = useMutation({
    mutationFn: api.retryContract,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["contracts"] }),
  });

  const waiting = data?.filter((c) => c.status === "awaiting_review").length ?? 0;

  return (
    <div className="max-w-[1000px] px-10 py-7">
      <div className="mb-3 flex items-center justify-between">
        <h1 className="font-disp text-[26px] font-medium tracking-tight">Contracts</h1>
        <Link to="/new"><Button variant="primary"><Upload size={16} />Upload</Button></Link>
      </div>

      {isLoading && <Loading />}
      {error && <ErrorBox error={error} onRetry={refetch} />}
      {del.error && <ErrorBox error={del.error} onRetry={() => del.reset()} />}

      {retry.error && <p className="mb-3 text-high">{retry.error.message}</p>}

      {data && data.length === 0 && (
        <div className="flex max-w-sm flex-col items-start gap-2 py-14">
          <Inbox size={20} className="text-muted" />
          <b>No contracts yet</b>
          <p className="text-muted">Upload a contract to check it against a policy.</p>
          <Link to="/new"><Button variant="primary">Upload a contract</Button></Link>
        </div>
      )}

      {data && data.length > 0 && (
        <>
          <p className="mb-7 max-w-[680px] font-disp text-[30px] leading-tight text-balance">
            {waiting > 0
              ? <><b className="font-medium text-accent">{waiting} contract{waiting > 1 ? "s" : ""}</b> {waiting > 1 ? "are" : "is"} waiting for your review.</>
              : "Nothing is waiting for your review."}
          </p>
          <div className="grid grid-cols-[minmax(0,1fr)_160px_130px_36px] gap-4 px-1 pb-2 text-xs text-muted">
            <span>Name</span><span>Uploaded</span><span>Status</span><span />
          </div>
          <div className="border-t border-rule">
            {data.map((c) => {
              const [label, dot] = STATUS[c.status] ?? [c.status, "bg-muted"];
              const open = c.status === "awaiting_review" || c.status === "completed";
              return (
                <div key={c.id} className="border-b border-rule">
                <div
                  className="grid w-full grid-cols-[minmax(0,1fr)_160px_130px_36px] items-center gap-4 px-1 py-3 transition-colors hover:bg-sunk">
                  <button disabled={!open} onClick={() => nav(`/review/${c.id}`)}
                    className="col-span-3 grid grid-cols-subgrid items-center gap-4 text-left disabled:cursor-default">
                    <span className="truncate font-medium">{c.filename}</span>
                    <span className="text-[13px] text-muted">{c.uploaded_at ? new Date(c.uploaded_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : ""}</span>
                    <span className="flex items-center gap-2"><i className={`h-[7px] w-[7px] rounded-full ${dot}`} />{label}</span>
                  </button>
                  <button title="Delete" aria-label="Delete contract"
                    disabled={del.isPending}
                    onClick={() => { if (confirm("Delete this contract? This cannot be undone.")) del.mutate(c.id); }}
                    className="flex h-8 w-8 items-center justify-center rounded text-muted hover:bg-sunk hover:text-high">
                    <Trash2 size={16} />
                  </button>
                </div>
                {c.status === "failed" && (
                  <div className="flex items-start gap-3 px-1 pb-3">
                    <details className="min-w-0 flex-1 text-[13px] text-muted">
                      <summary className="cursor-pointer truncate">{c.error?.trim().split("\n").pop()}</summary>
                      <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap rounded bg-sunk p-3 text-xs">{c.error}</pre>
                    </details>
                    <Button disabled={retry.isPending} onClick={() => retry.mutate(c.id)}><RotateCcw size={14} />Retry</Button>
                  </div>
                )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}