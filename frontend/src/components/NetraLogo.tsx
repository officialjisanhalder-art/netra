export function NetraLogo({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 64 64"
      fill="none"
      aria-label="NETRA emblem"
    >
      <rect width="64" height="64" rx="14" fill="#0F2744" />
      <path
        d="M10 32C15.5 22 23 17.5 32 17.5C41 17.5 48.5 22 54 32C48.5 42 41 46.5 32 46.5C23 46.5 15.5 42 10 32Z"
        stroke="#FBF8F1"
        strokeWidth="3.2"
        strokeLinejoin="round"
      />
      <circle cx="32" cy="32" r="9" stroke="#C8922D" strokeWidth="3" />
      <circle cx="32" cy="32" r="3.6" fill="#FBF8F1" />
    </svg>
  );
}
