import { getReviewer } from "./reviewer.js";

const BASE = import.meta.env.VITE_API ?? "http://127.0.0.1:8000";

async function request(path, options) {
  const res = await fetch(BASE + path, options);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch {}
    const error = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    error.status = res.status;
    throw error;
  }
  return res.status === 204 ? null : res.json();
}

const form = (fields) => {
  const data = new FormData();
  Object.entries(fields).forEach(([k, v]) => v && data.append(k, v));
  return { method: "POST", body: data };
};

export const api = {
  listContracts: () => request("/contracts"),
  deleteContract: (id) => request(`/contracts/${id}`, { method: "DELETE" }),
  retryContract: (id) => request(`/contracts/${id}/retry`, { method: "POST" }),
  getContract: (id) => request(`/contracts/${id}`),
  uploadContract: (file, policy_id) => request("/contracts", form({ file, policy_id })),
  submitReview: (id, decisions) => request(`/contracts/${id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Reviewer": encodeURIComponent(getReviewer()) },
    body: JSON.stringify({ decisions }),
  }),
  getFindings: (id) => request(`/contracts/${id}/findings`),
  exportUrl: (id) => `${BASE}/contracts/${id}/export?format=docx`,
  getAudit: (id) => request(`/contracts/${id}/audit`),
  listPolicies: () => request("/policies"),
  getPolicy: (id) => request(`/policies/${id}`),
  uploadPolicy: (file, name) => request("/policies", form({ file, name })),
  deletePolicy: (id, force = false) => request(`/policies/${id}${force ? "?force=true" : ""}`, { method: "DELETE" }),
};
