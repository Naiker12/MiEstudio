export const spring = { type: "spring", stiffness: 380, damping: 30 } as const;

export const list = {
  hidden: {},
  show: { transition: { staggerChildren: 0.035 } },
};

export const item = {
  hidden: { opacity: 0, y: 12, scale: 0.96 },
  show: { opacity: 1, y: 0, scale: 1 },
};
