"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Screen } from "@/components/screen";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { api } from "@/lib/api/client";
import type { CheckProgress } from "@/lib/api/types";

const POLL_MS = 300;

export default function ProgressPage() {
  const { t } = useLanguage();
  const { id } = useParams<{ id: string }>();
  const [progress, setProgress] = useState<CheckProgress | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    setProgress(null);
    setFailed(false);

    async function poll() {
      try {
        const next = await api.getProgress(id);
        if (cancelled) return;
        setProgress(next);
        if (next.reading_a !== "done" || next.reading_b !== "done") timer = setTimeout(poll, POLL_MS);
      } catch {
        if (!cancelled) setFailed(true);
      }
    }

    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id]);

  if (failed) return <Screen><p className="error">{t.loadError}</p></Screen>;
  if (!progress) return <Screen><p className="muted">{t.loading}</p></Screen>;

  const done = progress.reading_a === "done" && progress.reading_b === "done";
  const readings = [
    { label: t.progress.readingA, state: progress.reading_a },
    { label: t.progress.readingB, state: progress.reading_b },
  ];

  return (
    <Screen narrow>
    <div className="stack">
      {progress.invented && <InventedBanner />}
      <h1>{t.progress.title}</h1>
      <p>{t.progress.intro}</p>
      <ul className="stack" aria-live="polite">
        {readings.map((reading) => (
          <li key={reading.label} className="card reading-row" data-state={reading.state}>
            <span>{reading.label}</span>
            <strong className="reading-state">{t.progress.states[reading.state]}</strong>
          </li>
        ))}
      </ul>
      {done && (
        <Link className="button primary" href={`/check/${id}/result`}>
          {t.progress.seeResult}
        </Link>
      )}
    </div>
    </Screen>
  );
}
