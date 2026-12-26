"use client";

import { motion, useReducedMotion } from "motion/react";

export function BlurReveal({ src, alt }: { src: string; alt: string }) {
  const reduce = useReducedMotion();
  return (
    <motion.img
      key={src}
      src={src}
      alt={alt}
      initial={reduce ? false : { opacity: 0, filter: "blur(18px)", scale: 1.03 }}
      animate={{ opacity: 1, filter: "blur(0px)", scale: 1 }}
      transition={{ duration: 0.6, ease: "easeOut" }}
      className="h-full w-full rounded-card object-cover"
    />
  );
}
