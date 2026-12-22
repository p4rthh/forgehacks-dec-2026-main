"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { formatValue } from "@/components/format";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { sideText } from "@/components/terms";
import type { Lang } from "@/copy";
import type { CheckResult, Fact } from "@/lib/api/types";
import { JOB_COUNTRIES, likelyCountry, type JobCountry } from "@/lib/countries";
import { JobMarketError, lookupJobMarket, type JobMarketListing, type JobMarketResult } from "@/lib/job-market";
import styles from "./result.module.css";

/** Links come from an outside service: only ordinary web addresses are ever opened. */
const isWebLink = (url: string) => /^https?:\/\//i.test(url);

/** A title fit to be filled in for the person. Anything long, with a number or not in English is left for them to write. */
function plainTitle(value: Fact["value"]): string {
  return typeof value === "string" && /^[A-Za-z][A-Za-z .,&/()'-]{1,59}$/.test(value.trim()) ? value.trim() : "";
}

/** The contract's basic pay, in the form the lookup takes. */
function monthlyPay(fact: Fact | undefined) {
  const currency = /^([A-Za-z]{3})\/month$/.exec(fact?.unit ?? "")?.[1].toUpperCase();
  return fact?.status === "read" && typeof fact.value === "number" && fact.value > 0 && currency
    ? { monthly_pay: fact.value, currency }
    : {};
}

/** Advertised pay and similar jobs. Asks first: pressing the button is the consent, and nothing is sent before it. */
export function SimilarJobs({ result }: { result: CheckResult }) {
  const { t } = useLanguage();
  const pay = result.facts.find((row) => row.fact === "basic_pay")?.contract;
  const readTitle = result.facts.find((row) => row.fact === "job_title")?.contract;
  const [title, setTitle] = useState(readTitle?.status === "read" ? plainTitle(readTitle.value) : "");
  const [country, setCountry] = useState<JobCountry>(likelyCountry(result.facts) ?? "SA");
  const [looking, setLooking] = useState(false);
  const [found, setFound] = useState<JobMarketResult | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  async function look(event: FormEvent) {
    event.preventDefault();
    setFailed(null);
    setLooking(true);
    try {
      setFound(await lookupJobMarket({ job_title: title.trim() || null, country, ...monthlyPay(pay) }, true));
    } catch (error) {
      setFailed(error instanceof JobMarketError ? error.code : "other");
    } finally {
      setLooking(false);
    }
  }

  return (
    <section className={styles.jobs}>
      <div>
        <h2>{t.jobs.title}</h2>
        <p className={styles.jobsIntro}>{t.jobs.intro}</p>
      </div>
      {found ? (
        <Found found={found} pay={pay} onAgain={() => setFound(null)} />
      ) : (
        <form className={`card ${styles.ask}`} onSubmit={look}>
          <label className="field">
            {t.jobs.job}
            <input
              className="input"
              lang="en"
              required
              pattern=".*\S.*"
              maxLength={60}
              autoComplete="off"
              value={title}
              aria-describedby="job-help"
              onChange={(event) => setTitle(event.target.value)}
            />
          </label>
          <label className="field">
            {t.jobs.country}
            <select className="input" value={country} onChange={(event) => setCountry(event.target.value as JobCountry)}>
              {JOB_COUNTRIES.map((code) => (
                <option key={code} value={code}>
                  {t.countries[code]}
                </option>
              ))}
            </select>
          </label>
          <p id="job-help" className={styles.wide}>
            {t.jobs.jobHelp} {t.jobs.consent}
          </p>
          {failed && (
            <p className={`error ${styles.wide}`} role="alert">
              {Object.hasOwn(t.jobs.failed, failed) ? t.jobs.failed[failed as keyof typeof t.jobs.failed] : t.jobs.failed.other}
            </p>
          )}
          <div className={styles.wide}>
            <button type="submit" className="button" disabled={looking}>
              {t.jobs.agree}
            </button>
            {looking && (
              <span className={styles.looking} role="status">
                {t.jobs.looking}
              </span>
            )}
          </div>
        </form>
      )}
    </section>
  );
}

function Found({ found, pay, onAgain }: { found: JobMarketResult; pay: Fact | undefined; onAgain: () => void }) {
  const { lang, t } = useLanguage();
  // The form that had the focus is gone.
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => top.current?.focus({ preventScroll: true }), []);
  const { range, status, reason, listings_found: count } = found.pay;

  return (
    <div ref={top} tabIndex={-1} className={styles.found} data-testid="similar-jobs">
      {found.invented && <InventedBanner />}
      <div className={`card ${styles.payCard}`}>
        {range && (
          <>
            {count !== null && <p className={styles.payLabel}>{t.jobs.rangeLabel(count)}</p>}
            <p className={styles.range}>{t.jobs.range(range.low.toLocaleString("en-IN"), formatValue(t, "basic_pay", range.high, `${range.currency}/${range.period}`))}</p>
          </>
        )}
        <p>{t.jobs.status[status]}</p>
        {reason && Object.hasOwn(t.jobs.reason, reason) && <p>{t.jobs.reason[reason as keyof typeof t.jobs.reason]}</p>}
        {range && pay?.status === "read" && <p className={styles.payLabel}>{t.jobs.yourPay(sideText(t, pay))}</p>}
      </div>

      {found.jobs.status === "found" && found.jobs.items.length > 0 ? (
        <>
          <h3>{t.jobs.listings}</h3>
          <ul className={styles.listings}>
            {found.jobs.items.map((job, index) => (
              <Listing key={`${job.url}-${index}`} job={job} invented={found.invented} />
            ))}
          </ul>
        </>
      ) : (
        found.jobs.status !== "not_enough_data" && (
          <p>{found.jobs.status === "could_not_check" ? t.jobs.listingsFailed : t.jobs.noListings}</p>
        )
      )}

      {/* The service's own notices: what was sent, and what these listings do not prove. */}
      <ul className={styles.notices}>
        {found.notices.map((notice) => (
          <li key={notice.code}>{notice[lang]}</li>
        ))}
      </ul>
      <button type="button" className="button" onClick={onAgain}>
        {t.jobs.again}
      </button>
    </div>
  );
}

/** A date from the service, as people write it. Anything else is shown as it came. */
function readableDate(date: string, lang: Lang): string {
  const day = /^\d{4}-\d{2}-\d{2}$/.test(date) ? new Date(`${date}T00:00:00Z`) : null;
  if (!day || Number.isNaN(day.getTime())) return date;
  return day.toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

function Listing({ job, invented }: { job: JobMarketListing; invented: boolean }) {
  const { lang, t } = useLanguage();
  return (
    <li className={`card ${styles.listing}`}>
      {invented && <p className={styles.invented}>{t.jobs.invented}</p>}
      <h4>{job.title}</h4>
      {job.pay && <p className={styles.listingPay}>{job.pay}</p>}
      <p className="muted">{[job.company, job.place, job.posted && t.jobs.posted(readableDate(job.posted, lang))].filter(Boolean).join(" · ")}</p>
      {job.post_check.signs.length > 0 && (
        <div className={styles.signs}>
          <p>{t.jobs.signs}</p>
          {job.post_check.signs.map((sign, index) => (
            <blockquote key={index} dir="auto">
              {sign.quote}
            </blockquote>
          ))}
        </div>
      )}
      {/* An invented listing has no page to open. */}
      {!invented && isWebLink(job.url) && (
        <a href={job.url} target="_blank" rel="noreferrer">
          {t.jobs.open}
        </a>
      )}
    </li>
  );
}
