import { links } from "@/lib/site";
import { CopyButton } from "./CopyButton";
import { FeatureSection, ReportExcerpt } from "./ReportExamples";

const weeklyShare = [
  { date: "Aug 31", percent: 51, tick: true },
  { date: "Sep 7", percent: 52 },
  { date: "Sep 14", percent: 53 },
  { date: "Sep 21", percent: 53 },
  { date: "Sep 28", percent: 54, tick: true },
  { date: "Oct 5", percent: 55 },
  { date: "Oct 12", percent: 56 },
  { date: "Oct 19", percent: 57 },
  { date: "Oct 26", percent: 58, tick: true },
  { date: "Nov 2", percent: 58 },
  { date: "Nov 9", percent: 59 },
  { date: "Nov 16", percent: 60 },
  { date: "Nov 23", percent: 61, tick: true },
];

// Claude Code's sample-report usage shares and the time bands with a 5-hour limit hit.
const usageBands = ["Before 9 AM", "9 AM–noon", "Noon–3 PM", "3–6 PM", "6–9 PM", "After 9 PM"];
const usageByDay = [
  { day: "Mon", shares: [1, 3, 4, 5, 2, 1], limitBands: [] },
  { day: "Tue", shares: [1, 3, 5, 9, 3, 1], limitBands: [3] },
  { day: "Wed", shares: [0, 3, 7, 10, 3, 1], limitBands: [2, 3] },
  { day: "Thu", shares: [1, 3, 4, 8, 2, 1], limitBands: [3] },
  { day: "Fri", shares: [0, 2, 3, 4, 1, 0], limitBands: [] },
  { day: "Sat", shares: [0, 1, 1, 2, 1, 1], limitBands: [] },
  { day: "Sun", shares: [0, 0, 1, 1, 1, 0], limitBands: [] },
];

const skillPrompt = 'Update my pr-review skill. Its tool table names the wrong agent. Change the two column headings to "Claude desktop (built-in browser)" and "Claude Code, Codex, Cursor and others".\nThen tell me in plain words what changed, and wait for my yes before you save it.';

const skillFindings = [
  { name: "pr-review", issue: "Names a tool that doesn’t exist.", anchor: "fix-pr-review" },
  { name: "release-notes", issue: "Still lists last quarter’s pricing tiers.", anchor: "fix-release-notes" },
  { name: "beta-feedback-synth", issue: "Says the team has 4 engineers. Your notes say 6.", anchor: "fix-beta-feedback-synth" },
];

function UsageHeatmap() {
  const hitCount = usageByDay.reduce((count, { limitBands }) => count + limitBands.length, 0);

  return (
    <figure className="flex flex-col gap-3 rounded-lg border border-white/10 p-4">
      <figcaption className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h4 className="text-sm font-semibold text-neutral-50">When your usage lands</h4>
          <p className="text-xs text-neutral-400">Claude Code usage · Nov 23–29</p>
        </div>
        <p className="text-xs font-medium text-accent">{hitCount} hits of the 5-hour limit</p>
      </figcaption>
      <div className="relative overflow-x-auto" role="region" tabIndex={0} aria-label="Usage by day and time">
        <table className="w-full min-w-[28rem] border-separate border-spacing-1 text-center text-xs tabular-nums">
          <caption className="sr-only">Share of sample Claude Code usage and 5-hour limit hits by time of day</caption>
          <thead className="text-neutral-400">
            <tr>
              <td />
              {usageBands.map(band => <th key={band} scope="col" className="py-1 font-medium">{band}</th>)}
            </tr>
          </thead>
          <tbody>
            {usageByDay.map(({ day, shares, limitBands }) => (
              <tr key={day}>
                <th scope="row" className="pr-1 text-left font-medium text-neutral-400">{day}</th>
                {shares.map((share, index) => (
                  <td
                    key={usageBands[index]}
                    className="rounded-sm bg-surface px-1 py-1 text-ink"
                    style={share ? { backgroundColor: `color-mix(in srgb, var(--color-accent) ${8 + share * 4}%, var(--color-paper))` } : undefined}
                  >
                    {share}%
                    {limitBands.includes(index) && (
                      <>
                        <span className="ml-1 inline-block size-1.5 rounded-full bg-accent align-middle" aria-hidden="true" />
                        <span className="sr-only">, 5-hour limit hit</span>
                      </>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs text-neutral-400" aria-hidden="true">
        <span className="flex items-center gap-1">
          Less usage
          <span className="h-2 w-3 rounded-sm bg-accent/15" />
          <span className="h-2 w-3 rounded-sm bg-accent/30" />
          <span className="h-2 w-3 rounded-sm bg-accent/50" />
          More usage
        </span>
        <span className="flex items-center gap-1"><span className="size-1.5 rounded-full bg-accent" />5-hour limit hit</span>
      </div>
    </figure>
  );
}

function UsageExample() {
  return (
    <ReportExcerpt title="Where does my usage go?" tone="report">
      <div className="flex flex-col gap-4 p-4 sm:p-6">
        <figure className="flex flex-col gap-2 rounded-lg border border-white/10 p-4">
          <figcaption className="flex items-center gap-3">
            <span className="font-display text-[32px] leading-none font-bold text-accent">{weeklyShare.at(-1)?.percent}%</span>
            <div>
              <h4 className="text-sm font-semibold text-neutral-50">Long-session share</h4>
              <p className="text-xs text-neutral-400">of Claude Code and Codex usage in the last 4 weeks</p>
            </div>
          </figcaption>
          <div className="grid h-24 grid-cols-[2rem_minmax(0,1fr)] gap-2">
            <div className="flex flex-col justify-between text-xs text-neutral-400" aria-hidden="true">
              <span>70%</span>
              <span>0%</span>
            </div>
            <ul aria-label="Four-week rolling long-session share by week" className="flex items-end gap-1 border-b border-white/15 sm:gap-2">
              {weeklyShare.map(({ date, percent }) => (
                <li
                  key={date}
                  className="min-w-0 flex-1 rounded-t-sm bg-accent/45 nth-last-[-n+4]:bg-accent"
                  style={{ height: `${percent / 70 * 100}%` }}
                  title={`Week of ${date}: ${percent}%`}
                >
                  <span className="sr-only">Week of {date}: {percent}%</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="flex justify-between gap-1 text-xs text-neutral-400" aria-hidden="true">
            {weeklyShare.filter(({ tick }) => tick).map(({ date }) => <span key={date}>{date}</span>)}
          </div>
        </figure>
        <UsageHeatmap />
      </div>
    </ReportExcerpt>
  );
}

function SkillsExample() {
  return (
    <ReportExcerpt title="Skills to fix" description="Three sample fixes" tone="report">
      <ul className="px-4 py-3 sm:px-6">
        {skillFindings.map(({ name, issue, anchor }, index) => (
          <li key={name} className="border-b border-rule py-3 last:border-b-0">
            <div className="flex flex-wrap items-center justify-between gap-x-4">
              <div>
                <h4 className="text-sm font-semibold text-ink">{name}</h4>
                <p className="text-sm text-text-3">{issue}</p>
              </div>
              <a
                href={`${links.sampleReport}#${anchor}`}
                aria-label={`View fix for ${name} in the sample report`}
                className="inline-flex min-h-11 items-center text-sm text-accent underline-offset-4 hover:underline"
              >
                View fix
              </a>
            </div>
            {index === 0 && (
              <div className="mt-2 flex items-center gap-4 rounded-md bg-surface p-4">
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-medium text-text-3">Paste into a new Claude Code session</p>
                  <p className="mt-1 text-sm">Update the tool table in my pr-review skill to name the correct browser tools.</p>
                </div>
                <CopyButton text={skillPrompt} label="Copy the sample pr-review fix" />
              </div>
            )}
          </li>
        ))}
      </ul>
    </ReportExcerpt>
  );
}

export function Approach() {
  return (
    <>
      <FeatureSection
        id="approach"
        title="Why do a few chats eat up so much usage?"
        description="Second Look finds what makes you hit your usage limits."
        sampleAnchor="part-1"
      >
        <UsageExample />
      </FeatureSection>
      <FeatureSection
        id="skills"
        title="Are your skills current?"
        description="Second Look checks each skill for wrong facts and broken behavior."
        sampleAnchor="fix-first"
      >
        <SkillsExample />
      </FeatureSection>
    </>
  );
}
