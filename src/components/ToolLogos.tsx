import type { ReactNode } from "react";
import { Unbounded } from "next/font/google";
import { links } from "@/lib/site";
import { toolBrandPaths as p } from "./toolBrandPaths";

// Each supported tool drawn as its own brand lockup: mark plus official wordmark, in the versions
// made for dark backgrounds. Sizes are in em so the lockups scale with the headline around them.
// ChatGPT has no vector wordmark available, so its name is set in the page's own type.
// Grok Build is Cursor's new name (Nov 30, 2026); it keeps Cursor's mark. Until an official wordmark
// ships, the name is set in Unbounded, the closest free match to the Cursor wordmark's letters.
// public/brand/antigravity.svg is the same package's antigravity-color.svg.

const grokBuildType = Unbounded({ subsets: ["latin"], weight: "500" });

type Shape = { d: string; fill?: string };

function Mark({ viewBox, height, shapes, children }: { viewBox: string; height: string; shapes: Shape[]; children?: ReactNode }) {
  return (
    <svg viewBox={viewBox} style={{ height, width: "auto" }} className="tool-lockup-svg" fill="currentColor" fillRule="evenodd" aria-hidden="true" focusable="false">
      {children}
      {shapes.map((shape) => (
        <path key={shape.d.slice(0, 24)} d={shape.d} fill={shape.fill} clipRule="evenodd" />
      ))}
    </svg>
  );
}

const lockups = {
  claudeCode: (
    <span className="tool-lockup" style={{ color: "#D97757" }}>
      <Mark viewBox="0 5 24 15" height="0.68em" shapes={[{ d: p.claudeCodeMark }]} />
      <Mark viewBox="2 0 52 24" height="1em" shapes={[{ d: p.claudeCodeWordmark }]} />
    </span>
  ),
  codex: (
    <span className="tool-lockup">
      <Mark
        viewBox="0 0 24 24"
        height="0.8em"
        shapes={[
          { d: p.codexTile, fill: "#fff" },
          { d: p.codexCloud, fill: "url(#codex-cloud-gradient)" },
        ]}
      >
        <defs>
          <linearGradient id="codex-cloud-gradient" gradientUnits="userSpaceOnUse" x1="12" x2="12" y1="3" y2="21">
            <stop stopColor="#B1A7FF" />
            <stop offset=".5" stopColor="#7A9DFF" />
            <stop offset="1" stopColor="#3941FF" />
          </linearGradient>
        </defs>
      </Mark>
      <Mark viewBox="2 1 86.9 22" height="0.74em" shapes={[{ d: p.codexWordmark }]} />
    </span>
  ),
  grokBuild: (
    <span className="tool-lockup">
      <Mark viewBox="1.47 0 21.05 24" height="0.8em" shapes={[{ d: p.cursorMark }]} />
      <span className={grokBuildType.className} style={{ fontSize: "0.72em", textTransform: "uppercase", letterSpacing: "-0.01em" }}>
        Grok Build
      </span>
    </span>
  ),
  antigravity: (
    <span className="tool-lockup">
      {/* The color mark relies on masks and blur filters, so it ships as a file rather than inline paths. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={links.antigravityMark} alt="" className="tool-lockup-svg" style={{ height: "0.8em", width: "0.8em" }} />
      <Mark viewBox="2 2 170.22 22" height="0.9em" shapes={[{ d: p.antigravityWordmark }]} />
    </span>
  ),
  chatgpt: (
    <span className="tool-lockup">
      <Mark viewBox="0 0 24 24" height="0.8em" shapes={[{ d: p.openaiMark }]} />
      ChatGPT
    </span>
  ),
} as const;

export type ToolName = keyof typeof lockups;

export function ToolLockup({ tool }: { tool: ToolName }) {
  return lockups[tool];
}
