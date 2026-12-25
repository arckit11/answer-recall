import type { ReactNode } from "react";

/** A wide table scrolls inside itself, and can be reached with the keyboard to do so. */
export function Scroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label={label}>
      {children}
    </div>
  );
}
