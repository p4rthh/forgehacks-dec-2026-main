import type { ReactNode } from "react";

/** The colour a screen stands on. The text, lines and buttons on it follow (globals.css, "Grounds"). */
export type Ground = "cobalt" | "night" | "grey" | "paper";

/** One full-width band of a page. Most screens are one band; the result is several. */
export function Screen({
  ground = "paper",
  narrow = false,
  className = "",
  children,
}: {
  ground?: Ground;
  /** For a single column of text or a short form. */
  narrow?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`screen ground-${ground} ${className}`}>
      <div className="screen-inner" data-narrow={narrow || undefined}>
        {children}
      </div>
    </div>
  );
}
