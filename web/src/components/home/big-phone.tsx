import { useId } from "react";
import { useLanguage } from "@/components/language";
import { look } from "@/fox/story/script";
import styles from "./big-phone.module.css";

type Props = {
  /** A picture of this moment. Without it the story moves the phone. */
  at?: number;
};

/**
 * The phone the fox plays its part on: a chat, then a made-up app, with one thing on it at a time. What moves, when and
 * where is in src/fox/story/script.ts. For the eye only: the same is told in words beside it.
 */
export function BigPhone({ at }: Props) {
  const { t } = useLanguage();
  const { film } = t.home;
  const part = (name: string) => ({ "data-part": name, style: at === undefined ? undefined : look(name, at) });

  return (
    <div className={styles.phone} data-phone={at === undefined || undefined} aria-hidden="true">
      <i className={styles.light} />
      <div className={styles.tilt} data-tilt>
        <i className={styles.side} />
        <i className={styles.keys} />
        <div className={styles.rim} />
        <div className={styles.glass}>
          {/* 1. A chat of our own drawing. */}
          <div className={styles.chat} {...part("chat")}>
            <div className={styles.contact}>
              <svg viewBox="0 0 24 24" className={styles.back}>
                <path d="M14.5 5l-7 7 7 7" />
              </svg>
              <span className={styles.avatar}>{film.friend.slice(0, 1)}</span>
              <span className={styles.name}>{film.friend}</span>
            </div>
            <div className={styles.dots} {...part("dots")}>
              {[0, 1, 2].map((i) => (
                <i key={i} {...part(`dot${i}`)} />
              ))}
            </div>
            <div className={styles.asks} {...part("asks")}>
              <span>{film.asks}</span>
            </div>
            <div className={styles.field} />
            <div className={styles.send} {...part("send")}>
              <svg viewBox="0 0 24 24">
                <path d="M4.2 4.4L21 12 4.2 19.6l2-6.3L14 12l-7.8-1.3z" />
              </svg>
            </div>
          </div>

          {/* SameDeal: the logo at the top, and what is being checked. */}
          <div className={styles.app} {...part("app")}>
            <Top name={t.appName} part={part} />
          </div>

          <div className={styles.bubble} {...part("bubble")}>
            <div className={styles.weight} {...part("weight")}>
            <i className={styles.green} {...part("green")}>
              <i className={styles.tail} {...part("tail")} />
            </i>
            <i className={styles.caret} {...part("caret")} />
            {film.offer.map((line, i) => (
              <span key={i} {...part(`line${i}`)}>
                {line}
              </span>
            ))}
            <span className={styles.time} {...part("time")}>
              10:12
              <svg viewBox="0 0 30 18">
                <path d={TICKS} />
                <path d={TICKS} {...part("seen")} data-seen />
              </svg>
            </span>
            </div>
          </div>

          <div className={styles.paper} {...part("paper")}>
            <Sheet />
            <div className={styles.inked} {...part("inked")}>
              <Sheet />
            </div>
            <i className={styles.edge} {...part("edge")} />
            <i className={styles.fold} />
            <div className={styles.tick} {...part("tick")}>
              <svg viewBox="0 0 24 24">
                <path d="M6.6 12.7l3.7 3.7 7.2-8.4" />
              </svg>
            </div>
          </div>

          <div className={styles.result} {...part("result")}>
            <Top name={t.appName} part={part} />
            <div className={styles.change}>
              <span className={styles.what} {...part("payWhat")}>{film.pay}</span>
              <span className={styles.was} {...part("payWas")}>
                2,200
                <i {...part("payStrike")} />
              </span>
              <span className={styles.is}>
                <i className={styles.lit} {...part("payLit")} />
                <span className={styles.pay} {...part("pay")}>
                  <b>
                    <Digit rolls="21" {...part("digit0")} />,<Digit rolls="2109876" {...part("digit1")} />00
                  </b>
                  <small>SAR</small>
                </span>
              </span>
            </div>
            <div className={styles.change} data-second>
              <span className={styles.what} {...part("feeWhat")}>{film.fee}</span>
              <span className={styles.was} {...part("feeWas")}>
                {film.noFees}
                <i {...part("feeStrike")} />
              </span>
              <span className={styles.is} {...part("feeIs")}>
                <i className={styles.lit} />
                <b>65,000</b>
                <small>INR</small>
              </span>
            </div>
          </div>

          <i className={styles.touch} {...part("touch")} />
          <i className={styles.shine} data-shine />
          <i className={styles.camera} />
        </div>
      </div>
    </div>
  );
}

const TICKS = "M2 9.8l4.4 4.4L15.6 4M12.6 12.6l1.6 1.6L23.8 4";

type Moving = { "data-part": string; style?: object };

const Top = ({ name, part }: { name: string; part: (name: string) => Moving }) => (
  <div className={styles.top}>
    <Face part={part} />
    <span>{name}</span>
  </div>
);

/** The head and the eyes of the SameDeal mark (src/components/mark.tsx), apart, so that the eyes can move. */
const HEAD =
  "M16 11.4C17.5 11.4 18.9 10.9 19.8 9.7L25.2 2.1C25.9 1.1 27.2 1.4 27.5 2.5C28.7 6.4 29.1 10 28.4 13.6C28.8 15.4 29.7 16.8 31 18.4C31.7 19.3 31.2 20.2 30.2 20.4C25.8 21.4 22.6 22.8 20.3 26.3C18.9 28.5 18 30.8 16 30.8C14 30.8 13.1 28.5 11.7 26.3C9.4 22.8 6.2 21.4 1.8 20.4C0.8 20.2 0.3 19.3 1 18.4C2.3 16.8 3.2 15.4 3.6 13.6C2.9 10 3.3 6.4 4.5 2.5C4.8 1.4 6.1 1.1 6.8 2.1L12.2 9.7C13.1 10.9 14.5 11.4 16 11.4Z";
const EYES =
  "M18.98 18.83C18.62 17.85 19.59 16.06 21.35 15.41C23.11 14.77 25.01 15.52 25.37 16.51C25.65 17.29 24.28 17.97 22.51 18.61C20.75 19.25 19.26 19.61 18.98 18.83ZM13.02 18.83C13.38 17.85 12.41 16.06 10.65 15.41C8.89 14.77 6.99 15.52 6.63 16.51C6.35 17.29 7.72 17.97 9.49 18.61C11.25 19.25 12.74 19.61 13.02 18.83Z";
function Face({ part }: { part: (name: string) => Moving }) {
  const id = useId();
  return (
    <svg viewBox="0 0 32 32" className={styles.logo}>
      <clipPath id={id}>
        <path d={EYES} />
      </clipPath>
      <path d={HEAD} />
      <g clipPath={`url(#${id})`}>
        <path d={EYES} data-hole />
        <g {...part("pupils")}>
          <circle cx="21.9" cy="17.1" r="1.25" />
          <circle cx="10.1" cy="17.1" r="1.25" />
        </g>
        {/* Lids, sloping down to the nose. */}
        <path d="M4 8H28V13.6L16 17.9 4 13.6Z" {...part("lids")} />
      </g>
    </svg>
  );
}

const Sheet = () => (
  <div className={styles.sheet}>
    <b>PDF</b>
    {[92, 78, 88, 60, 84, 46].map((wide, i) => (
      <i key={i} style={{ width: `${wide}%` }} />
    ))}
  </div>
);

/** One digit that runs through these, like a counter. */
const Digit = ({ rolls, ...moving }: { rolls: string } & Moving) => (
  <span className={styles.digit}>
    <span {...moving}>
      {[...rolls].map((d) => (
        <span key={d}>{d}</span>
      ))}
    </span>
  </span>
);
