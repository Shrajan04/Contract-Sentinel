// Turns whatever the backend puts in review_payload into one shape the UI uses.
const pick = (o, keys, fallback = "") => {
  for (const k of keys) if (o?.[k] != null && o[k] !== "") return o[k];
  return fallback;
};

export const SEVERITIES = ["critical", "high", "medium", "low"];

export function normalizeClauses(payload) {
  const first = Array.isArray(payload) ? payload[0] : payload;
  const list = Array.isArray(first)
    ? first
    : first?.clauses ?? first?.flagged ?? first?.flagged_clauses ?? first?.findings ?? first?.items ?? [];

  return list.map((c, i) => {
    const sev = String(pick(c, ["severity", "risk"], "medium")).toLowerCase();
    return {
      id: String(pick(c, ["finding_id", "clause_id", "id"], i)),
      heading: pick(c, ["heading", "title", "clause_heading", "clause_title"], `Clause ${i + 1}`),
      severity: SEVERITIES.includes(sev) ? sev : "medium",
      contract: pick(c, ["clause", "contract_text", "clause_text", "text", "contract_clause"]),
      policyRef: pick(c, ["policy_heading", "policy_clause", "policy_section"]),
      policy: pick(c, ["policy_text", "policy_quote", "policy_excerpt"]),
      issue: pick(c, ["issue", "explanation", "reason", "rationale"]),
      suggested: pick(c, ["suggested_redline", "suggestion", "redline", "suggested_text", "proposed_text"]),
      raw: c,
    };
  });
}
