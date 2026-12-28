import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Upload, Trash2, Loader2 } from "lucide-react";
import { api } from "../lib/api.js";
import { Button, Loading, ErrorBox, PageTitle } from "../components/ui.jsx";

function Clauses({ id }) {
  const { data, isLoading, error } = useQuery({ queryKey: ["policy", id], queryFn: () => api.getPolicy(id) });
  if (isLoading) return <Loading />;
  if (error) return <p className="mb-3 ml-8 text-high">{error.message}</p>;
  return (
    <ul className="mb-3 ml-8 space-y-1 text-muted">
      {data.clauses.map((c) => (
        <li key={c.id}>
          <details>
            <summary className="cursor-pointer">{c.heading ?? c.text.slice(0, 80)}</summary>
            <p className="mb-2 mt-1 whitespace-pre-line font-serif text-[14px] text-ink">{c.text}</p>
          </details>
        </li>
      ))}
    </ul>
  );
}

export default function Policies() {
  const qc = useQueryClient();
  const input = useRef();
  const [open, setOpen] = useState(null);
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["policies"], queryFn: api.listPolicies });

  const upload = useMutation({
    mutationFn: (file) => api.uploadPolicy(file, file.name.replace(/\.[^.]+$/, "")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["policies"] }),
  });
  const remove = useMutation({
    mutationFn: async (p) => {
      try {
        await api.deletePolicy(p.id);
      } catch (e) {
        // 409: findings reference this policy, so ask a second time
        if (e.status !== 409) throw e;
        if (confirm(`${e.message} Delete anyway?`)) await api.deletePolicy(p.id, true);
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["policies"] }),
  });

  return (
    <div className="max-w-[900px] px-10 py-7">
      <PageTitle right={
        <>
          <input ref={input} type="file" accept=".pdf,.docx,.txt" hidden
            onChange={(e) => { if (e.target.files[0]) upload.mutate(e.target.files[0]); e.target.value = ""; }} />
          <Button onClick={() => input.current.click()} disabled={upload.isPending}>
            {upload.isPending ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />}Upload policy
          </Button>
        </>
      }>Policies</PageTitle>

      {upload.error && <p className="mb-3 text-high">{upload.error.message}</p>}
      {remove.error && <p className="mb-3 text-high">{remove.error.message}</p>}
      {isLoading && <Loading />}
      {error && <ErrorBox error={error} onRetry={refetch} />}

      <div className="border-t border-rule">
        {data?.map((p) => (
          <div key={p.id} className="border-b border-rule">
            <div className="grid grid-cols-[16px_minmax(0,1fr)_auto_auto] items-center gap-3 py-3">
              <ChevronRight size={16} className={`transition-transform ${open === p.id ? "rotate-90" : ""}`} />
              <button className="text-left" onClick={() => setOpen(open === p.id ? null : p.id)}>
                <b>{p.name}</b>
              </button>
              <span className="text-muted">{p.clause_count} clauses</span>
              <button aria-label={`Delete ${p.name}`} className="rounded p-1.5 text-muted hover:bg-sunk hover:text-high"
                onClick={() => confirm(`Delete "${p.name}" and its vectors?`) && remove.mutate(p)}>
                <Trash2 size={16} />
              </button>
            </div>
            {open === p.id && <Clauses id={p.id} />}
          </div>
        ))}
      </div>
    </div>
  );
}