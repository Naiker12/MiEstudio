"use client";

import { useEffect, useState } from "react";

export function Typewriter({ text, speed = 25 }: { text: string; speed?: number }) {
  const [state, setState] = useState({ text, n: 0 });
  const count = state.text === text ? state.n : 0;

  useEffect(() => {
    const id = setInterval(() => {
      setState((prev) => {
        const current = prev.text === text ? prev.n : 0;
        if (current >= text.length) {
          clearInterval(id);
          return prev.text === text ? prev : { text, n: current };
        }
        return { text, n: current + 1 };
      });
    }, speed);
    return () => clearInterval(id);
  }, [text, speed]);

  return <span aria-label={text}>{text.slice(0, count)}</span>;
}
