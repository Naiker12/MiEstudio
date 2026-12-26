"use client";

import { motion } from "motion/react";
import { Play } from "lucide-react";

const DECK_TRANSFORMS = [
  { rotate: -14, x: -24, y: 8, bg: "bg-pink-strong/70" },
  { rotate: -5, x: -8, y: 2, bg: "bg-lavender/80" },
  { rotate: 6, x: 10, y: 0, bg: "bg-cream" },
  { rotate: 16, x: 26, y: 10, bg: "bg-lime" },
] as const;

export function FileDeckPreview({
  count = 3,
  x,
  y,
}: {
  count?: number;
  x?: number;
  y?: number;
}) {
  const shown = Math.max(1, Math.min(4, count));
  const cards = DECK_TRANSFORMS.slice(0, shown);

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.7 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.7 }}
      transition={{ duration: 0.16 }}
      style={
        x !== undefined && y !== undefined
          ? { left: x, top: y }
          : undefined
      }
      className="pointer-events-none fixed z-50 -translate-x-1/2 -translate-y-1/2"
      aria-hidden="true"
    >
      <div className="relative h-24 w-28">
        {cards.map((card, i) => (
          <div
            key={i}
            style={{
              transform: `translate(${card.x}px, ${card.y}px) rotate(${card.rotate}deg)`,
            }}
            className={`absolute left-1/2 top-1/2 -ml-7 -mt-10 flex h-20 w-14 flex-col items-center justify-center rounded-xl border border-ink/15 shadow-lg ${card.bg}`}
          >
            <span className="grid size-6 place-items-center rounded-full bg-ink/80 text-cream">
              <Play className="size-3 fill-current" />
            </span>
          </div>
        ))}
        {count > 1 && (
          <span className="absolute -right-2 -top-2 grid size-6 place-items-center rounded-full bg-ink text-xs font-semibold text-cream shadow">
            {count}
          </span>
        )}
      </div>
    </motion.div>
  );
}
