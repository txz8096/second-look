# Shared context: happy-path spec

Status: **Draft for Melissa's review, 2026-11-24. Nothing here is approved to design or build.**
Everything is a proposal unless it appears under "Melissa's direction".

## Melissa's direction

- Check whether the AI apps a person uses share the same context.
- Explore it as a page in the left nav where people can see details.
- Write one spec that serves AI builders, designers and engineers.
- Review the happy path first. Settle the rest through questions, one at a time.

## The idea

People teach one AI app how they work, then open another app that doesn't know it. They retype the
rule, or they miss that it wasn't followed. Shared context shows which rules each app has, which
gaps matter, and what to change.

The question the page answers: **Do my AI apps follow the same rules?**

**Shared context** means rules and facts a person wrote for AI apps to use: standing instructions,
project rules and, if included later, saved memory. Each app's built-in system prompt is out of
scope: its maker sets it, and the person can't make two apps match.

## Personas

These are assumptions to make the spec concrete. They aren't based on user research.

| | Maya, AI builder | Theo, designer | Priya, engineer |
|---|---|---|---|
| Makes | Solo products, from idea to launch | Prototypes and design-system work | Features in a shared codebase |
| Moves between | Claude Code, Codex, Cursor | Claude Code, Codex, Cursor | Claude Code, Codex, Cursor |
| Context they rely on | Product decisions, writing style, shipping limits | Components, spacing, accessibility, design approval | Tests, architecture, review rules |
| Costly gap | Codex deploys without asking | Cursor builds with a different component library | Cursor skips the tests the team requires |
| Wants to know | "Can I switch apps without explaining my product again?" | "Will each app use our design system?" | "Will each app follow our engineering rules?" |
| A good result | Shipping limits hold in every app | Prototypes start from the same components | Code passes the same checks |

**What stays the same:** the page, statuses, comparison, evidence, approval and follow-up.
**What changes:** the topics and rules, taken from what the person wrote. Nobody picks a persona,
and no persona-specific layout exists.

## Happy path

The hero example is Theo. Their Claude Code and Codex rules match. Cursor is missing one rule that
Theo has retyped. Every source is readable, and there are no conflicts.

1. **Run a review.** Theo asks for a Second Look as usual.
2. **Notice it.** Overview says: "Cursor is missing a rule you use in your other apps."
3. **Open Shared context.** The left nav places it between Skills and Habits & usage.
4. **See the state.** Theo sees one verdict and the gap first.
5. **Understand why.** Theo expands the row to compare the saved wording and see past requests.
6. **Follow the recommendation.** A link opens its card on Recommendations.
7. **Approve.** The existing Approve flow opens the app with a prompt. The app shows the exact edit
   and waits for Theo's yes.
8. **Check next time.** The next review reads Cursor's rules again. The row now matches, and the page
   reports whether Theo still had to retype the rule.

### Page

```text
Overview
Recommendations     Shared context
Skills              Cursor is missing 1 rule that Claude Code and Codex have.
Shared context
Habits & usage      Rule                       Claude Code   Codex     Cursor
Settings            ------------------------------------------------------------
                    v Use existing components  Has it        Has it    Missing
                      Saved as   "Use our components before making new ones."
                      Saved in   Claude Code and Codex instruction files
                      Evidence   You typed this in 4 Cursor sessions
                      View recommendation
                    ------------------------------------------------------------
                    > Design approval          Has it        Has it    Has it
                    ------------------------------------------------------------
                    > Accessibility            Has it        Has it    Has it
```

All names, rules and numbers are fictional sample data.

### What each part does

| Part | Requirement |
|---|---|
| Verdict | One sentence naming the app and the most important gap |
| Table | One row per rule, one column per app; gaps first |
| Status | Words, with color only as support |
| Expanded row | Saved wording, where it lives, last edit, evidence |
| Recommendation link | Opens the existing card; changes are never approved on this page |

### The same path for the other personas

| | Maya | Priya |
|---|---|---|
| Rule | "Ask before deploying." | "Run the test suite before finishing." |
| Verdict | Codex is missing 1 rule that Claude Code and Cursor have. | Cursor is missing 1 rule that Claude Code and Codex have. |
| Evidence | Maya stopped Codex before a deploy in 3 sessions | Priya asked Cursor to run tests in 5 sessions |
| Recommendation | Save the rule where Codex reads it | Save the rule where Cursor reads it |
| Next review | Rule found; no repeat request seen | Rule found; no repeat request seen |

### Rules of evidence

- Compare meaning. Different wording or order can still match.
- Say "Missing" only when every relevant source for that app was read.
- A saved rule proves the app can load it. It doesn't prove the app followed it.
- A missing rule earns a recommendation only with session evidence that the gap matters.
- Report fewer repeat requests as what changed, without claiming the saved rule caused it.
- Never edit a file from a review. Keep the existing approval step.

## Acceptance criteria

1. Theo can name the app and missing rule from the verdict alone.
2. The expanded row shows the saved wording, its location and the evidence behind the gap.
3. Reordered or reworded rules with the same meaning count as a match.
4. The recommendation opens the correct card, and no file changes before the person's yes.
5. After the edit, the next review shows "Has it" for that app.
6. Maya's and Priya's data render with no layout or behavior changes.
7. The table works with a keyboard and a screen reader, and on mobile.

Test data: a symlinked file, an identical copy, the same rules reordered, one missing rule and one
conflict. The conflict case belongs to a later state but protects the comparison from false matches.

## Current product facts

- `collect.py` records path, size, hash and age for global rules files in Claude Code, Codex, Cursor
  and Antigravity. The assistant does the comparison.
- The report has no required place for that result.
- `repeated_phrases()` drops the app when it counts repeats, so per-app counts need a change there.
- It doesn't compare project rules, saved memory or web-app instructions.
- Approve and Recommendations already exist and can be reused.

Verify before design: where Cursor currently stores global rules and whether they can be read and
edited, since the HANDOFF records Cursor's editability as an unverified assumption. If they can't,
the hero example must use Cursor project rules or a different app.

## Later, after the happy path

- Conflicts and intentional differences
- Everything matches; only one app; unreadable apps
- claude.ai, ChatGPT and Gemini instructions
- Memory, privacy and opt-in
- Project rules and personal rules that disagree
- Several missing rules, and how many to show

## Questions, in order

1. **Purpose:** what must a person be able to do after seeing this page?
2. **Scope:** which context counts in v1: rules, project facts, memory?
3. **Source of truth:** one main file, or majority agreement between apps?
4. **Gap threshold:** does a missing rule need evidence of cost to appear?
5. **Row unit:** one rule or one topic?
6. **Intentional differences:** how does a person mark one, and is it remembered?
7. **Placement:** permanent page, or only with two readable apps?
8. **Privacy:** what may the report quote?
9. **Success:** what would show that this helped?

## Relationship to other work

Three Strikes also turns repeated corrections into proposed rules. Whether rule review belongs in
Second Look is still open in HANDOFF.md, so overlap needs Melissa's decision before build.
