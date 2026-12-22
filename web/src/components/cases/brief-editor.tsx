"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { CheckIcon, CopyIcon } from "@/components/icons";
import { useLanguage } from "@/components/language";
import type { Lang } from "@/copy";
import type { Brief } from "@/lib/brief";
import styles from "./case.module.css";
import { groupLines } from "./group-lines";

/** One section as text, a line for each sentence, so it can be edited like a note. */
type Part = { id: string; title: string; text: string };

function partsOf(brief: Brief, lang: Lang): Part[] {
  return brief.sections.map(({ id, title, lines }) => ({
    id,
    title: title[lang],
    // The draft has one line for each term and sign. Here each sign is said once, with its terms.
    text: (id === "warning_signs" ? groupLines(lines[lang]) : lines[lang]).join("\n"),
  }));
}
const linesOf = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);

/**
 * The draft brief: read it, change it, approve it, copy it. It is kept on this screen only, and nothing here can
 * send it. Any change after approval makes it a draft again.
 */
export function BriefEditor({ brief }: { brief: Brief | null }) {
  const { lang, t } = useLanguage();
  const copy = t.cases.brief;
  // One text for each language, so switching the language and back loses nothing.
  const [texts, setTexts] = useState(() => ({ en: brief ? partsOf(brief, "en") : [], hi: brief ? partsOf(brief, "hi") : [] }));
  const parts = texts[lang];
  const [editing, setEditing] = useState<string | null>(null);
  const [name, setName] = useState("");
  /** Each language is its own text, so a person approves each one. */
  const [approvals, setApprovals] = useState<Record<Lang, string | null>>({ en: null, hi: null });
  const approvedBy = approvals[lang];
  const setApprovedBy = (by: string | null) => setApprovals((all) => ({ ...all, [lang]: by }));
  const [needsName, setNeedsName] = useState(false);
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);
  const nameField = useRef<HTMLInputElement>(null);
  const copyButton = useRef<HTMLButtonElement>(null);
  const justApproved = useRef(false);

  useEffect(() => {
    setCopied(null);
    setEditing(null);
  }, [lang]);

  // The approve button goes away once used; the next thing to do takes the focus.
  useEffect(() => {
    if (justApproved.current) copyButton.current?.focus();
    justApproved.current = false;
  }, [approvedBy]);

  if (!brief) return <p className={`card ${styles.noBrief}`}>{copy.none}</p>;

  function edit(id: string, text: string) {
    setTexts((all) => ({ ...all, [lang]: all[lang].map((p) => (p.id === id ? { ...p, text } : p)) }));
    setApprovedBy(null);
    setCopied(null);
  }

  function approve(event: FormEvent) {
    event.preventDefault();
    setNeedsName(!name.trim());
    if (!name.trim()) return nameField.current?.focus();
    justApproved.current = true;
    setEditing(null);
    setApprovedBy(name.trim());
  }

  async function copyText() {
    const body = parts.filter((p) => linesOf(p.text).length).map((p) => [p.title, ...linesOf(p.text).map((l) => `- ${l}`)].join("\n"));
    try {
      await navigator.clipboard.writeText([brief!.notice[lang], ...body, copy.approvedBy(approvedBy!)].join("\n\n"));
      setCopied("yes");
    } catch {
      setCopied("failed");
    }
  }

  return (
    <div className={`card ${styles.paper}`} data-approved={approvedBy !== null || undefined}>
      <p className={styles.state} role="status">
        {approvedBy === null ? copy.draft : copy.approvedBy(approvedBy)}
      </p>
      <p className="muted">{brief.notice[lang]}</p>

      {parts.map((part) => (
        <section key={part.id} className={styles.part}>
          <div className={styles.partHead}>
            <h3 id={`part-${part.id}`}>{part.title}</h3>
            <button
              type="button"
              className="text-button"
              aria-label={`${editing === part.id ? copy.doneEditing : copy.edit}: ${part.title}`}
              onClick={() => setEditing(editing === part.id ? null : part.id)}
            >
              {editing === part.id ? copy.doneEditing : copy.edit}
            </button>
          </div>
          {editing === part.id ? (
            <textarea
              className={`input ${styles.editor}`}
              aria-labelledby={`part-${part.id}`}
              value={part.text}
              autoFocus
              onChange={(e) => edit(part.id, e.target.value)}
            />
          ) : (
            <ul className={styles.lines}>
              {linesOf(part.text).map((line, i) => (
                <li key={i}>
                  <Sentence text={line} link={copy.openSource} />
                </li>
              ))}
              {linesOf(part.text).length === 0 && <li className="muted">{copy.emptyPart}</li>}
            </ul>
          )}
        </section>
      ))}

      {approvedBy === null ? (
        <form className={styles.approve} onSubmit={approve} noValidate>
          <label className="field">
            {copy.yourName}
            <input
              ref={nameField}
              className="input"
              value={name}
              aria-describedby={needsName ? "name-needed" : undefined}
              autoComplete="name"
              aria-invalid={needsName || undefined}
              onChange={(e) => {
                setName(e.target.value);
                setNeedsName(false);
              }}
            />
          </label>
          <div role="alert">{needsName && <p id="name-needed" className="error">{copy.nameNeeded}</p>}</div>
          <button type="submit" className="button primary">
            <CheckIcon />
            {copy.approve}
          </button>
        </form>
      ) : (
        <div className={styles.approve}>
          <button ref={copyButton} type="button" className="button primary" onClick={copyText}>
            <CopyIcon />
            {copied === "yes" ? copy.copied : copy.copy}
          </button>
          <span role="status" className="visually-hidden">
            {copied === "yes" && copy.copied}
          </span>
          <div role="alert">{copied === "failed" && <p className="error">{copy.copyFailed}</p>}</div>
        </div>
      )}
      <p className="muted">{copy.notSent}</p>
    </div>
  );
}

/** "ilo.org, page 5", so links that look alike do not sound alike. */
function sourceName(address: string): string {
  // A person can type anything here while editing.
  if (!URL.canParse(address)) return address;
  const { hostname, hash } = new URL(address);
  const page = /page=(\d+)/.exec(hash)?.[1];
  return hostname.replace(/^www\./, "") + (page ? `, ${page}` : "");
}

/** A long web address inside a sentence becomes a short link. The copied text keeps the address. */
function Sentence({ text, link }: { text: string; link: string }) {
  const pieces = text.split(/\((https:\/\/[^\s)]+)\)/);
  return pieces.map((piece, i) =>
    i % 2 ? (
      <a key={i} href={piece} target="_blank" rel="noreferrer" aria-label={`${link}: ${sourceName(piece)}`}>
        ({link})
      </a>
    ) : (
      piece
    ),
  );
}
