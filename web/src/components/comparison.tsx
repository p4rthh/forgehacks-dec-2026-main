"use client";

import type { CheckResult, DocumentLanguage, Fact, FactName, FactValue, FeeAmount } from "@/lib/api/types";
import styles from "./comparison.module.css";
import { formatValue, signedPercent } from "./format";
import { ArrowIcon, ChevronIcon } from "./icons";
import { useLanguage } from "./language";
import { readingsDisagree } from "./row-kind";
import { StatusTag } from "./status-tag";
import { groupedSigns, SignText, type Sign } from "./warning-signs";
import { explainText, kindText, sideText, sortedTerms, STATUS_ORDER, type Term } from "./terms";

type Languages = [promise: DocumentLanguage, contract: DocumentLanguage];

/**
 * How many terms got each answer, then one row a term, changed ones first and the same ones folded away.
 * Opening a row shows the words of both documents. A warning sign is one quiet line in the rows it was seen in,
 * and is explained once, inside the first of them. Used by the result and the case screens.
 * `stored` is true for saved cases, which keep no quotes and no reason for a failed reading.
 */
export function Comparison({
  result,
  stored = false,
}: {
  result: Pick<CheckResult, "facts" | "warnings" | "recruiter_facts"> & { documents?: CheckResult["documents"] };
  stored?: boolean;
}) {
  const { t } = useLanguage();
  const terms = sortedTerms(result, stored);
  const signs = groupedSigns(result.warnings);
  // A term that is the same but has a sign stays in sight.
  const isFolded = ({ row }: Term) => row.status === "same" && !signs.some((sign) => sign.facts.includes(row.fact));
  const same = terms.filter(isFolded);
  /** The term whose row explains the sign: the first one on the screen. */
  const homeOf = (sign: Sign) => terms.find(({ row }) => sign.facts.includes(row.fact))?.row.fact;
  const languages: Languages = [result.documents?.promise.language ?? "en", result.documents?.contract.language ?? "en"];
  const rows = (list: Term[]) =>
    list.map((term) => (
      <Row
        key={term.row.fact}
        term={term}
        stored={stored}
        languages={languages}
        signs={signs
          .filter((sign) => sign.facts.includes(term.row.fact))
          .map((sign) => ({ sign, home: homeOf(sign) ?? term.row.fact }))}
      />
    ));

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
      <ol className={styles.rows}>{rows(terms.filter((term) => !isFolded(term)))}</ol>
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

function Row({
  term,
  stored,
  languages,
  signs,
}: {
  term: Term;
  stored: boolean;
  languages: Languages;
  signs: { sign: Sign; home: FactName }[];
}) {
  const { t } = useLanguage();
  const { row, kind, fee } = term;
  const rounding = row.currency_rounding;

  return (
    <li data-fact={row.fact} data-status={row.status} data-kind={kind}>
      <details className={styles.row}>
        <summary className={styles.closed}>
          <span className={styles.name}>
            {t.facts[row.fact]}
            {signs.map(({ sign }, index) => (
              <span key={index} className={styles.signName} data-sign={sign.indicator}>
                {t.warning.title}: {t.warning.indicator[sign.indicator].name}
              </span>
            ))}
          </span>
          {kind !== "neither" && (
            <span className={styles.values}>
              <ShortSide label={t.result.promised} fact={row.promise} fee={fee?.promise} />
              <span className={styles.arrow}>
                <ArrowIcon />
              </span>
              <ShortSide label={t.result.contract} fact={row.contract} fee={fee?.contract} marked={row.status === "changed"} />
            </span>
          )}
          <span className={styles.answer}>
            <StatusTag status={row.status}>{kindText(t, term)}</StatusTag>
          </span>
          <span className={styles.chevron}>
            <ChevronIcon />
          </span>
        </summary>
        <div className={styles.open}>
          <p>{explainText(t, term)}</p>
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
              <Side label={t.result.promised} stored={stored} fact={row.promise} fee={fee?.promise} lang={languages[0]} />
              <Side label={t.result.contract} stored={stored} fact={row.contract} fee={fee?.contract} lang={languages[1]} />
            </div>
          )}
          {signs.map(({ sign, home }, index) =>
            home === row.fact ? (
              <SignText key={index} sign={sign} />
            ) : (
              <p key={index} className={styles.note}>
                {t.warning.explainedUnder(t.warning.indicator[sign.indicator].name, t.facts[home])}
              </p>
            ),
          )}
        </div>
      </details>
    </li>
  );
}

/** One document's value in the closed row. */
function ShortSide({ label, fact, fee, marked = false }: { label: string; fact: Fact; fee?: FeeAmount; marked?: boolean }) {
  const { t } = useLanguage();
  return (
    <span className={styles.value} data-read={fact.status === "read" || undefined}>
      <span className="visually-hidden">{label}: </span>
      <span className={marked ? styles.marked : undefined}>{sideText(t, fact, fee)}</span>
      {fact.worked_out && <small className={styles.workedOut}>{t.result.workedOut}</small>}
    </span>
  );
}

/** One document in the opened row: its value, its exact words and the page. */
function Side({
  label,
  stored,
  fact,
  fee,
  lang,
}: {
  label: string;
  stored: boolean;
  fact: Fact;
  fee?: FeeAmount;
  lang: DocumentLanguage;
}) {
  const { t } = useLanguage();
  const show = (value: FactValue, unit: string | null) =>
    value === null ? t.result.nothingFound : formatValue(t, fact.fact, value, unit) || t.result.notRecorded;
  const unverified = [fact, fee].filter((read) => read?.status === "cannot_verify") as Pick<Fact, "status" | "reading_a" | "reading_b" | "unit">[];

  return (
    <div className={styles.side} data-side-status={fact.status}>
      <h3>{label}</h3>
      <p className={styles.sideValue}>{fact.status === "not_stated" && fact.fact !== "recruitment_fees_paid_by" ? t.result.notStated : sideText(t, fact, fee)}</p>
      {fact.worked_out && <p className={styles.note}>{t.result.workedOutHelp}</p>}
      {unverified.map((read, index) => (
        <p key={index} className={styles.note}>
          {readingsDisagree(read) ? (
            <>
              {t.result.disagreeSide} {t.result.readingsDiffer(show(read.reading_a, read.unit), show(read.reading_b, read.unit))}
            </>
          ) : stored ? (
            t.result.notSavedSide
          ) : (
            t.result.unreadableSide
          )}{" "}
          {t.result.clearerPhoto}
        </p>
      ))}
      <Quote source={fact} lang={lang} />
      {/* The amount of a fee is often printed on a line of its own. */}
      {fee && fee.source_text !== fact.source_text && <Quote source={fee} lang={lang} />}
    </div>
  );
}

/** The exact words of a document and their page. */
function Quote({ source, lang }: { source: Pick<Fact, "source_text" | "page">; lang: DocumentLanguage }) {
  const { t } = useLanguage();
  if (!source.source_text) return null;
  return (
    <>
      <blockquote lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>
        {source.source_text}
      </blockquote>
      {source.page !== null && <p className={styles.note}>{t.result.page(source.page)}</p>}
    </>
  );
}
