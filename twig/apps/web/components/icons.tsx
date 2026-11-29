// Line icons on lucide's 24px grid with a 1.5 stroke (from recruit), inline so no icon library is needed.
const base = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;

export const ArrowUp = () => (
  <svg {...base} width={20} height={20}>
    <path d="M12 19V5M5 12l7-7 7 7" />
  </svg>
);
export const Square = () => (
  <svg {...base} width={14} height={14} fill="currentColor">
    <rect x="5" y="5" width="14" height="14" rx="2" />
  </svg>
);
export const Plus = () => (
  <svg {...base}>
    <path d="M12 5v14M5 12h14" />
  </svg>
);
export const ChevronLeft = () => (
  <svg {...base} width={14} height={14}>
    <path d="M15 18l-6-6 6-6" />
  </svg>
);
