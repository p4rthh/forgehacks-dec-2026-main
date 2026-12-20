"use client";

import { EMIGRATE_URL, HELPLINE, MADAD_URL } from "@/lib/next-steps";
import { useLanguage } from "./language";

/** Where to ask for help. Official Government of India contacts only; no advice about the contract itself. */
export function NextSteps() {
  const { t } = useLanguage();
  const copy = t.nextSteps;

  return (
    <section className="card stack" data-testid="next-steps">
      <h2>{copy.title}</h2>
      <p>{copy.intro}</p>
      <h3>{copy.contactsTitle}</h3>
      <ul className="stack">
        <li className="stack">
          <strong>{copy.helpline.name}</strong>
          <p>{copy.helpline.text}</p>
          <p>
            <a href={`tel:${HELPLINE.tollFreeDial}`}>
              {copy.call} {HELPLINE.tollFree}
            </a>
          </p>
          <p>
            {copy.helpline.overseas} <a href={`tel:${HELPLINE.overseasDial}`}>{HELPLINE.overseas}</a>
          </p>
        </li>
        <li className="stack">
          <strong>{copy.madad.name}</strong>
          <p>{copy.madad.text}</p>
          <a href={MADAD_URL} target="_blank" rel="noreferrer">
            {copy.open} {MADAD_URL}
          </a>
        </li>
        <li className="stack">
          <strong>{copy.emigrate.name}</strong>
          <p>{copy.emigrate.text}</p>
          <a href={EMIGRATE_URL} target="_blank" rel="noreferrer">
            {copy.open} {EMIGRATE_URL}
          </a>
        </li>
      </ul>
      <p className="muted">{copy.checked}</p>
      <p className="muted">{copy.notLegal}</p>
    </section>
  );
}
