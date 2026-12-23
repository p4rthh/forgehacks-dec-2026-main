"use client";

import { ServiceError } from "@/lib/api/client";
import { useLanguage } from "./language";

/** Why the check service refused or failed, in the words of copy.ts, with the code for whoever runs it. */
export function ProblemText({ problem }: { problem: ServiceError }) {
  const { t } = useLanguage();
  return (
    <>
      {t.problems[problem.problem]}
      {problem.issues.map((issue, index) => (
        <span key={`${issue.document}-${issue.page}-${index}`}>
          <br />
          {t.problems.retakeItem(t.problems.retakeDocument[issue.document], issue.page, issue.message)}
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
