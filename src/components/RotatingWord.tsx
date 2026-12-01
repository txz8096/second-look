"use client";

import { useEffect, useState, type ReactNode } from "react";

const HOLD_MS = 2500;
const PUSH_MS = 600;

export type RotatingItem = { id: string; content: ReactNode };

// Cycles through `items` in one slot: the current one pushes up and out as the next rises in.
// Every item shares one grid cell, so the slot keeps the widest item's width and the line never reflows.
// Screen readers get the full list once, from `label`; under reduced motion the first item stays put.
export function RotatingWord({ items, label }: { items: readonly RotatingItem[]; label: string }) {
  const [step, setStep] = useState(0);
  const active = step % items.length;
  const leaving = step > 0 ? (step - 1) % items.length : null;

  useEffect(() => {
    if (items.length < 2 || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => setStep((current) => current + 1), HOLD_MS + PUSH_MS);
    return () => window.clearInterval(timer);
  }, [items.length]);

  return (
    <>
      <span className="sr-only">{label}</span>
      <span className="rotating-word" aria-hidden="true">
        {items.map((item, index) => (
          <span
            key={item.id}
            className="rotating-word-item"
            data-state={index === active ? "on" : index === leaving ? "out" : undefined}
          >
            {item.content}
          </span>
        ))}
      </span>
    </>
  );
}
