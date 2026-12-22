import type { ReactNode } from "react";
import type { ComparisonStatus } from "@/lib/api/types";
import { ArrowIcon, EqualsIcon, GapIcon, QuestionIcon } from "./icons";

const SIGN: Record<ComparisonStatus, () => ReactNode> = {
  changed: ArrowIcon,
  missing: GapIcon,
  cannot_verify: QuestionIcon,
  same: EqualsIcon,
};

/** Changed, not stated, cannot verify or same: its own sign, frame and words, never colour alone. */
export function StatusTag({ status, children }: { status: ComparisonStatus; children: ReactNode }) {
  const Sign = SIGN[status];
  return (
    <span className="tag" data-status={status}>
      <Sign />
      <span>{children}</span>
    </span>
  );
}
