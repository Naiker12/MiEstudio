"use client";

import { motion } from "motion/react";

export function ProgressRing({ done, total }: { done: number; total: number }) {
  return (
    <div className="relative size-14">
      <svg viewBox="0 0 40 40" className="-rotate-90">
        <circle
          cx="20"
          cy="20"
          r="17"
          fill="none"
          strokeWidth="3"
          className="stroke-surface"
        />
        <motion.circle
          cx="20"
          cy="20"
          r="17"
          fill="none"
          strokeWidth="3"
          strokeLinecap="round"
          className="stroke-lime"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: total ? done / total : 0 }}
        />
      </svg>
      <span className="absolute inset-0 grid place-items-center text-sm font-medium text-ink">
        {done}/{total}
      </span>
    </div>
  );
}
