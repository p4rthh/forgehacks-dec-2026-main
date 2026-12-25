import type { ReactNode } from "react";

/** Small line drawings, all in the current text colour. Decoration only: words always stand beside them. */
function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.25"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export const MenuIcon = () => <Icon><path d="M4 8h16M4 16h16" /></Icon>;
export const CloseIcon = () => <Icon><path d="M6 6l12 12M18 6L6 18" /></Icon>;
export const ArrowIcon = () => <Icon><path d="M4 12h15M13 6l6 6-6 6" /></Icon>;
export const ChevronIcon = () => <Icon><path d="M6 9.5l6 6 6-6" /></Icon>;
export const EqualsIcon = () => <Icon><path d="M6 9h12M6 15h12" /></Icon>;
export const QuestionIcon = () => <Icon><path d="M8.5 8.7a3.6 3.6 0 1 1 5 3.6c-1 .5-1.5 1.2-1.5 2.4M12 18.6v.01" /></Icon>;
export const GapIcon = () => <Icon><path d="M5 12h3M16 12h3M10.7 12h2.6" /></Icon>;
export const CameraIcon = () => <Icon><path d="M4 8h3.5L9 5.5h6L16.5 8H20v11H4zM12 16.5a3.25 3.25 0 1 0 0-6.5 3.25 3.25 0 0 0 0 6.5z" /></Icon>;
export const FileIcon = () => <Icon><path d="M6 3.5h8l4 4v13H6zM14 3.5v4h4M9 12.5h6M9 16.5h4" /></Icon>;
export const PhoneIcon = () => <Icon><path d="M6 3.5h3.5l1.5 4.5-2.2 1.6a12 12 0 0 0 5.6 5.6l1.6-2.2 4.5 1.5V18a2.5 2.5 0 0 1-2.5 2.5A15.5 15.5 0 0 1 3.5 6 2.5 2.5 0 0 1 6 3.5z" /></Icon>;
export const ShareIcon = () => <Icon><path d="M12 15V4M8 7.5L12 3.5l4 4M5 12v8h14v-8" /></Icon>;
export const CopyIcon = () => <Icon><path d="M9 9h11v11H9zM5.5 15H4V4h11v1.5" /></Icon>;
export const PrintIcon = () => <Icon><path d="M7 9V4h10v5M7 17H4V9h16v8h-3M7 14h10v6.5H7z" /></Icon>;
export const CheckIcon = () => <Icon><path d="M5 12.5l4.5 4.5L19 7.5" /></Icon>;
