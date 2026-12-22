import styles from "./flat-fox.module.css";

/** The logo's head without the holes for the eyes. */
const HEAD =
  "M16 11.4C17.5 11.4 18.9 10.9 19.8 9.7L25.2 2.1C25.9 1.1 27.2 1.4 27.5 2.5C28.7 6.4 29.1 10 28.4 13.6C28.8 15.4 29.7 16.8 31 18.4C31.7 19.3 31.2 20.2 30.2 20.4C25.8 21.4 22.6 22.8 20.3 26.3C18.9 28.5 18 30.8 16 30.8C14 30.8 13.1 28.5 11.7 26.3C9.4 22.8 6.2 21.4 1.8 20.4C0.8 20.2 0.3 19.3 1 18.4C2.3 16.8 3.2 15.4 3.6 13.6C2.9 10 3.3 6.4 4.5 2.5C4.8 1.4 6.1 1.1 6.8 2.1L12.2 9.7C13.1 10.9 14.5 11.4 16 11.4Z";
const EYE_RIGHT =
  "M18.98 18.83C18.62 17.85 19.59 16.06 21.35 15.41C23.11 14.77 25.01 15.52 25.37 16.51C25.65 17.29 24.28 17.97 22.51 18.61C20.75 19.25 19.26 19.61 18.98 18.83Z";
const EYE_LEFT =
  "M13.02 18.83C13.38 17.85 12.41 16.06 10.65 15.41C8.89 14.77 6.99 15.52 6.63 16.51C6.35 17.29 7.72 17.97 9.49 18.61C11.25 19.25 12.74 19.61 13.02 18.83Z";

/** One sheet, 15 by 19, with its lines and the light that reads it. */
function Paper({ className }: { className: string }) {
  return (
    <g className={className}>
      <rect width="15" height="19" rx="1.2" fill="var(--white)" stroke="var(--night-near)" strokeWidth="1.1" />
      <rect x="2" y="2.4" width="6" height="1.5" rx="0.75" fill="var(--cobalt)" />
      {[6, 8.4, 10.8, 13.2, 15.6].map((y, i) => (
        <rect key={y} x="2" y={y} width={i % 2 ? 8.5 : 11} height="1.1" rx="0.55" fill="var(--sky-line)" />
      ))}
      <rect className={styles.light} x="0.8" y="1.8" width="13.4" height="2.6" rx="0.8" fill="var(--amber)" />
    </g>
  );
}

/** The detective from the home page, drawn flat like the logo. It reads two papers in turn while a check runs. */
export function FlatFox({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="-7 -1 46 52" aria-hidden="true">
      <g className={styles.head}>
        <path d={HEAD} fill="var(--white)" />
        {/* Dark ear tips */}
        <path d="M27.5 2.5C27.2 1.4 25.9 1.1 25.2 2.1L22.9 5.3L28.3 6.2C28.1 4.9 27.9 3.7 27.5 2.5ZM4.5 2.5C4.8 1.4 6.1 1.1 6.8 2.1L9.1 5.3L3.7 6.2C3.9 4.9 4.1 3.7 4.5 2.5Z" fill="var(--cobalt)" />
        {/* Nose */}
        <path d="M13.6 28.7C14.3 29.9 14.9 30.8 16 30.8C17.1 30.8 17.7 29.9 18.4 28.7C17 28 15 28 13.6 28.7Z" fill="var(--grey)" />
        <path d={EYE_LEFT} fill="var(--amber)" />
        <path d={EYE_RIGHT} fill="var(--amber)" />
        <g className={styles.pupils} fill="var(--night)">
          <ellipse cx="10" cy="17" rx="0.75" ry="1.5" />
          <ellipse cx="22" cy="17" rx="0.75" ry="1.5" />
        </g>
        {/* Hat: crown, band, brim */}
        <path d="M9.6 10.5L10.6 3.7C10.9 1.9 12.6 1.3 14 2.1C15.3 2.8 16.7 2.8 18 2.1C19.4 1.3 21.1 1.9 21.4 3.7L22.4 10.5Z" fill="var(--amber)" />
        <path d="M9.95 8.1L9.5 11H22.5L22.05 8.1C18 9.1 14 9.1 9.95 8.1Z" fill="var(--night-near)" />
        <path d="M2.2 10.9C2.2 9.7 4.5 9.9 9.4 10.5C13.8 11 18.2 11 22.6 10.5C27.5 9.9 29.8 9.7 29.8 10.9C29.8 12.6 23.6 13.9 16 13.9C8.4 13.9 2.2 12.6 2.2 10.9Z" fill="var(--amber)" />
      </g>
      <g transform="translate(-2.4 28.6) rotate(-7)">
        <Paper className={styles.offer} />
      </g>
      <g transform="translate(19.4 26.8) rotate(7)">
        <Paper className={styles.contract} />
      </g>
      {/* Paws */}
      <g fill="var(--cobalt)" stroke="var(--night-near)" strokeWidth="0.9">
        <rect x="-3.4" y="38.2" width="5" height="3.4" rx="1.7" transform="rotate(-12 -1 40)" />
        <rect x="30.4" y="38.2" width="5" height="3.4" rx="1.7" transform="rotate(12 33 40)" />
      </g>
    </svg>
  );
}
