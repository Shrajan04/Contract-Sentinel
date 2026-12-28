import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Upload, AlertCircle, Loader2 } from "lucide-react";
import { api } from "../lib/api.js";
import { Button, PageTitle } from "../components/ui.jsx";

const OK = /\.(pdf|docx|txt)$/i;

export default function NewAnalysis() {
  const input = useRef();
  const [file, setFile] = useState(null);
  const [problem, setProblem] = useState("");
  const nav = useNavigate();
  const qc = useQueryClient();
  const [policyId, setPolicyId] = useState("");
  const policies = useQuery({ queryKey: ["policies"], queryFn: api.listPolicies });

  const start = useMutation({
    mutationFn: () => api.uploadContract(file, policyId),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["contracts"] }); nav("/contracts"); },
  });

  function pick(f) {
    if (!f) return;
    if (!OK.test(f.name)) { setFile(null); return setProblem(`${f.name} is not supported. Use a PDF, DOCX or TXT file.`); }
    if (f.size > 25 * 1048576) { setFile(null); return setProblem("That file is over 25 MB."); }
    setProblem(""); setFile(f);
  }

  return (
    <div className="max-w-[560px] px-10 py-7">
      <PageTitle>New analysis</PageTitle>
      <input ref={input} type="file" accept=".pdf,.docx,.txt" hidden onChange={(e) => pick(e.target.files[0])} />
      <button type="button" onClick={() => input.current.click()}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files[0]); }}
        className="grid w-full justify-items-start gap-1.5 rounded-lg bg-sunk px-5 py-7 text-left transition-colors hover:bg-rule">
        <Upload size={20} />
        <b>{file ? file.name : "Choose a contract"}</b>
        <span className="text-muted">{file ? `${(file.size / 1024).toFixed(0)} KB` : "PDF, DOCX or TXT. Or drop it here."}</span>
      </button>

      {problem && <p className="mt-3 flex items-center gap-1.5 text-high"><AlertCircle size={16} />{problem}</p>}
      {start.error && <p className="mt-3 flex items-center gap-1.5 text-high"><AlertCircle size={16} />{start.error.message}</p>}

      <label className="mt-4 block">
        <span className="mb-1 block text-[13px] text-muted">Check against</span>
        <select value={policyId} onChange={(e) => setPolicyId(e.target.value)}
          className="w-full rounded-md bg-sunk px-3 py-2">
          <option value="">All uploaded policies</option>
          {policies.data?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.clause_count} clauses)</option>)}
        </select>
      </label>
      {policies.error && <p className="mt-2 text-high">Could not load policies: {policies.error.message}</p>}
      <div className="mt-5">
        <Button variant="primary" disabled={!file || start.isPending} onClick={() => start.mutate()}>
          {start.isPending && <Loader2 size={16} className="animate-spin" />}Start analysis
        </Button>
      </div>
    </div>
  );
}