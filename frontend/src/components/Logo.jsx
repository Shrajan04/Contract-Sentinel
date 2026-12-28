// Shield with lines of contract text; one line is highlighted (the flagged clause) with a check.
export default function Logo({ size = 34 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 34" role="img" aria-label="Contract Sentinel logo">
      <path d="M16 1.5 29 6.4V16c0 7.4-5.4 13.2-13 16.5C8.4 29.2 3 23.4 3 16V6.4Z"
        fill="#0a1c14" stroke="#8fd3a6" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M9.5 11h13M9.5 16.5h13M9.5 22h7" stroke="#e8f0e8" strokeWidth="1.7" strokeLinecap="round" opacity=".55" />
      <path d="M9 16.5h14" stroke="#8fd3a6" strokeWidth="2.4" strokeLinecap="round" />
      <path d="m18.5 21.5 2.2 2.3 4-4.6" fill="none" stroke="#8fd3a6" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}