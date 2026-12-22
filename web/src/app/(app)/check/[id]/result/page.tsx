"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Comparison } from "@/components/comparison";
import { NextSteps } from "@/components/next-steps";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { useLoad } from "@/components/use-load";
import { api } from "@/lib/api/client";

export default function ResultPage() {
  const { t } = useLanguage();
  const { id } = useParams<{ id: string }>();
  const result = useLoad(id, () => api.getResult(id));

  if (result.state === "loading") return <p className="muted">{t.loading}</p>;
  if (result.state === "error") return <p className="error">{t.loadError}</p>;

  return (
    <div className="stack">
      {result.data.invented && <InventedBanner />}
      <h1>{t.result.title}</h1>
      <Comparison result={result.data} />
      <NextSteps />
      <p className="footnote">{t.notAdvice}</p>
      <Link className="button" href="/check">
        {t.result.startOver}
      </Link>
    </div>
  );
}
