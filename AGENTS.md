## Layout

This repo holds two things. The skill lives in `plugins/second-look/skills/second-look/`, starting from `SKILL.md`, and `install.sh` installs it. The website lives in `src/`, built with Next.js and deployed to GitHub Pages. The Next.js notes below apply only to `src/`.

## Asking the author questions

Ask one question per message. When several decisions are open, ask the one that blocks the most work, wait for the answer, then ask the next. Don't end a reply with a numbered list of questions. Give a recommended answer with the question when you have one. When the answer is a number the author may not know offhand, give a typical range and say where it comes from, measured or estimated.

## Keep every surface in step

A change that affects what Second Look does, says or looks like is finished only when every surface below agrees with it. Before you report work as done, check each surface the change touches, update the ones that drifted, and name any you left and why. In the same pass, fix or report any other drift you see on those surfaces.

The product is the source of truth: `SKILL.md`, the scripts and `report-template.html`. Marketing follows it. If a surface promises something the product doesn't do, change the copy or raise it with the user. Never leave the promise in place, and never add product behavior just to make the copy true.

| Surface | Where | Notes |
|---|---|---|
| Skill | `plugins/second-look/skills/second-look/SKILL.md`, `references/design-system.md`, `scripts/`, `install.sh` | The `description` in the `SKILL.md` frontmatter is also marketing copy |
| Report template | `plugins/second-look/skills/second-look/report-template.html` | Also the sample report: `src/app/sample-report.html/route.ts` reads this file and serves it at `/sample-report.html`. No second copy exists, so never add one |
| Landing page | `src/components/`, metadata in `src/app/layout.tsx` | `Hero.tsx` links to `/sample-report.html` through `public/sample-report-preview.png`, a hand-kept screenshot of the report's Overview: retake it when the Overview changes. `Faq.tsx` is a hand-kept copy of the README FAQ and doesn't update itself |
| GitHub README | `README.md` | Repeats the tool table, schedule table, install steps, privacy and FAQ |
| GitHub About box | Outside the repo. Read with `gh repo view --json description,homepageUrl`, change with `gh repo edit` | Ask before changing it, because it's public |
| Plugin listings | `plugins/second-look/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | |
| Release zip | `second-look.zip` on the latest GitHub release, linked from the README's claude.ai install | Holds a copy of the skill from release day. See "Shipping" |
| Word list | `GLOSSARY.md` | The report's words and the ones to avoid |

Scenario previews live only in `tests/report-scenarios.mjs`. Run `node tests/report-scenarios.mjs` to generate them in a temp folder. Never move the previews into `src/`, `public/`, or the skill folder. The live sample report stays the single full-history sample.

To check a generated report without opening it by hand, run `node tests/report-render-check.mjs <report.html>` (no path checks every scenario): it screenshots each page to a temp folder, fails on browser errors, empty charts or tables and a date in the tab title, and says whether the installed skill in `~/.agents/skills/second-look` is behind the repo.

These must match everywhere they appear:

- The product name, always title case: Second Look. Paths, commands and the skill id stay `second-look`, and the wordmark artwork stays as drawn
- The one-line description: "Second Look reviews your AI sessions across your apps, finds recurring patterns, and makes recommendations to try."
- The supported tools, and what each one reads and can do
- The report's part names, sections and what a finding contains
- Review cadence and time windows
- Install commands
- Privacy claims
- Sample data that appears on more than one surface

## Shipping

Ship changes to `plugins/second-look/skills/second-look/` or `README.md` through a pull request against `main`, never a direct push. List the changed files in the description, and merge only when the author says to. Before pushing anything else straight to `main`, say which files will go.

`second-look.zip` packs everything under `plugins/second-look/skills/second-look/`. Only changes in that folder can make the release zip out of date.

When shipping changed skill contents, increment the integer in the skill’s `revision.json` and describe a concrete user benefit. This manifest lets reviews detect changes on main even between tagged releases.

Pushing `report-template.html` updates the live sample report even without a release. A push that touches none of the paths in `.github/workflows/deploy-pages.yml` (a README-only change, for example) runs no deploy, which is expected. When you report a ship, state in one line, as a fact and without asking, whether that folder differs from the latest release tag (`git diff --name-only <tag> HEAD -- plugins/second-look/skills/second-look/`), so the author can see what the next release will carry.

## Data visualization design practice

Use as few colors as the information needs, within one chart and across a group of charts. Directly labeled bars in separate rows and independently labeled single-series charts generally use one color. In Second Look, prioritize pink for these charts; reuse the existing pink chart token. Use additional hues when they help readers distinguish overlapping or stacked categories, with a clear legend or direct series labels. Keep categorical assignments stable where colors carry that meaning. Do not add outlines, hatch patterns or line underlays to separate chart colors.

Do not add a persistent “View chart data” link or disclosure to every visualization by default. Add separate data access only when a clear user need calls for it. Keep essential values accessible through direct labels, accessible tooltips or equivalent screen-reader data. This applies across chart types and screens.

Show one existing canvas preview for a proposed visual change, then apply it to all matching screens after the author approves. The pink-first direction is approved and applied across the launched canvas page. The report source uses the same pink-first rule; keep the canvas, template, design guidance and release zip in step when changing it.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
