"use client";

import type { RowKind } from "@/copy";
import type { CheckResult, ComparedFact, DocumentLanguage, Fact, FactValue, WarningSign } from "@/lib/api/types";
import { formatValue, pageOfSource, signedPercent } from "./format";
import { useLanguage } from "./language";
import { readingsDisagree, rowKind } from "./row-kind";
import { StatusTag } from "./status-tag";

const STATUS_ORDER = ["changed", "missing", "cannot_verify", "same"] as const;
/** Within the changed rows, the ones that hurt the worker come first. */
const KIND_ORDER: RowKind[] = ["worse", "undetermined", "better"];

function rank(row: ComparedFact, kind: RowKind): number {
  const within = KIND_ORDER.indexOf(kind);
  return STATUS_ORDER.indexOf(row.status) * 10 + (within === -1 ? 0 : within);
}

/**
 * The counts and the fact cards, changed facts first. Used by the result and case screens.
 * `stored` is true for support-group cases, which keep no quotes and no reason for a failed reading.
 */
export function Comparison({ result, stored = false }: { result: CheckResult; stored?: boolean }) {
  const { t } = useLanguage();
  const rows = result.facts
    .map((row) => ({ row, kind: rowKind(row, stored) }))
    .sort((a, b) => rank(a.row, a.kind) - rank(b.row, b.kind));

  return (
    <>
      <ul className="counts">
        {STATUS_ORDER.map((status) => (
          <li key={status} className={`count status-${status}`}>
            <strong>{result.facts.filter((f) => f.status === status).length}</strong> {t.result.status[status]}
          </li>
        ))}
      </ul>
      <ol className="facts">
        {rows.map(({ row, kind }) => (
          <FactCard
            key={row.fact}
            row={row}
            kind={kind}
            stored={stored}
            languages={[result.documents.promise.language, result.documents.contract.language]}
            warnings={result.warnings.filter((w) => w.fact === row.fact)}
          />
        ))}
      </ol>
    </>
  );
}

function FactCard({
  row,
  kind,
  stored,
  languages: [promiseLang, contractLang],
  warnings,
}: {
  row: ComparedFact;
  kind: RowKind;
  stored: boolean;
  languages: [DocumentLanguage, DocumentLanguage];
  warnings: WarningSign[];
}) {
  const { t } = useLanguage();
  const rounding = row.currency_rounding;

  return (
    <li className={`card fact status-${row.status}`} data-fact={row.fact} data-status={row.status} data-kind={kind}>
      <div className="fact-head">
        <h2>{t.facts[row.fact]}</h2>
        <StatusTag status={row.status}>{t.result.kind[kind]}</StatusTag>
      </div>
      <p className="explain">{t.result.explain[kind]}</p>
      {rounding && (
        <p className="note" data-rounding>
          {t.result.rounding(
            signedPercent(rounding.change_percent),
            rounding.rate_date,
            `${rounding.allowance_percent}%`,
          )}
        </p>
      )}
      {kind !== "neither" && (
        <div className="sides">
          <Side label={t.result.promised} stored={stored} fact={row.promise} lang={promiseLang} />
          <Side label={t.result.contract} stored={stored} fact={row.contract} lang={contractLang} />
        </div>
      )}
      {warnings.map((warning, i) => (
        <Warning key={i} warning={warning} />
      ))}
    </li>
  );
}

function Side({ label, stored, fact, lang }: { label: string; stored: boolean; fact: Fact; lang: DocumentLanguage }) {
  const { t } = useLanguage();
  const show = (value: FactValue) =>
    value === null ? t.result.nothingFound : formatValue(t, fact.fact, value, fact.unit) || t.result.notRecorded;

  return (
    <div className="side" data-side-status={fact.status}>
      <h3>{label}</h3>
      {fact.status === "read" && (
        <p className="value">{formatValue(t, fact.fact, fact.value, fact.unit) || t.result.notRecorded}</p>
      )}
      {fact.status === "not_stated" && <p className="value muted">{t.result.notStated}</p>}
      {fact.status === "cannot_verify" && (
        <>
          <p className="value">{t.result.status.cannot_verify}</p>
          {readingsDisagree(fact) ? (
            <p className="note">
              {t.result.disagreeSide} {t.result.readingsDiffer(show(fact.reading_a), show(fact.reading_b))}{" "}
              {t.result.clearerPhoto}
            </p>
          ) : (
            <p className="note">
              {stored ? t.result.notSavedSide : t.result.unreadableSide} {t.result.clearerPhoto}
            </p>
          )}
        </>
      )}
      {fact.source_text && (
        <>
          <blockquote lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>
            {fact.source_text}
          </blockquote>
          {fact.page !== null && <p className="page">{t.result.page(fact.page)}</p>}
        </>
      )}
    </div>
  );
}

function Warning({ warning }: { warning: WarningSign }) {
  const { t } = useLanguage();
  // A warning with no indicator says nothing the worker can use.
  if (!warning.indicator) return null;
  const indicator = t.warning.indicator[warning.indicator];
  const page = warning.source ? pageOfSource(warning.source.url) : null;

  return (
    <div className="warning" data-indicator={warning.indicator}>
      <p className="warning-title">
        {t.warning.title}: {indicator.name}
      </p>
      <p>{indicator.text}</p>
      <p className="note">{t.warning.notProof}</p>
      {warning.source && (
        <div className="source">
          <p>
            {t.warning.ilo}. {t.warning.source}:{" "}
            <a href={warning.source.url} target="_blank" rel="noreferrer">
              {warning.source.title}
            </a>
            {page !== null && <> · {t.warning.page(page)}</>}
          </p>
          <blockquote lang="en" dir="ltr" aria-label={t.warning.quoteLabel}>
            {warning.source.quote}
          </blockquote>
        </div>
      )}
    </div>
  );
}
