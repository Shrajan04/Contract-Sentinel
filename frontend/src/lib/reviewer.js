const KEY = "cs-reviewer";

export const getReviewer = () => localStorage.getItem(KEY) ?? "";

// Asks for a name and stores it. Returns the current name ("" if none).
export function askReviewer() {
  const name = prompt("Your name (recorded in the audit trail):", getReviewer());
  if (name?.trim()) {
    localStorage.setItem(KEY, name.trim());
    dispatchEvent(new Event("cs-reviewer"));
  }
  return getReviewer();
}
