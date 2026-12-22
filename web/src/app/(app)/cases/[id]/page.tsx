"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Comparison } from "@/components/comparison";
import { Screen } from "@/components/screen";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { useLoad } from "@/components/use-load";
import { WarningSigns } from "@/components/warning-signs";
import { api } from "@/lib/api/client";

export default function CasePage() {
  const { t } = useLanguage();
  const { id } = useParams<{ id: string }>();
  const record = useLoad(id, () => api.getCase(id));

  if (record.state === "loading") return <Screen><p className="muted">{t.loading}</p></Screen>;
  if (record.state === "error") return <Screen><p className="error">{t.loadError}</p></Screen>;
  if (!record.data) return <Screen><p className="error">{t.cases.notFound}</p></Screen>;

  const { data } = record;

  return (
    <Screen narrow>
    <div className="stack">
      {data.invented && <InventedBanner />}
      <Link href="/cases">{t.cases.back}</Link>
      <h1>{t.cases.caseTitle(data.id)}</h1>
      <p>
        <strong>{data.workerName}</strong> · {t.cases.status[data.status]} · {t.cases.opened} {data.openedOn}
      </p>

      <section className="card private stack">
        <h2>{t.cases.recruiterTitle}</h2>
        <p className="muted">{t.cases.recruiterPrivate}</p>
        <p>
          {t.cases.recruiter}: <strong>{data.recruiter.recruiterName}</strong>
        </p>
        <p>{t.cases.otherCases(data.recruiter.matches.length)}</p>
        <ul>
          {data.recruiter.matches.map((match) => (
            <li key={match.caseId}>
              <Link href={`/cases/${match.caseId}`}>{match.caseId}</Link> · {match.openedOn} · {t.cases.changedIn}:{" "}
              {match.changedFacts.map((fact) => t.facts[fact]).join(", ")}
            </li>
          ))}
        </ul>
      </section>

      <p className="muted">{t.cases.savedNote}</p>
      <Comparison result={data.result} stored />
      <WarningSigns warnings={data.result.warnings} />
      <p className="footnote">{t.notAdvice}</p>
    </div>
    </Screen>
  );
}
