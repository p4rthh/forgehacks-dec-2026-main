/**
 * The SameDeal mark: a fox's head, in one colour. The eyes are holes, so it works on any ground.
 * src/app/icon.svg is the same drawing for the browser tab: change both together.
 */
const FOX_HEAD =
  "M16 11.4C17.5 11.4 18.9 10.9 19.8 9.7L25.2 2.1C25.9 1.1 27.2 1.4 27.5 2.5C28.7 6.4 29.1 10 28.4 13.6C28.8 15.4 29.7 16.8 31 18.4C31.7 19.3 31.2 20.2 30.2 20.4C25.8 21.4 22.6 22.8 20.3 26.3C18.9 28.5 18 30.8 16 30.8C14 30.8 13.1 28.5 11.7 26.3C9.4 22.8 6.2 21.4 1.8 20.4C0.8 20.2 0.3 19.3 1 18.4C2.3 16.8 3.2 15.4 3.6 13.6C2.9 10 3.3 6.4 4.5 2.5C4.8 1.4 6.1 1.1 6.8 2.1L12.2 9.7C13.1 10.9 14.5 11.4 16 11.4ZM18.98 18.83C18.62 17.85 19.59 16.06 21.35 15.41C23.11 14.77 25.01 15.52 25.37 16.51C25.65 17.29 24.28 17.97 22.51 18.61C20.75 19.25 19.26 19.61 18.98 18.83ZM13.02 18.83C13.38 17.85 12.41 16.06 10.65 15.41C8.89 14.77 6.99 15.52 6.63 16.51C6.35 17.29 7.72 17.97 9.49 18.61C11.25 19.25 12.74 19.61 13.02 18.83Z";

export function Mark({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 32 32" aria-hidden="true">
      <path d={FOX_HEAD} fill="currentColor" fillRule="evenodd" />
    </svg>
  );
}
