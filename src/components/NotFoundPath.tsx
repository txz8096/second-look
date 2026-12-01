"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => {};
const browserPath = () => window.location.pathname;
const staticPath = () => "";

export function NotFoundPath({ home, sampleReport }: { home: string; sampleReport: string }) {
  const pathname = useSyncExternalStore(subscribe, browserPath, staticPath);
  const requestedSlug = pathname.replace(/\/$/, "").replace(/\.html$/, "");
  const isSampleReportVariant =
    requestedSlug === sampleReport.replace(/\.html$/, "") ||
    requestedSlug === `${home}sampel-report`;

  if (!pathname) return null;

  return (
    <dl className="mt-1 flex flex-col gap-3 rounded-lg border border-white/10 bg-[#0a0a0a] px-4 py-3 font-code text-[13px] leading-normal lg:gap-2">
      <div className="grid lg:grid-cols-[5.5rem_minmax(0,1fr)] lg:items-baseline lg:gap-3">
        <dt className="text-[#8a8a8a]">Requested</dt>
        <dd className="break-all text-[#ff8f85] line-through">{pathname}</dd>
      </div>
      {isSampleReportVariant && (
        <div className="grid border-t border-white/10 pt-2 lg:grid-cols-[5.5rem_minmax(0,1fr)] lg:items-baseline lg:gap-3">
          <dt className="text-[#8a8a8a]">Closest</dt>
          <dd className="break-all text-[#7fd1a1]">
            <a href={sampleReport} className="underline-offset-4 hover:underline">{sampleReport}</a>
          </dd>
        </div>
      )}
    </dl>
  );
}
