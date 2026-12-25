"use client";

import { EMIGRATE_URL, HELPLINE, MADAD_URL } from "@/lib/next-steps";
import { PhoneIcon } from "./icons";
import { useLanguage } from "./language";
import styles from "./next-steps.module.css";

/** Where to ask for help. Official Government of India contacts only; no advice about the contract itself. */
export function NextSteps() {
  const { t } = useLanguage();
  const copy = t.nextSteps;
  const portals = [
    { ...copy.madad, url: MADAD_URL },
    { ...copy.emigrate, url: EMIGRATE_URL },
  ];

  return (
    <section className={styles.steps} data-testid="next-steps">
      <div className={styles.top}>
        <h2 className={styles.title}>{copy.title}</h2>
        <p className="lead">{copy.intro}</p>
      </div>
      <div>
        <h3 className={styles.contactsTitle}>{copy.contactsTitle}</h3>
        <ul className={styles.contacts}>
          <li>
            <h4>{copy.helpline.name}</h4>
            <p>{copy.helpline.text}</p>
            <a className={`button primary ${styles.call}`} href={`tel:${HELPLINE.tollFreeDial}`}>
              <PhoneIcon />
              {copy.call} {HELPLINE.tollFree}
            </a>
            <p>
              {copy.helpline.overseas}{" "}
              <a className={styles.link} href={`tel:${HELPLINE.overseasDial}`}>
                {HELPLINE.overseas}
              </a>
            </p>
          </li>
          {portals.map(({ name, text, url }) => (
            <li key={url}>
              <h4>{name}</h4>
              <p>{text}</p>
              <a className={styles.link} href={url} target="_blank" rel="noreferrer">
                {copy.open} {new URL(url).host.replace("www.", "")}
              </a>
            </li>
          ))}
        </ul>
        <p className={styles.checked}>
          {copy.checked} {copy.notLegal}
        </p>
      </div>
    </section>
  );
}
