import { cn } from "cn";

interface OwlMarkProps {
  className?: string;
}

/**
 * Custom geometric OWL's Nest emblem combining owl eyes/ears and a protective verification crest.
 */
export function OwlMark({ className }: OwlMarkProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={cn("size-5", className)}
    >
      <path
        d="M7 9.5L10.5 6L13.5 8.5H18.5L21.5 6L25 9.5V17.5C25 22.8 20.9 26.5 16 28C11.1 26.5 7 22.8 7 17.5V9.5Z"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <circle cx="12.5" cy="15" r="2.2" fill="currentColor" />
      <circle cx="19.5" cy="15" r="2.2" fill="currentColor" />
      <path
        d="M14.5 18.8L16 20.6L17.5 18.8"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
