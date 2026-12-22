"use client";

import { useState, type FormEvent } from "react";
import { CheckIcon, CopyIcon } from "@/components/icons";
import { useLanguage } from "@/components/language";
import type { Lang } from "@/copy";
import type { Brief } from "@/lib/brief";
import styles from "./case.module.css";

/** One section as text, a line for each sentence, so it can be edited like a note. */
type Part = { id: string; title: string; text: string };

function partsOf(brief: Brief, lang: Lang): Part[] {
  return brief.sections.map((s) => ({ id: s.id, title: s.title[lang], text: s.lines[lang].join("\n") }));
}
const linesOf = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);

/**
 * The draft brief: read it, change it, approve it, copy it. It is kept on this screen only, and nothing here can
 * send it. Any change after approval makes it a draft again.
 */
export function BriefEditor({ brief }: { brief: Brief | null }) {
  const { lang, t } = useLanguage();
  const copy = t.cases.brief;
  const [parts, setParts] = useState(() => (brief ? partsOf(brief, lang) : []));
  const [editing, setEditing] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [approvedBy, setApprovedBy] = useState<string | null>(null);
  const [needsName, setNeedsName] = useState(false);
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);

  if (!brief) return <p className={`card ${styles.noBrief}`}>{copy.none}</p>;

  function edit(id: string, text: string) {
    setParts(parts.map((p) => (p.id === id ? { ...p, text } : p)));
    setApprovedBy(null);
    setCopied(null);
  }

  function approve(event: FormEvent) {
    event.preventDefault();
    setNeedsName(!name.trim());
    if (!name.trim()) return;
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
              aria-describedby={`part-${part.id}`}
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
              className="input"
              value={name}
              autoComplete="name"
              aria-invalid={needsName || undefined}
              onChange={(e) => {
                setName(e.target.value);
                setNeedsName(false);
              }}
            />
          </label>
          <div role="alert">{needsName && <p className="error">{copy.nameNeeded}</p>}</div>
          <button type="submit" className="button primary">
            <CheckIcon />
            {copy.approve}
          </button>
        </form>
      ) : (
        <div className={styles.approve}>
          <button type="button" className="button primary" onClick={copyText}>
            <CopyIcon />
            {copied === "yes" ? copy.copied : copy.copy}
          </button>
          <div role="alert">{copied === "failed" && <p className="error">{copy.copyFailed}</p>}</div>
        </div>
      )}
      <p className="muted">{copy.notSent}</p>
    </div>
  );
}

/** A long web address inside a sentence becomes a short link. The copied text keeps the address. */
function Sentence({ text, link }: { text: string; link: string }) {
  const pieces = text.split(/\((https:\/\/[^\s)]+)\)/);
  return pieces.map((piece, i) =>
    i % 2 ? (
      <a key={i} href={piece} target="_blank" rel="noreferrer">
        ({link})
      </a>
    ) : (
      piece
    ),
  );
}
