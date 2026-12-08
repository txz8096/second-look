# Project retro card

Status: built in MEL-166 (branch `claude/project-retro-card`), waiting on the author's review. Every decision below was made by the author in a grilling session on 2026-12-06. Building it changes the report and what Second Look says in the chat, so it is in the "Needs the author" lane: the card copy and its place in the report get a preview before anything ships.

## The short version

A new recommendation card invites the user to look back at one recent project in depth. The card only points the way. The retro itself runs in the app where the project lived: the agent reads the project's evidence first, then interviews the user one question at a time, and ends with a short retro note plus a list of changes the user approves one by one.

The existing per-project cards (Project rule, Repeat work, Goals worth retrying on a new model) each fix one pattern. This card is the only one that looks at a project end to end, including the user's own part in it: when they stepped in, what they let through without understanding, and whether the checks matched what they care about.

## 1. When the card appears

- Second Look's scripts pick the project, so two apps given the same evidence pick the same one ("Same evidence, same numbers").
- Threshold: about 10 sessions over at least 2 weeks. Both numbers are estimates, not measured; revisit after the first runs.
- Ranking among projects that pass: the most recent session first, up to five. The user picks one by number or names another. (Changed after the 2026-12-07 test: ranking by corrections produced claims like "the most of your projects" and "slowed down this past week" that didn't hold, and users remember recent projects best.)
- The card appears only when at least one project passes the threshold and is not cooling down. No qualifying project, no card.
- Cooldown: after a project has been the default, it becomes the default again only after about 10 new sessions. If the user already ran a retro (a file under `docs/retros/` in the project), the next prompt compares then and now: did friction drop, did the last changes work.
- This rule only decides whether the same project comes back. It never changes how many other recommendations appear.

## 2. The card

- It does not name the project. It invites the user to look back at a recent project.
- It sits in the Recommendations list, always last.
- It shows no saving. `SKILL.md` line 736 ("give every recommendation a saving") needs an exception for this card; it shows why the project was picked instead.
- "Open in <app>" opens the app holding most of the default project's sessions.
- Other cards for the same project still appear as usual. The retro prompt lists the findings they already cover, and the retro doesn't ask about them again.

## 3. The prompt

### First question: which project

The prompt carries Second Look's pick, its reason and 2 runner-ups, all computed by the scripts. The agent opens with a strong recommendation, for example:

> Based on Second Look's records, I suggest starting with **<project>**: 9 corrections in 18 sessions, and it wound down last week. Start here, or is there another project you'd rather look back at? Other candidates: <B>, <C>.

If the user picks another project, the agent gathers that project's evidence itself. If that project mostly lived in another app, the agent says where the fuller evidence is.

### Step 0: the agent prepares, without asking

It reads the project's session logs, git history, `CLAUDE.md`/`AGENTS.md`, handoff notes and the numbers Second Look put in the prompt, and builds a timeline: milestones, rework hot spots, corrections, restarted or abandoned sessions. Session shape and cost go in the timeline as facts and are not asked about.

### The interview

One question at a time. Every question shows evidence first, then the agent's own guess, and the user corrects it. The user never has to recall from memory. A topic with no evidence is skipped. At most about 10 questions, about 20 minutes (estimate, at about 2 minutes a question).

**What happened**

| Topic | Question, with evidence | Leads to |
|---|---|---|
| Goal and turns | "Here's the timeline. What was the goal? Which turns did you choose, and which were forced?" | Opening of the retro note |
| Rework hot spots (top 3) | "`X` changed M times over N sessions; here are the diffs. Was it an unclear ask, the AI misreading, you changing your mind, missing context, or checking too late?" The cause must be asked: logs can't tell "you changed your mind" from "the AI misread" | A rule, a brief or a check, by cause |
| Repeated corrections | "You corrected these. Which hold for the whole project, which were one-offs?" | Project `CLAUDE.md` rule |
| Context handoff | "Every new session had to rediscover these. Which should be written down? Where would someone taking this over get stuck first?" | Handoff or `CLAUDE.md` section |
| Decision timing | "These decisions came late and made earlier work void. Which should be asked on day one?" | Questions for a day-one brief |
| Verification | "You found these bugs, not the tests. What check would have caught them earlier?" | Hook or test |
| Division of work | "You did these by hand though the AI could; the AI did these and you redid them." | Skill or rule |

**Your part**

| Topic | Question, with evidence |
|---|---|
| Stepping in | "You paused long or let these through. Was it not understanding, not knowing whether to step in, or trust?" |
| Your standard | "What tells you this project is done well? Which step checked it, or did you always check it by eye?" |
| Do the checks fit | "Which checks the AI gave you helped you decide, and which were noise?" |
| A second view | "When another app or model looked at the same thing, what did it give you that the first didn't?" |

**Oblique questions, each grounded in evidence**

| Question | Evidence the agent finds |
|---|---|
| "After you said yes here, the same spot was reworked within a few sessions. Looking back, did you understand it then?" | A yes or ok followed soon by rework of the same file |
| "These directions came from the AI and stuck because you didn't object. Which did you actually want differently?" | AI proposals answered only with "ok" |
| "Here are the first lines of your smoothest and roughest sessions, side by side. What's different?" | Corrections and restarts per session, plus each session's first message |
| "You did this N times; here are the requests. Does it have to be you?" | Second Look's `repeats` |
| "You let these pass and they broke; you had these re-checked and they were fine." | Pass-then-rework, plus repeated re-check requests with no change |

Fixed: the first one (stepping in without understanding). The others are a pool; the agent picks 1–2 that the project's evidence supports.

**Closing question, always asked:** "If you could carry only one rule into your next project, which would it be?"

### The output

- A short retro note saved in the project at `docs/retros/<date>.md`: what happened, why, what changes.
- A list of changes, each tied to the evidence it answers, naming the file and the exact text. The user says yes or no to each; the agent changes only what they approve. This follows Second Look's existing rule: nothing is set up without a yes.

## 4. claude.ai

The card appears on claude.ai too. Threshold and ranking use claude.ai chats. The retro opens in claude.ai and uses `conversation_search` for evidence. The prompt says at the start that it only read chat history, with no files or git, so file-change questions are skipped. The retro note and change list stay in the chat, with changes as paste-ready text.

## 5. Acceptance

- **Fixture tests** for the deterministic parts: project selection, threshold, cooldown, claude.ai mode and the card's last place. Extend the existing eval fixture with one project that just passes the threshold and one still cooling down.
- **A real run on second-look itself.** The author's own reflection on their recent Second Look testing (2026-12-06) is the answer key. The prompt passes if, without being told, it raises at least 3 of these 4 with evidence:
  1. Moments when it wasn't clear whether or how to step in, and technical work went through without a clear view of it
  2. Checks the AI offered (smoke tests) that didn't help the author, while another app (Codex, Grok Build) gave clearer cases
  3. Consistency of the report across platforms, and data definitions loose enough to cause misreadings
  4. Whether the recommendation count stays stable across languages, and whether a first report is useful enough to keep people coming back

## Surfaces this touches

`SKILL.md` (new card rules, exception to the saving rule), the scripts that rank projects, `report-template.html` (the card), `GLOSSARY.md` (the card's words), and the README and landing page if they list the kinds of recommendations. Check each against "Keep every surface in step" when building.
