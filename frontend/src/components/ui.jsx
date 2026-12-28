import { Loader2, AlertCircle } from "lucide-react";

export const SEV = { critical: "Critical", high: "High", medium: "Medium", low: "Low" };
export const sevColor = { critical: "text-crit", high: "text-high", medium: "text-med", low: "text-muted" };
export const sevDot = { critical: "bg-crit", high: "bg-high", medium: "bg-med", low: "bg-muted" };

export function Button({ variant = "plain", className = "", ...p }) {
  const base = "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors disabled:opacity-45 disabled:cursor-not-allowed";
  const look = variant === "primary"
    ? "bg-accent text-accent-ink hover:opacity-90"
    : "bg-sunk hover:bg-rule";
  return <button className={`${base} ${look} ${className}`} {...p} />;
}

export function PageTitle({ children, right }) {
  return (
    <div className="mb-5 flex items-center justify-between gap-3">
      <h1 className="font-disp text-[26px] font-medium tracking-tight">{children}</h1>
      {right}
    </div>
  );
}

export function Loading({ label = "Loading" }) {
  return <div className="flex items-center gap-2 py-10 text-muted"><Loader2 size={16} className="animate-spin" />{label}</div>;
}

export function ErrorBox({ error, onRetry }) {
  return (
    <div className="flex max-w-md flex-col items-start gap-2 py-10">
      <AlertCircle size={20} className="text-muted" />
      <b>Something went wrong</b>
      <p className="text-muted">{error?.message ?? "The server did not respond. Check that the backend is running on port 8000."}</p>
      {onRetry && <Button onClick={onRetry}>Try again</Button>}
    </div>
  );
}