"use client";

import Link from "next/link";
import { Screen } from "@/components/screen";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { useLoad } from "@/components/use-load";
import { api } from "@/lib/api/client";

export default function CasesPage() {
  const { t } = useLanguage();
  const cases = useLoad("cases", () => api.listCases());

  if (cases.state === "loading") return <Screen><p className="muted">{t.loading}</p></Screen>;
  if (cases.state === "error") return <Screen><p className="error">{t.loadError}</p></Screen>;

  return (
    <Screen narrow>
    <div className="stack">
      {cases.data.some((c) => c.invented) && <InventedBanner />}
      <h1>{t.cases.title}</h1>
      <p className="muted">{t.cases.intro}</p>
      {cases.data.length === 0 && <p>{t.cases.empty}</p>}
      <ul className="stack">
        {cases.data.map((c) => (
          <li key={c.id}>
            <Link className="card case-link" href={`/cases/${c.id}`}>
              <strong>
                {c.id} · {c.workerName}
              </strong>
              <span>
                {t.cases.status[c.status]} · {t.cases.opened} {c.openedOn}
              </span>
              <span>
                {t.cases.changes(c.changedCount)} · {t.cases.warnings(c.warningCount)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
    </Screen>
  );
}
