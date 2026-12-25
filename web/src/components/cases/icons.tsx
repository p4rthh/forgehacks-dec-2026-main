/** Two more line drawings in the style of components/icons.tsx. Words always stand beside them. */
const frame = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2.25,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const;

export const LockIcon = () => (
  <svg {...frame}>
    <path d="M5.5 10.5h13v9.5h-13zM8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" />
  </svg>
);
export const PeopleIcon = () => (
  <svg {...frame}>
    <path d="M9 11.5a3.25 3.25 0 1 0 0-6.5 3.25 3.25 0 0 0 0 6.5zM3 19.5c.4-3.4 2.8-5 6-5s5.6 1.6 6 5M16 5.3a3.25 3.25 0 0 1 0 6M18 14.9c1.7.7 2.7 2.2 3 4.6" />
  </svg>
);
