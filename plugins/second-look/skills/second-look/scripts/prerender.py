#!/usr/bin/env python3
"""Draw a report's year charts into its HTML, so they show in viewers that block scripts.

Usage: python3 prerender.py REPORT.html

Runs the report once in headless Chrome (or Chromium, Edge, Brave), takes the rendered
"How your habits are changing" charts (with the data coverage card in their filter row), the
5-hour limits and the phone-ready tables, and writes them back into the file, with the charts
marked data-static.
In a normal browser the script clears the marker and redraws with working filters.
Without a browser it changes nothing, says so and exits 0: the charts then draw only when
scripts run. When the browser runs but the report's own script draws nothing, it says so and
exits 1, because the charts won't draw in any browser.
"""
import os, re, shutil, subprocess, sys, tempfile
from html.parser import HTMLParser

MAC_APPS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]
COMMANDS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"]
TABLE = re.compile(r'<div class="tbl">.*?</table></div>', re.S)
LEAD_PLOT = re.compile(r'(<div class="chart lead[^"]*"[^>]*>.*?<div class="chart-plot")', re.S)
# what the report's script adds besides the drawn charts and phone layout: the prompt editor,
# which the script adds again on open, and Copy buttons it shows, which only work with scripts on
PROMPT_EDITOR = re.compile(r'<textarea class="prompt-edit"[^>]*>.*?</textarea>|<p class="prompt-note"[^>]*>.*?</p>', re.S)
SHOWN_COPY = re.compile(r'<button type="button" class="copy">')
# and the panels' Open in <app> buttons, which the script unhides on open
SHOWN_ACTIONS = re.compile(r'<div class="fix-actions">')


def without_script_parts(html):
    """Rendered HTML keeps only what scripts-off viewers need: the script's editors and buttons come back on open."""
    html = SHOWN_COPY.sub('<button type="button" class="copy" hidden>', PROMPT_EDITOR.sub("", html))
    return SHOWN_ACTIONS.sub('<div class="fix-actions" hidden>', html)


def find_browser():
    env = os.environ.get("SECOND_LOOK_CHROME")
    if env and os.path.exists(env):
        return env
    for path in MAC_APPS:
        if os.path.exists(path):
            return path
    for cmd in COMMANDS:
        path = shutil.which(cmd)
        if path:
            return path
    return None



def element_by_id(source, element_id, element_tag="div"):
    class Finder(HTMLParser):
        def __init__(self):
            super().__init__()
            self.offsets = [0]
            for line in source.splitlines(keepends=True):
                self.offsets.append(self.offsets[-1] + len(line))
            self.start = self.end = None
            self.depth = 0

        def absolute_position(self):
            line, column = self.getpos()
            return self.offsets[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag != element_tag:
                return
            if self.start is None and dict(attrs).get("id") == element_id:
                self.start = self.absolute_position()
                self.depth = 1
            elif self.depth:
                self.depth += 1

        def handle_endtag(self, tag):
            if tag == element_tag and self.depth:
                self.depth -= 1
                if not self.depth:
                    self.end = self.absolute_position() + len(f"</{element_tag}>")

    finder = Finder()
    finder.feed(source)
    return (finder.start, finder.end) if finder.start is not None and finder.end is not None else None


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip())
    report = os.path.abspath(sys.argv[1])
    html = open(report, encoding="utf-8").read()
    if not element_by_id(html, "trends", "section"):
        sys.exit(f'{report} has no <section id="trends">')

    browser = find_browser()
    if not browser:
        print("No Chrome, Chromium, Edge or Brave found. Charts will draw only when scripts run.")
        return

    with tempfile.TemporaryDirectory() as profile:
        run = subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             f"--user-data-dir={profile}", "--window-size=1280,2000", "--virtual-time-budget=5000",
             "--dump-dom", "file://" + report],
            capture_output=True, text=True, timeout=120)
    drawn = element_by_id(run.stdout, "trends", "section")
    if run.returncode != 0 or not drawn:
        print("The browser couldn't draw the charts here, which is usual in an app's sandbox. The report is "
              "complete: its charts draw when it opens in a browser. Don't run this again outside the sandbox.")
        return
    start, end = drawn
    rendered = run.stdout[start:end]
    if 'class="chart"' not in rendered:
        sys.exit("The report's chart script failed, so no charts were drawn. Open the file in a browser, "
                 "check the console for the error, fix it and run this again.")

    static = re.sub(r'^<section id="trends"[^>]*>', '<section id="trends" data-static="">', without_script_parts(rendered))
    # a wide chart scrolls sideways on a phone, so the keyboard has to reach it
    static = LEAD_PLOT.sub(lambda m: m.group(1) + ' tabindex="0"', static)
    # outside the charts, the script's phone tables, so they stack with scripts off too
    for drawn_id in ("work-mix", "limits-body"):
        filled, empty = element_by_id(run.stdout, drawn_id), element_by_id(html, drawn_id)
        if filled and empty:
            html = html[:empty[0]] + without_script_parts(run.stdout[filled[0]:filled[1]]) + html[empty[1]:]
    original_start, original_end = element_by_id(html, "trends", "section")
    before, after = html[:original_start], html[original_end:]
    written = TABLE.findall(before) + TABLE.findall(after)
    stacked = [without_script_parts(t) for t in TABLE.findall(run.stdout[:start]) + TABLE.findall(run.stdout[end:])]
    if len(written) == len(stacked):
        it = iter(stacked)
        before, after = TABLE.sub(lambda _: next(it), before), TABLE.sub(lambda _: next(it), after)
    html = before + static + after
    open(report, "w", encoding="utf-8").write(html)
    print(f"Charts drawn into {report}.")


if __name__ == "__main__":
    main()
