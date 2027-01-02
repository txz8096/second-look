# Second Look

**Find what slows down your AI workflow.**

Second Look reviews your AI sessions across your apps, finds recurring patterns, and makes recommendations to try.

**[Get the skill](#quick-start)** · **[View sample report](https://txz8096.github.io/second-look/sample-report.html)** · [Website](https://txz8096.github.io/second-look/)

Early access · Open source · [Privacy](#privacy)

[![Second Look sample report overview showing what you use AI for](public/sample-report-preview.png)](https://txz8096.github.io/second-look/sample-report.html)

The sample report uses fictional sessions.

<a id="what-you-get"></a>
<a id="what-a-review-shows-you"></a>

<a id="what-it-fixes"></a>

## What a review helps you improve

- **Typing the same instructions again?** See which rules you repeat and which apps are missing them, so you can save them before the next session. [See the saved-rules recommendation](https://txz8096.github.io/second-look/sample-report.html#p-rules).
- **Restarting work after the first try?** See where missing details led to corrections or restarts. For new work, the report might suggest a rule that asks for the one detail you keep leaving out, such as who it's for. [See the recommendation for new work](https://txz8096.github.io/second-look/sample-report.html#p-brief).
- **Why do a few sessions eat up so much usage?** See how much of your estimated Claude Code and Codex usage comes from long sessions. The report might suggest a short handoff and a fresh session when you switch projects. [See the long-session recommendation](https://txz8096.github.io/second-look/sample-report.html#p-long).
- **Are your skills current?** Find stale facts, outdated tool instructions, and copies of a skill that no longer match. The report points you to the skill and suggests what to change. [See the skills check](https://txz8096.github.io/second-look/sample-report.html#fix-first).
- **Starting the same work by hand every week?** See which of it could be routines, tasks Claude Code or Codex starts on a schedule. The report shows up to three examples from your sessions. The prompt looks for more, lets you sort them, and sets up only the ones you choose. [See the suggested routines](https://txz8096.github.io/second-look/sample-report.html#p-routines).
- **Is an old goal worth another try?** When a new model ships in an app you used for that goal, get a prompt that starts from the work you've already done. [See the page-speed recommendation](https://txz8096.github.io/second-look/sample-report.html#p-retry).
- **Where did a project's back-and-forth come from?** Get a prompt that lists your recent projects, most recent first, so you can pick one to look back at with the AI. It shows you the evidence from that project, asks you one question at a time, and ends with changes you approve. [See the project retro recommendation](https://txz8096.github.io/second-look/sample-report.html#p-retro).

## What you get in the report

The **Overview** shows what you use AI for and which apps and dates the review could see. **Habits & usage** tracks how you brief, correct, and check AI over time. **Recommendations** gives you changes to try. **Skills** shows which skills need attention. [See data coverage](https://txz8096.github.io/second-look/sample-report.html#scope-details).

Open a finding to see the evidence from your sessions. When you want to try a recommendation, take its prompt into your assistant and approve any changes there. The next review checks whether the pattern changed.

<a id="try-your-first-review"></a>
<a id="try-second-look"></a>

<a id="installation"></a>
<a id="install"></a>
<a id="installer-reference"></a>

## Quick start

Paste this into your AI apps like Codex, Claude Code...

> Help me install Second Look using https://github.com/txz8096/second-look#for-ai-assistants. Then tell me how to start my first review.

Runs on macOS or Linux with Python 3. On Windows, use it in claude.ai to review your claude.ai chats. Claude Code and Codex cloud sessions aren't included.

Once it's installed, ask for **"a Second Look"**. You can start with one app or project.

<a id="for-ai-assistants"></a>

<details>
<summary>For AI assistants: install steps</summary>

If a user asks you to install Second Look, use the first case below that fits and
do only what it says. Ask the user nothing about flags, check mode or history
settings: the install takes no options, and the first review offers the history
choice when it applies. Ask a question only when you can't tell which case fits.

1. **Second Look is already one of your skills:** Tell the user it's ready and
   offer to start their first review now. Install nothing.
2. **You can run commands on the user's own macOS or Linux computer** (Claude Code,
   Codex, Grok Build or Antigravity running locally): Check for Python 3, then
   follow the steps below.
3. **claude.ai, including the chat in the Claude desktop and mobile apps:** Any
   shell you have runs in the cloud, so it can't install anything on the user's
   computer. Give the [claude.ai plugin steps](#claudeai): the user adds the repo
   `txz8096/second-look` under Plugins, then adds Second Look. Those clicks are the
   one part the user does themselves. Mention the ZIP upload only if adding a
   marketplace isn't available to them. If they also want their Claude Code, Codex,
   Grok Build or Antigravity history reviewed and they're on macOS or Linux, give
   them the command from step 2 below to paste into Terminal, with the step 1
   explanation. Give one command only, with no options.
4. **Your shell runs on the user's macOS or Linux computer but is blocked from
   writing to their home folder** (a sandboxed session): Ask for permission before
   you hand anything to the user. Give the step 1 explanation, then request approval
   through your app's own permission prompt to run the step 2 command with access to
   the home folder. Once approved, finish the install yourself and follow step 3.
   Only if your app has no way to grant that access, or the user declines, use
   case 5.
5. **Any other app whose shell can't reach the user's home folder, for a user on
   macOS or Linux** (a shell that runs in the cloud, for example): Don't try the
   install. Give them the command from step 2 to paste into Terminal, with the
   step 1 explanation (minus the permission sentence) and the step 3 start lines.
   Step 3's wording rules still apply: the words to start a review are "a Second
   Look" and nothing longer.
6. **Native Windows, or a chat with no shell at all** (ChatGPT or Gemini in a
   browser, for example): Explain that this session can't do the local
   install. For claude.ai chats, give the [claude.ai plugin steps](#claudeai). For
   ChatGPT or Gemini chats, explain how to
   [export and import them](#add-your-claudeai-chatgpt-and-gemini-history) using a
   local Second Look install on macOS or Linux.

For a supported local install, follow these steps. The user should approve one command
and know what it does before their app asks.

1. Before you run anything, tell the user in your own words, briefly and plainly:

   > Your app will ask once for permission to run the Second Look installer. Any install
   > needs this. The installer:
   > - adds Second Look to the AI apps you have on this computer
   > - creates a `~/.second-look` folder where your reports are saved
   > - leaves your settings as they are
   >
   > Second Look reads your past sessions only when you ask for a review, and it uploads
   > nothing itself. Your AI app reads them the same way it reads a file you share in chat.
   > To remove it later, ask me and I'll delete its files.

2. Run the installer with this one command. It downloads the script to a file and runs it,
   so the user approves once. Don't run `--check` first, because the install prints the
   same list. The first review in Claude Code offers the history choice in chat if it applies.

   ```bash
   curl -fsSL https://raw.githubusercontent.com/txz8096/second-look/main/install.sh -o /tmp/second-look-install.sh && bash /tmp/second-look-install.sh
   ```

3. Tell the user how to start, in three short lines and no more:
   - Start here: ask for "a Second Look" in this app. Give the user those words as they
     are. Don't write a longer prompt for them, and don't add an app name, a time
     window, a scope or "one-time" to it. In Claude Code, `/second-look` also works.
   - If the installer linked other apps, say in one line that they can start a review
     from those too, and that each review reads all of them.
   - After the first report, Second Look offers to add claude.ai, ChatGPT or Gemini
     history and a recurring review. Don't list export steps now.

</details>

<a id="supported-tools"></a>
<a id="supported-apps"></a>

<a id="compatibility"></a>

## Coverage

| Source | How Second Look reads it |
|---|---|
| **CLI and IDE** | Scans local logs from Claude Code, Codex, Grok Build, and Antigravity. Start the review from any of them. |
| **Web apps** | Add JSON exports from claude.ai, ChatGPT, and Gemini to a local review. [Add browser history](#add-your-claudeai-chatgpt-and-gemini-history). |

<details>
<summary>Local log paths and history limits</summary>

- **Claude Code** reads `~/.claude/projects`. History defaults to 30 days and can be extended with `cleanupPeriodDays` in `~/.claude/settings.json`.
- **Codex** reads the history in `~/.codex/sessions`.
- **Grok Build** (formerly Cursor) reads the history in its local chat database. Second Look looks in the folders Cursor used: `~/.cursor` and Cursor's chat database.
- **Antigravity** reads transcripts in `~/.gemini/antigravity-cli` and standing instructions in `~/.gemini/GEMINI.md`. Coverage depends on what the CLI keeps on disk, and some sessions may be missing.

</details>

### Add your claude.ai, ChatGPT and Gemini history

<details>
<summary>Add optional browser exports</summary>

You can add browser history any time, including after your first local review.

| App | Get your export | Then tell your assistant |
|---|---|---|
| claude.ai | Settings > Privacy > Export data | "add my claude.ai export" |
| ChatGPT | Settings > Data controls > Export data | "add my ChatGPT export" |
| Gemini | takeout.google.com > My Activity, filtered to Gemini Apps, format JSON | "add my Gemini export" |

Each app provides a ZIP download once the export is ready. Download it, and your assistant finds it in
Downloads or Desktop, checks which app it came from, and files it. You can also drag the zip
into the chat. For Gemini, pick "My Activity" rather than "Gemini", which exports your Gems
only. It includes chats saved while Gemini Apps Activity was on.

To file one by hand instead, put `conversations.json` in `~/.second-look/exports/claude/` or
`~/.second-look/exports/chatgpt/`, and Gemini's `MyActivity.json` in
`~/.second-look/exports/gemini/`.

</details>

## Privacy

- **Local collection with zero network requests.** The Python scripts read logs and exports on your computer. Local reviews save each report in `~/.second-look/`, with the collector output it was checked against. Your assistant processes the review through your model provider under your existing account settings.
- **Update checks.** The installer and ZIP editions request public version information from GitHub. The check sends no session content.
- **Automatic redaction.** Pattern matching removes common secrets such as API keys, tokens, and passwords before quoting sessions. Read the report before sharing it.
- **Feedback leaves only when you press Send.** The report makes no request until you send something from its Feedback form. It sends the topic you pick, the report section, your note and any image you add. It never sends recommendation titles or session details on its own. Feedback and screenshots go to a private inbox only the maintainer can read. Reports opened on claude.ai can't reach that inbox, so their Feedback link opens GitHub Issues instead.
- **No extra account.** Second Look uses the assistant you already have. Its only server is that feedback inbox.

<details>
<summary>Inspect what the collector reads</summary>

[collect.py](plugins/second-look/skills/second-look/scripts/collect.py),
[fill_report.py](plugins/second-look/skills/second-look/scripts/fill_report.py), which builds the report, and
[check_report.py](plugins/second-look/skills/second-look/scripts/check_report.py)
use Python's standard library and make no network calls.

```bash
python3 ~/.agents/skills/second-look/scripts/collect.py --days 14
```

Besides the session logs listed under [Coverage](#coverage), the collector reads the exports you added in `~/.second-look/exports`, each app's skill folders and global instruction files, and the scheduled tasks Claude desktop and Codex saved on this computer: their descriptions, schedules, whether they're on and when they last ran. It uses them to tell which sessions a schedule started and to avoid suggesting a routine you already have. It never runs or changes a task, and it can't see tasks that run in the cloud. Asking for a review is the go-ahead for these reads, so the review starts without a confirmation question.

You can limit a review to an app, project, or date range. Using AI apps at work? Check your company's AI policy before reviewing work sessions.

</details>

## FAQ

<a id="claudeai"></a>

<details>
<summary><b>Can I install it manually?</b></summary>

**Claude Code, Codex, Grok Build and Antigravity.** The local installer requires macOS or Linux
and Python 3. Follow the [installer steps](#for-ai-assistants). To see what it
would change without changing anything, add `--check` after the script path.

**claude.ai.** Use a browser, including on Windows, or the Claude desktop app.

1. Open **Plugins**, click **Add → Add marketplace → Add from repository**, enter
   `txz8096/second-look`, and click **Sync**. Leave **Auto-sync** on so Second Look
   updates itself when the repo changes.
2. Open **Second Look** in the list and click **Add**.
3. Turn on code execution, chat search and memory so Second Look can read past chats
   and remember your profile.

If adding a marketplace isn't available on your account, download
[`second-look.zip`](https://github.com/txz8096/second-look/releases/latest/download/second-look.zip)
instead and upload it as a skill: **Customize → Skills → + → Create skill → Upload a skill**.
That copy doesn't update itself.

A review started in claude.ai covers your claude.ai chats. To include ChatGPT or
Gemini history, [add browser history](#add-your-claudeai-chatgpt-and-gemini-history) to a local review.

</details>

<a id="run-it"></a>

<details>
<summary><b>How do I start my first review?</b></summary>

Ask for **“a Second Look”** or type `/second-look` in Claude Code. The first
review reads your most recent 1,000 sessions, and at least the last 8 weeks, from the
session history Second Look can access. If the past year holds older sessions, it offers
to read them after the report, which adds a year of trends and older patterns. With
1,000 sessions or fewer in the past year, it reads the whole year at once. You can narrow the scope by
asking for “just my Grok Build sessions” or “since Oct 1.” Reviews count toward your usage in the app that runs them.

Before each report, Second Look checks for an available skill update. When it finds one, it explains what changed and asks whether to use it for this review. Scheduled reviews install the update first without asking, then run. On claude.ai, the plugin updates itself through Auto-sync; an uploaded ZIP needs a new upload, so scheduled reviews run with the installed version and mention the update.

After your first full report, Second Look asks one question at a time. Click a choice when
your chat supports it, or reply in your own words. The questions depend on where you run
the report:

| Review chat | First-report questions |
|---|---|
| Claude Code (installer or marketplace) | Keep a year of history if applicable, add chat exports, set a review cadence, and read your older sessions if the first review left any |
| Codex or Grok Build | Add chat exports, set a review cadence, and read your older sessions if the first review left any |
| claude.ai | Get export instructions and set a review cadence |

[Import steps](#add-your-claudeai-chatgpt-and-gemini-history) and [scheduling options](#faq)
depend on the app.

</details>

<details>
<summary><b>Do I need to install it in every app?</b></summary>

No. The installer puts one copy on your computer and links it into each app you have. A
review runs in the app where you start it, and it reads every app's files from there.
</details>

<details>
<summary><b>Which AI apps does it support?</b></summary>

Seven. Claude Code, Codex, Grok Build and Antigravity can run a review and are read directly.
claude.ai, ChatGPT and Gemini (the web app) are read from data exports you download, so they
cover sessions present in the supplied exports. Gemini's export has no session boundaries, so its
sessions are grouped by time and its numbers are estimates. Antigravity support is new and
built on an undocumented file format, so a release that changes it can hide your sessions
until Second Look is updated.
</details>

<details>
<summary><b>Does one report cover all my AI apps?</b></summary>

Yes, if you start it from Claude Code (terminal or desktop app), Codex, Grok Build or
Antigravity on the computer where you use them. One run reads all their logs, plus claude.ai,
ChatGPT and Gemini if you add their data exports. A review started in claude.ai
covers your claude.ai chats. Local coding sessions need a review on the computer
where their logs are saved. Claude Code and Codex cloud sessions, including ones started
from a phone, run on remote machines and aren't included. A Claude Code session you drive
from your phone with Remote Control runs on your computer, so it is.
</details>

<details>
<summary><b>What data does it read?</b></summary>

Only what's on your computer or what you hand it: local Claude Code, Codex, Grok Build and
Antigravity logs, the claude.ai, ChatGPT and Gemini exports you download yourself, your
skill and config files for the skills check, and the scheduled tasks saved on your computer. The report names sources it couldn't read.
</details>

<details>
<summary><b>Where does it run, and is anything uploaded?</b></summary>

It runs on your machine, and reports are saved in `~/.second-look/`. Nothing goes to Second
Look unless you send feedback from a report, and then only what you enter. The review runs inside your assistant, so what
it reads goes to your model provider like any other message you send, under your existing
account settings. See [Privacy](#privacy).
</details>

<details>
<summary><b>What is redacted?</b></summary>

Prompts are trimmed, and API keys, emails, and token or password values are removed before
anything is quoted. This works by pattern, so it can miss things like a client's name.
Read a report before you share it.
</details>

<details>
<summary><b>What do I need to run it on claude.ai?</b></summary>

Turn on chat search, code execution and memory, then [add the Second Look plugin](#claudeai).
Without chat search or a `conversations.json` export, habit numbers show as "Not measured"
instead of a guess. With chat search alone, the report rests on a sample of your sessions and
has no trend charts; attach your `conversations.json` export to a new review to get them.
</details>

<details>
<summary><b>What happens the first time I run it?</b></summary>

Second Look starts with the sessions and files it can access. It uses clear evidence to
personalize the review and leaves uncertain details blank. On your computer, you can edit
the saved profile in `~/.second-look/profile.md`.
</details>

<details>
<summary><b>How often should I run it?</b></summary>

Every two weeks works well. Each review checks the recommendations from your last review, brings back the ones
you haven't tried yet or should try more, then makes a recommendation for every new pattern. You can also ask for a review any time; it covers everything since the last
one. Name a narrower scope, like "my Grok Build sessions", if that's all you want.
</details>

<details>
<summary><b>Does it run by itself? Can I change or stop it?</b></summary>

When Second Look asks about recurring reviews after your first full report, choose
**Yes, every two weeks**, **Choose another interval**, or **No, thanks**. The invitation says
whether a review will run automatically or you’ll get a reminder. A desktop task or local
background job can run the full review on your computer. Ask for a Second Look to open the
finished report. In Grok Build and Antigravity you get a reminder to start the review. Local
reviews include every local app's sessions and your exports. The local job’s notification tells you when an export
is over 90 days old. Each automatic local run
counts toward your usage and needs your computer on. Ask your assistant to change the cadence ("make
it monthly") or stop it ("stop the reviews").
</details>

<details>
<summary><b>Which apps can run it on a schedule?</b></summary>

It depends on whether the app can run the review on your computer, because that's where your
session logs are.

| Where you use it | Runs by itself? | How it recurs | Needs |
|---|---|---|---|
| Claude desktop app | When the scheduler can read local logs | A local desktop task for supported intervals. For an exact two-week interval on a cron-only setup, use the local background job or a reminder | A local runner with access to your session files |
| Codex app | Yes | A scheduled task in the app runs the full review | The app open, computer on |
| Terminal (Claude Code or Codex CLI) | Yes | A daily job runs the review in the background, then tells you the report is ready | Computer on; file access and web search for release notes approved in advance |
| Grok Build | No | A notification when a review is due; you start it | Computer on (macOS or Linux) |
| Antigravity | No | A notification when a review is due; you start it | Computer on (macOS or Linux) |
| claude.ai | When the scheduler can use the skill and past chats | A claude.ai task for its web chats, or a calendar reminder | Second Look installed, chat search and a supported interval for automatic reviews |
| ChatGPT | No | Reviews don't run here. Its history comes in through the data export | A `conversations.json` export |
| Gemini (web app) | No | Reviews don't run here. Its history comes in through the Takeout export, and you're reminded when it's 90 days old | A `MyActivity.json` export |
</details>

<details>
<summary><b>How far back does the yearly view go?</b></summary>

As far as your logs do. A first review of more than 1,000 sessions charts the weeks it read until you ask it to “read my older sessions.” Claude Code keeps 30 days by default, and your first review in Claude Code offers to keep a year. claude.ai, ChatGPT and Gemini cover sessions present in the supplied exports. Each run saves
weekly totals with daily breakdowns, so weeks your apps later delete stay in the trend. Custom date ranges use those daily totals; older weekly-only history supports complete weeks.
In Habits & usage, Time, App, Work and Project filter charts and share tables, not findings or recommendations.
The collector recognizes local folders in Claude Code, Codex and Grok Build without requiring Git.
Folders an app creates for each document or chat, named with a random ID, count as “Unknown”.
Matching names combine across apps; ask your assistant to separate, merge or rename a group.
Saved project identities survive verified folder renames and previously recorded folder deletion.
Second Look doesn't save full paths. Missing or unverified project metadata appears under “Unknown”.
Second Look hasn't yet verified the projects that cloud exports record.

The collector can retain all available history with `--all-history --trend --state-dir ~/.second-look`.
It keeps per-session metrics without prompt text, records when each 5-hour or weekly limit filled up, and keeps older totals when the original logs are
gone. Existing aggregate-only history is replaced only when a reread reproduces its totals.
The report's Time menu adds All history to show every saved week; it still opens on 12 months or less.
Collecting history changes no retention setting in your apps.
</details>

<details>
<summary><b>Does it show where my token usage goes?</b></summary>

For Claude Code and Codex, the only apps that log tokens. The charts track how much of your
usage came from very long sessions, where every request re-reads a long history. The skills
check names what loads into every session before you type, like skills you haven't run in 60
days, and how much you'd save by having them run only when you ask. Numbers compare you with
your own typical session, never with other people. When a 5-hour limit filled up in the last
week, the report shows which days and times, and what your usage went to before it did. Usage is weighted by public list prices, so treat it as an estimate.
</details>

<details>
<summary><b>How accurate are the findings?</b></summary>

They're estimates read from the wording of your sessions. Each finding shows its examples and
how sure the review is (Sure, Likely or Hunch). Before trusting a
number, the review spot-checks a sample of its own labels, and you can correct a label at the
next review.
</details>

<details>
<summary><b>Can I edit or delete the report?</b></summary>

Yes. The report, your profile, the review log and your history are plain files in
`~/.second-look/`. Edit or delete them whenever you like.
</details>

<details>
<summary><b>How do I uninstall it?</b></summary>

First stop recurring reviews, if you set them up: ask your assistant to "stop the reviews",
or run `python3 ~/.agents/skills/second-look/scripts/schedule.py off`. Then delete
`~/.agents/skills/second-look` and the `second-look` links in `~/.claude/skills`,
`~/.codex/skills` and `~/.cursor/skills`. Delete `~/.second-look/` too if you don't want to
keep your reports. If you used the plugin, run `/plugin uninstall second-look`.
</details>

## What's in the repo

| Path | What it is |
|---|---|
| `plugins/second-look/skills/second-look/` | The skill: `SKILL.md`, the report template, the design system and the scripts |
| `install.sh` | The installer |
| `.claude-plugin/marketplace.json` | Lets Claude Code install this repo as a plugin |
| `src/` | The [website](https://txz8096.github.io/second-look/) (Next.js, deployed to GitHub Pages) |

To work on the website: `npm install`, then `npm run dev`.

Found a problem? Press Feedback in any report, or [open an issue](https://github.com/txz8096/second-look/issues/new).

## License

MIT
