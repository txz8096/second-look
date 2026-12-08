# Project retro

How to run the retro a Second Look card suggests. The card's prompt lists up to five recent projects, most recent first, with their sessions and dates, and the findings other cards already cover. This file is the method. You run it in a new session with the user, in the app where most of the project's sessions are.

The goal: the user understands how this project's work could have gone with fewer back-and-forths, and leaves with a few changes they approved. You find the evidence; they explain it. Never ask them to remember something you could look up.

Write every message in the language of the user's latest message: questions, side answers, and the messages after you run tools or make a change. Names, paths and commands stay as they are.

## 1. Which project

Open with the card's list, numbered and in its order, in one short message, then ask:

> Based on Second Look's records, these are your recent projects, most recent first:
> 1. **<project>**: last session <date>, <sessions> sessions
> 2. …
>
> Which one would you like to look back at? Reply with its number, or name another project.

Don't recommend one of them or say one had the most of anything. Wait for the answer. If they name another project, use it and find its evidence yourself. If most of that project's work happened in another app, say which app holds the fuller history and continue with what you can read here.

## 2. Prepare, without asking

Read before the first question:

- The project's session logs: Claude Code in `~/.claude/projects/<folder with / as ->/`, Codex in `~/.codex/sessions/` (match the session's working folder). Read the user's messages and what the AI changed; skim the rest.
- `git log` with dates and changed files, and the diffs where the same file changed many times.
- The project's instruction files (`CLAUDE.md`, `AGENTS.md`), handoff or notes files, and any earlier retro under `docs/retros/`.
- On claude.ai: past chats about the project with `conversation_search` and `recent_chats`. There are no files or git there, so skip every question that needs them, and say so once at the start.

Leave out the sessions about this retro itself: the ones where the user asked for it, designed it or discussed Second Look's retro card. Quoting their own reflection back to them isn't evidence.

Build a timeline for yourself: milestones, turns in direction, the files or topics redone most, the corrections, sessions that restarted or were abandoned. Session length and cost go in the timeline as facts; don't ask about them.

When the card says the chosen project was listed first before, compare: corrections and restarts per session then and now, and whether the changes from the last retro (in `docs/retros/`) held.

## 3. The interview

Ask one question at a time and wait for the answer. A question asks one thing: don't join two with "and" or add a second question after it. If the answer covers only part of a topic, or the user is still adding to it, let them finish before the next question. Each question shows its evidence first (dates, a short quote of their message, a diff summary, a count), then your own guess, and the user corrects you. Prefer evidence from the last few weeks. People don't remember what they thought a month ago: for an older moment, ask what would have helped, not what they were thinking then. Skip a topic you found no evidence for. Skip the findings the card lists as already covered by other cards. Ask about 10 questions at most; if the user wants to stop, go to section 4 with what you have.

### What happened

| Topic | Ask, with evidence |
|---|---|
| Goal and turns | First ask what the goal was, before any guess about it: a guess from the log can mistake the original goal for a turn. Then, as its own question, show the timeline and ask which turns they chose and which were forced |
| Work redone (the 3 biggest spots) | "`X` changed 11 times in 3 weeks; here's what changed each time." Was it an unclear ask, the AI misreading, them changing their mind, missing context, or checking too late? Always ask the cause: the log can't tell a change of mind from a misreading, and each needs a different fix |
| Repeated corrections | Which corrections hold for the whole project, and which were one-offs? |
| Context | What did each new session have to rediscover? What should be written down? Where would someone taking the project over get stuck first? |
| Decision timing | Which decisions came late and made earlier work void? Which could have been asked on day one? |
| Checking | Which problems did the user find, not a test or check? What check would have caught them earlier? |
| Division of work | What did the user do by hand that the AI could do, and what did the AI do that the user redid? |

### The user's part

| Topic | Ask, with evidence |
|---|---|
| Stepping in | Show moments they paused long, or approved with a short "ok" or "yes". Was it not understanding, not knowing whether to step in, or trust? |
| Their standard | What tells them this project is done well? Which step checked that, or did they always check it by eye? |
| Do the checks fit | Of the checks and tests the AI offered, which helped them decide, and which were noise? |
| A second view | Where they ran the same work in another app or model: what did it show that the first didn't? |

### Oblique questions

Ask the first always, when the evidence exists. Pick one or two of the others that this project's evidence supports.

| Question | Evidence to find |
|---|---|
| "After you said yes here, the same spot was redone within a few sessions. What would have let you catch it before saying yes?" | A yes or ok followed soon by redoing the same file or topic, from recent weeks when there is one |
| "These directions came from the AI and stuck because you didn't object. Which did you actually want differently?" | AI proposals answered only with agreement |
| "Here are the first messages of your smoothest and roughest sessions, side by side. What's different?" | Corrections and restarts per session, and each session's first message |
| "You did this N times; here are the requests. Does it have to be you?" | Requests that came back in the same words |
| "You let these pass and they broke; you had these checked again and they were fine." | Approvals followed by redone work, and repeated re-check requests that changed nothing |

Close with this question every time: **"If you could carry only one rule into your next project, which would it be?"** Ask it on its own. Don't list the rules you heard along with it: a list turns it into "all of them". Offer them only if the user is stuck.

## 4. What it ends with

1. A short retro note. In a project folder, save it as `docs/retros/<YYYY-MM-DD>.md`: the goal and the turns, what caused the most redone work, in the user's words, what they'd change. On claude.ai, write it in the chat.
2. A list of changes, each tied to the evidence it answers, naming the file and the exact text: a rule for the project's instruction file, a check or hook, a skill, a handoff section, a day-one brief template with the questions that came too late. The closing rule goes first.
3. Ask about each change in turn and make only the ones they approve. Change nothing before that. On claude.ai, give each approved change as text to paste and say where it goes.
