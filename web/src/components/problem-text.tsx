"use client";

import { ServiceError } from "@/lib/api/client";
import { RETAKE_REASONS, type RetakeIssue } from "@/lib/api/types";
import { useLanguage } from "./language";

/** Why the check service refused or failed, in the words of copy.ts, with the code for whoever runs it. */
export function ProblemText({ problem }: { problem: ServiceError }) {
  const { t } = useLanguage();
  const sentence = (issue: RetakeIssue) => {
    const reason = RETAKE_REASONS.find((known) => known === issue.details?.reason);
    return reason ? t.problems.retakeReason[reason] : issue.message;
  };
  return (
    <>
      {t.problems[problem.problem]}
      {problem.issues.map((issue, index) => (
        <span key={`${issue.document}-${issue.page}-${index}`}>
          <br />
          {t.problems.retakeItem(t.problems.retakeDocument[issue.document], issue.page, sentence(issue))}
        </span>
      ))}
      {(problem.status !== null || problem.code !== null) && (
        <>
          <br />
          <small>{t.problems.details(problem.status, problem.code)}</small>
        </>
      )}
    </>
  );
}
