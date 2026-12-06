import { cn } from "@/lib/utils";

/**
 * Market Lens mark: a lens with a rising chart line. Theme-aware; the same
 * drawing (with fixed colours) is the favicon in app/icon.svg.
 */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-7", className)}>
      <rect width="32" height="32" rx="7" className="fill-primary" />
      <g fill="none" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="14" cy="14" r="7.5" strokeWidth="2.5" className="stroke-primary-foreground" />
        <path d="M19.5 19.5 25 25" strokeWidth="3" className="stroke-primary-foreground" />
        <path d="m9.5 16.5 3-3 2 1.5 3.5-4" strokeWidth="2" className="stroke-success" />
      </g>
    </svg>
  );
}
