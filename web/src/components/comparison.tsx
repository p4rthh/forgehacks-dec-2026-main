"use client";

import type { CheckResult, DocumentLanguage, Fact, FactValue } from "@/lib/api/types";
import styles from "./comparison.module.css";
import { formatValue, signedPercent } from "./format";
import { ArrowIcon, ChevronIcon } from "./icons";
import { useLanguage } from "./language";
import { readingsDisagree } from "./row-kind";
import { StatusTag } from "./status-tag";
import { sideText, sortedTerms, STATUS_ORDER, type Term } from "./terms";

type Languages = [promise: DocumentLanguage, contract: DocumentLanguage];

/**
 * How many terms got each answer, then one row a term, changed ones first and the same ones folded away.
 * Opening a row shows the words of both documents. Used by the result and the case screens.
 * `stored` is true for saved cases, which keep no quotes and no reason for a failed reading.
 */
export function Comparison({
  result,
  stored = false,
}: {
  result: Pick<CheckResult, "facts"> & { documents?: CheckResult["documents"] };
  stored?: boolean;
}) {
  const { t } = useLanguage();
  const terms = sortedTerms(result, stored);
  const same = terms.filter(({ row }) => row.status === "same");
  const languages: Languages = [result.documents?.promise.language ?? "en", result.documents?.contract.language ?? "en"];
  const rows = (list: Term[]) =>
    list.map((term) => <Row key={term.row.fact} term={term} stored={stored} languages={languages} />);

  return (
    <div className={styles.comparison}>
      <ul className={styles.counts}>
        {STATUS_ORDER.map((status) => (
          <li key={status} data-count={status}>
            <StatusTag status={status}>
              <strong>{terms.filter(({ row }) => row.status === status).length}</strong> {t.result.status[status]}
            </StatusTag>
          </li>
        ))}
      </ul>
      {/* On a wide screen. Every value also carries its own name for a screen reader. */}
      <div className={styles.headings} aria-hidden="true">
        <span>{t.result.promised}</span>
        <span>{t.result.contract}</span>
      </div>
      <ol className={styles.rows}>{rows(terms.filter(({ row }) => row.status !== "same"))}</ol>
      {same.length > 0 && (
        <details className={styles.same}>
          <summary className={styles.sameTitle}>
            {t.result.sameCount(same.length)}
            <ChevronIcon />
          </summary>
          <ol className={styles.rows}>{rows(same)}</ol>
        </details>
      )}
    </div>
  );
}

function Row({ term: { row, kind }, stored, languages }: { term: Term; stored: boolean; languages: Languages }) {
  const { t } = useLanguage();
  const rounding = row.currency_rounding;

  return (
    <li data-fact={row.fact} data-status={row.status} data-kind={kind}>
      <details className={styles.row}>
        <summary className={styles.closed}>
          <span className={styles.name}>{t.facts[row.fact]}</span>
          {kind !== "neither" && (
            <span className={styles.values}>
              <ShortSide label={t.result.promised} fact={row.promise} />
              <span className={styles.arrow}>
                <ArrowIcon />
              </span>
              <ShortSide label={t.result.contract} fact={row.contract} marked={row.status === "changed"} />
            </span>
          )}
          <span className={styles.answer}>
            <StatusTag status={row.status}>{t.result.kind[kind]}</StatusTag>
          </span>
          <span className={styles.chevron}>
            <ChevronIcon />
          </span>
        </summary>
        <div className={styles.open}>
          <p>{t.result.explain[kind]}</p>
          {rounding && (
            <p className={styles.note} data-rounding>
              {t.result.rounding(
                signedPercent(rounding.change_percent),
                rounding.rate_date,
                `${rounding.allowance_percent}%`,
              )}
            </p>
          )}
          {kind !== "neither" && (
            <div className={styles.sides}>
              <Side label={t.result.promised} stored={stored} fact={row.promise} lang={languages[0]} />
              <Side label={t.result.contract} stored={stored} fact={row.contract} lang={languages[1]} />
            </div>
          )}
        </div>
      </details>
    </li>
  );
}

/** One document's value in the closed row. */
function ShortSide({ label, fact, marked = false }: { label: string; fact: Fact; marked?: boolean }) {
  const { t } = useLanguage();
  return (
    <span className={styles.value} data-read={fact.status === "read" || undefined}>
      <span className="visually-hidden">{label}: </span>
      <span className={marked ? styles.marked : undefined}>{sideText(t, fact)}</span>
      {fact.worked_out && <small className={styles.workedOut}>{t.result.workedOut}</small>}
    </span>
  );
}

/** One document in the opened row: its value, its exact words and the page. */
function Side({ label, stored, fact, lang }: { label: string; stored: boolean; fact: Fact; lang: DocumentLanguage }) {
  const { t } = useLanguage();
  const show = (value: FactValue) =>
    value === null ? t.result.nothingFound : formatValue(t, fact.fact, value, fact.unit) || t.result.notRecorded;

  return (
    <div className={styles.side} data-side-status={fact.status}>
      <h3>{label}</h3>
      <p className={styles.sideValue}>{fact.status === "not_stated" ? t.result.notStated : sideText(t, fact)}</p>
      {fact.worked_out && <p className={styles.note}>{t.result.workedOutHelp}</p>}
      {fact.status === "cannot_verify" && (
        <p className={styles.note}>
          {readingsDisagree(fact) ? (
            <>
              {t.result.disagreeSide} {t.result.readingsDiffer(show(fact.reading_a), show(fact.reading_b))}
            </>
          ) : stored ? (
            t.result.notSavedSide
          ) : (
            t.result.unreadableSide
          )}{" "}
          {t.result.clearerPhoto}
        </p>
      )}
      {fact.source_text && (
        <>
          <blockquote lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>
            {fact.source_text}
          </blockquote>
          {fact.page !== null && <p className={styles.note}>{t.result.page(fact.page)}</p>}
        </>
      )}
    </div>
  );
}
