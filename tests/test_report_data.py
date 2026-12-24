"""Synthetic data only: custom-date totals and coverage date provenance."""
import datetime as dt
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'plugins/second-look/skills/second-look/scripts'

def module(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

SAMPLE_CANDIDATES = Path(__file__).with_name('fixtures') / 'sample-candidates.json'
SAMPLE_COLLECTOR = Path(__file__).with_name('fixtures') / 'sample-collector.json'

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake

collect = module('collect')
check = module('check_report')
prerender = module('prerender')

class ReportDataTests(unittest.TestCase):
    def test_prerender_keeps_nested_chart_sections(self):
        expected = '<section id="trends"><section class="try">Keep logs</section><div>Later charts</div></section>'
        html = '<div id="overview"></div>' + expected + '<section id="settings"></section>'
        start, end = prerender.element_by_id(html, 'trends', 'section')
        self.assertEqual(html[start:end], expected)

    def test_prerender_drops_script_parts_from_tables(self):
        rendered = ('<div class="tbl"><table class="stack"><tr><td data-label="Fix"><span class="v">'
                    '<div class="field"><button type="button" class="copy">Copy</button><pre>Do it.</pre>'
                    '<textarea class="prompt-edit" spellcheck="true" aria-label="Prompt."></textarea></div>'
                    '<p class="prompt-note" aria-live="polite">You can edit this prompt. <button type="button" class="prompt-reset">Reset</button></p>'
                    '</span></td></tr></table></div>')
        kept = prerender.without_script_parts(rendered)
        self.assertNotIn('prompt-edit', kept)
        self.assertNotIn('prompt-note', kept)
        self.assertIn('<button type="button" class="copy" hidden>', kept)
        self.assertIn('data-label="Fix"', kept)
        self.assertIn('<pre>Do it.</pre></div></span>', kept)

    @unittest.skipUnless(prerender.find_browser(), 'needs Chrome, Chromium, Edge or Brave')
    def test_prerendered_report_opens_with_one_editor_per_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'report.html'
            report.write_text(Path(check.DEFAULT_TEMPLATE).read_text())
            run = subprocess.run([sys.executable, str(SCRIPTS / 'prerender.py'), str(report)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            saved = report.read_text()
            self.assertNotIn('class="prompt-edit"', saved)
            self.assertNotIn('class="prompt-note"', saved)
            def editors(path):
                dom = subprocess.run(
                    [prerender.find_browser(), '--headless=new', '--disable-gpu', '--no-first-run', f'--user-data-dir={folder}/profile',
                     '--virtual-time-budget=5000', '--dump-dom', path.as_uri()],
                    capture_output=True, text=True, timeout=120).stdout
                return dom.count('class="prompt-edit"'), dom.count('class="prompt-note"')
            expected, opened = editors(Path(check.DEFAULT_TEMPLATE)), editors(report)
        self.assertGreater(expected[0], 0)
        self.assertEqual(opened, expected)

    def test_prerender_hides_fix_actions_in_tables(self):
        rendered = ('<div class="tbl"><table class="stack"><tr><td data-label="Fix"><span class="v">'
                    '<section class="try try-inline" id="fix-x" data-app="copy" data-app-name="claude.ai">'
                    '<div class="try-head"><div class="try-text"></div><div class="fix-actions">'
                    '<button type="button" class="fix-approve">Copy prompt</button></div></div></section>'
                    '</span></td></tr></table></div>')
        kept = prerender.without_script_parts(rendered)
        self.assertIn('<div class="fix-actions" hidden><button type="button" class="fix-approve">', kept)
        self.assertNotIn('<div class="fix-actions">', kept)

    @unittest.skipUnless(prerender.find_browser(), 'needs Chrome, Chromium, Edge or Brave')
    def test_prerendered_template_keeps_inline_fix_buttons_for_checker(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'report.html'
            report.write_text(Path(check.DEFAULT_TEMPLATE).read_text())
            run = subprocess.run([sys.executable, str(SCRIPTS / 'prerender.py'), str(report)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / 'check_report.py'), str(report), '--template', str(report),
                 '--candidates', str(SAMPLE_CANDIDATES)],
                capture_output=True, text=True,
            )
        self.assertNotIn('keep the Open in <app> button', result.stdout)

    def test_checker_skips_drawn_charts_and_checks_the_automation_rows(self):
        # what prerender.py leaves: #trends marked data-static, chart text the script wrote after
        # the automation rows' nested sections
        drawn = '<div class="chart"><p>Very long sessions accounted for 61% of measured usage.</p></div>'
        html = Path(check.DEFAULT_TEMPLATE).read_text()
        html = html.replace('<section id="trends">', '<section id="trends" data-static="">', 1)
        start, end = prerender.element_by_id(html, 'trends', 'section')
        html = html[:end - len('</section>')] + drawn + html[end - len('</section>'):]
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / '2026-11-29.html'
            report.write_text(html)
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / 'check_report.py'), str(report),
                 '--candidates', str(SAMPLE_CANDIDATES), '--evidence', str(SAMPLE_COLLECTOR)],
                capture_output=True, text=True,
            )
        self.assertNotIn('measured usage', result.stdout)
        # the first automation row is the review's own writing, so it is still checked
        self.assertIn("the automation list still holds the template's sample rows", result.stdout)

    def test_report_checker_accepts_template_with_utility_controls(self):
        template = Path(check.DEFAULT_TEMPLATE)
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / 'check_report.py'), str(template), '--candidates', str(SAMPLE_CANDIDATES)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_report_checker_keeps_the_retro_card_last_and_without_a_saving(self):
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        retro = re.search(r'  <article id="p-retro".*?</article>\n\n', template, re.S)[0]
        moved = template.replace(retro, '').replace('  <article id="p-rules"', retro + '  <article id="p-rules"', 1)
        saved = template.replace(retro, retro.replace('<p class="fix-status"', '<p class="try-saves">Saves about an hour</p>\n        <p class="fix-status"', 1))
        for html, problem in ((moved, 'p-retro: the project retro card always comes last'),
                              (saved, 'the project retro card shows no saving')):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'report.html'
                path.write_text(html)
                result = subprocess.run([sys.executable, str(SCRIPTS / 'check_report.py'), str(path), '--template', str(path)],
                                        capture_output=True, text=True)
                self.assertIn(problem, result.stdout)

    def test_report_checker_still_requires_savings_on_recommendations(self):
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        missing_savings = re.sub(r'<p class="try-saves">.*?</p>', '', template, count=1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.html'
            path.write_text(missing_savings)
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / 'check_report.py'), str(path), '--template', str(path),
                 '--candidates', str(SAMPLE_CANDIDATES)],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('keep one <p class="try-saves"> line', result.stdout)

    def check_changed_template(self, old, new, count=1):
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        self.assertIn(old, template)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.html'
            path.write_text(template.replace(old, new, count))
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / 'check_report.py'), str(path), '--template', str(path),
                 '--candidates', str(SAMPLE_CANDIDATES)],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        return result.stdout

    def test_checker_rejects_a_savings_line_that_is_a_task(self):
        out = self.check_changed_template('Means fewer fixes after launch, because', 'Compare usage per message on two similar tasks, because')
        self.assertIn('the try-saves line reads as a task', out)

    def test_checker_rejects_a_prompt_that_assumes_a_session_under_way(self):
        out = self.check_changed_template('<pre>Use the rules below as my standing preferences.', '<pre>At the next finished milestone, write a short handoff.')
        self.assertIn('try-rules: the prompt reads as if a session is under way', out)

    def test_checker_rejects_evidence_with_no_window(self):
        out = self.check_changed_template('You retyped rules 27 times in the last 4 weeks.', 'You retyped rules 27 times.')
        self.assertIn('p-rules: the Evidence fold needs a count and when it happened', out)

    def test_checker_rejects_a_button_for_an_app_the_card_does_not_name(self):
        out = self.check_changed_template('</span> Claude Code, Codex, Grok Build, claude.ai, ChatGPT</p>', '</span> Claude Code, Grok Build</p>')
        self.assertIn("p-rules: the button opens Codex, which isn't among the apps the card names", out)

    def test_checker_rejects_mixed_estimate_wording(self):
        old = 'You retyped rules 27 times in the last 4 weeks.'
        out = self.check_changed_template(old, old + ' 147 of 492 measured sessions took 79.9% of estimated usage, by the collector’s estimate.')
        self.assertIn('says both measured and estimated', out)
        self.assertIn('found "79.9%"', out)
        self.assertIn('found "collector’s"', out)

    def test_checker_rejects_missing_tests_noted_on_every_row(self):
        out = self.check_changed_template('<td>You may be missing fixes</td>', '<td>No tests found</td><td>no tests found</td>')
        self.assertIn('missing tests are noted 2 times', out)

    def test_checker_rejects_contrast_phrasing_and_inferred_pronouns(self):
        old = 'You retyped rules 27 times in the last 4 weeks.'
        out = self.check_changed_template(old, old + ' It shows patterns, not trends. The app is for herself and her family.')
        self.assertIn('It shows patterns, not trends" sets up a contrast', out)
        self.assertIn('found "herself"', out)
        self.assertIn('found "her"', out)

    def test_checker_rejects_a_summary_date_the_evidence_does_not_give(self):
        old = 'Your preferences are saved in Claude Code and claude.ai, but'
        out = self.check_changed_template(old, 'Since Nov 25 your preferences are saved in Claude Code and claude.ai, but')
        self.assertIn("p-rules: the summary gives Nov 25, which the Evidence fold doesn't", out)

    def test_checker_rejects_a_count_that_does_not_match_its_list(self):
        old = 'You retyped rules 27 times in the last 4 weeks.'
        out = self.check_changed_template(old, old + ' At least 5 sessions repeated one rule (Nov 3, Nov 5, Nov 9, Nov 12, Nov 18 and Nov 24).')
        self.assertIn('p-rules: "At least 5 sessions" hedges a count', out)
        self.assertIn('p-rules: the evidence says 5 sessions and lists 6 dates', out)

    def test_checker_rejects_a_headline_that_repeats_the_summary(self):
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        summary = re.search(r'<p class="summary">(.*?)</p>', template, re.S).group(1)
        out = self.check_changed_template('<p class="headline"><strong>Most of these fix what the AI knows when a session starts.</strong>',
                                          '<p class="headline">' + re.sub(r'</?strong>', '', summary) + ' <strong>Start here.</strong>')
        self.assertIn('the Recommendations headline repeats the Overview summary word for word ("', out)

    def test_checker_rejects_a_report_without_the_report_menu_block(self):
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        menu = re.search(r'<!-- report-menu -->.*?<!-- /report-menu -->', template, re.S).group(0)
        out = self.check_changed_template(menu, '<span class="report-date">Nov 29, 2026</span>')
        self.assertIn("the app bar's report menu is missing", out)
        out = self.check_changed_template(menu, '<!-- report-menu --><span class="report-date">Nov 29, 2026</span><!-- /report-menu -->')
        self.assertIn("the app bar's report menu is missing", out)
        label = ('<!-- report-menu --><p class="report-pick"><span class="report-pick-t">Latest report</span> '
                 '<span class="report-date">Nov 29<span class="report-year">, 2026</span></span></p><!-- /report-menu -->')
        self.assertEqual(check.menu_problems(template.replace(menu, label)), [])

    def test_checker_rejects_data_from_before_an_apps_cut_date(self):
        cube = [{"week": "2026-07-13", "source": "claude_code", "category": "build", "sessions": 3},
                {"week": "2026-09-28", "source": "claude_code", "category": "build", "sessions": 0},
                {"week": "2026-10-05", "source": "claude_code", "category": "build", "sessions": 8},
                {"week": "2026-07-13", "source": "codex", "category": "build", "sessions": 2}]
        scope = {"sources": [{"id": "claude_code", "state": "logs", "cut": "2026-10-07"}, {"id": "codex", "state": "logs"}]}
        self.assertEqual(check.cut_problems(cube, scope), [
            "SCOPE says Claude Code's sessions start on 2026-10-07, but CUBE has Claude Code sessions in the week of 2026-07-13; "
            "a cut is the first day the data has for that app, so set it to that day or leave out the weeks before it"])
        self.assertEqual(check.cut_problems(cube[1:], scope), [])
        html = 'const SCOPE = ' + json.dumps(scope) + ';\n'
        self.assertEqual(check.scope_of(html), scope)
        self.assertEqual(check.scope_of('const SCOPE = sampleScope();\n'), {})

    def test_checker_rejects_a_reworded_project_name(self):
        # wording from the Dec 5 Grok Build report, with its projects as the collector named them
        names = ['claude-general', 'second-look', 'product excellence', 'portfolio_2026', 'Gloss']
        dec5 = ('<p>Very long Second Look sessions hold most of your usage.</p>'
                '<p>The last month of that work sat in Second Look and in general Claude sessions.</p>'
                '<p>Second Look was 21 of 90, and general Claude work was 25 of 67.</p>')
        out = ' '.join(check.project_name_problems(dec5, names))
        self.assertIn('"Second Look sessions"', out)
        self.assertIn('"general Claude sessions"', out)
        self.assertIn('"general Claude work"', out)
        fixed = ('<p>Very long sessions in your second-look project hold most of your usage.</p>'
                 '<p>The last month of that work sat in the second-look and claude-general projects.</p>'
                 '<p>Second Look reviews your sessions. Your product excellence work and your Portfolio 2026 sessions.</p>')
        self.assertEqual(check.project_name_problems(fixed, names)[:1], ['"Portfolio 2026 sessions" rewords the portfolio_2026 project; write its name as Second Look gives it, in plain text, and call it a project'])
        self.assertEqual(check.project_name_problems(fixed.replace('Portfolio 2026', 'portfolio_2026'), names), [])

    def test_project_names_come_from_the_collectors_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'run.json'
            path.write_text(json.dumps({'projects': {'project-1': 'claude-general', 'project-2': 'unknown'}}))
            self.assertEqual(check.project_names([str(path), str(Path(tmp) / 'missing.json')]), ['claude-general'])

    def test_checker_rejects_a_limit_described_by_its_effect(self):
        out = ' '.join(check.lint_problems('<p>When a session keeps going, the app pauses you before the work is done.</p>'))
        self.assertIn('found "pauses you"', out)
        self.assertEqual(check.lint_problems('<p>Your Claude Code 5-hour limit filled 4 times that week.</p>'), [])

    def test_checker_rejects_savings_lines_that_mostly_give_no_estimate(self):
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        wordless, changed = re.subn(r'<p class="try-saves"><span class="term".*?</p>', '<p class="try-saves">Means your rules load from one file.</p>', template, flags=re.S)
        self.assertGreaterEqual(changed, 3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.html'
            path.write_text(wordless)
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / 'check_report.py'), str(path), '--template', str(path),
                 '--candidates', str(SAMPLE_CANDIDATES)],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('savings lines give no estimate', result.stdout)

    def test_message_lengths_measure_user_text(self):
        wrapper = "<wonder-turn-context>Saved design preferences for this workspace.</wonder-turn-context>"
        texts = ["Fix the chart.", "<custom-card>Keep my markup exactly as written.</custom-card>"]
        for prefix in ("", wrapper):
            agg = collect.Agg("claude_code")
            for text in texts:
                agg.add_prompt(None, "session", prefix + text)
            agg.add_prompt(None, "session", wrapper)
            summary = collect.summarize(agg, 0)
            self.assertEqual(summary["median_prompt_chars"], sum(map(len, texts)) / 2)
            self.assertEqual(summary["short_prompt_share"], 0.5)
            self.assertEqual(summary["prompts"], 3)
        empty = collect.Agg("claude_code")
        empty.add_prompt(None, "session", wrapper)
        self.assertIsNone(collect.summarize(empty, 0)["median_prompt_chars"])
        self.assertIsNone(collect.summarize(empty, 0)["short_prompt_share"])

    def session(self, date, source='codex', category='research'):
        return dict(start=dt.datetime.fromisoformat(date).astimezone(), source=source, category=category,
                    prompts=3, briefable=1, briefed=1, corrections=1, refinements=2, build=1,
                    checked=True, restart=False, retyped=0, skilled=1, edited=1, agent_checked=1,
                    unchecked_ships=0, delegations={'research': 2}, read_heavy=0, unattended=0,
                    setups=0, parallel=0, repeat_of=0, usage=10.4, long=False, start_tokens=6)

    def test_daily_totals_preserve_weekly_metrics_and_boundaries(self):
        rows = collect.session_cube([self.session('2026-10-12T12:00:00'),
                                     self.session('2026-10-18T12:00:00'),
                                     self.session('2026-10-19T12:00:00')])
        self.assertEqual([(r['week'],r['sessions']) for r in rows], [('2026-10-12',2),('2026-10-19',1)])
        self.assertEqual([d['date'] for d in rows[0]['days']], ['2026-10-12','2026-10-18'])
        self.assertEqual(rows[0]['usage'],20)
        self.assertEqual(rows[0]['delegated_research'],4)
        self.assertEqual(check.cube_problems(rows,dt.date(2026,10,19)),[])
        for row in rows:
            for key,value in row.items():
                if isinstance(value,(int,float)):
                    self.assertEqual(sum(d[key] for d in row['days']),value)

    def test_checker_rejects_bad_daily_payload(self):
        row = collect.session_cube([self.session('2026-10-12T12:00:00')])[0]
        row['days'][0]['sessions'] += 1
        self.assertTrue(any('daily sessions' in p for p in check.cube_problems([row],dt.date(2026,10,19))))
        row['days'][0]['date'] = '2026-10-19'
        self.assertTrue(any('parent week' in p for p in check.cube_problems([row],dt.date(2026,10,19))))

    def claude_scope(self, home, days=400):
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
        agg = collect.claude_code(home, since)
        scope = collect.data_scope(home, [agg], {})
        return scope, next(s for s in scope['sources'] if s['id'] == 'claude_code'), agg

    def ago(self, days):
        return dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)

    def local_day(self, at):
        return at.astimezone().date().isoformat()

    def test_unreadable_claude_settings_leave_retention_unknown(self):
        for broken in ('not json', '[]', '{"cleanupPeriodDays": "soon"}', None):
            with self.subTest(settings=broken), tempfile.TemporaryDirectory() as home:
                fake.claude_code_log(home, 'old', [(self.ago(57), fake.OPENER)])
                settings = fake.claude_settings(home, broken or '{"cleanupPeriodDays": 365}')
                if broken is None:   # there, and refused: what a command sandbox does
                    settings.chmod(0)
                    if os.access(settings, os.R_OK):
                        self.skipTest('running as a user that ignores file permissions')
                scope, row, _ = self.claude_scope(home)
                self.assertIsNone(scope['retention_days'])
                self.assertEqual(scope['retention_read_issue'], 'invalid' if broken else 'unreadable')
                self.assertNotIn('at_retention_edge', scope)
                self.assertNotIn('cut', row)
                self.assertNotIn('read_issue', row)   # the logs themselves were read
                self.assertEqual(collect.context_files(home)['claude_cleanupPeriodDays'], scope['retention_read_issue'])

    def test_missing_claude_settings_mean_the_default_retention(self):
        for settings in (None, '{"theme": "dark"}'):
            with self.subTest(settings=settings), tempfile.TemporaryDirectory() as home:
                fake.claude_code_log(home, 'recent', [(self.ago(5), fake.OPENER)])
                if settings:
                    fake.claude_settings(home, settings)
                scope, row, _ = self.claude_scope(home)
                self.assertEqual(scope['retention_days'], 30)
                self.assertNotIn('retention_read_issue', scope)
                self.assertIs(scope['at_retention_edge'], False)
                self.assertNotIn('cut', row)

    def test_a_year_of_retention_with_old_logs_reports_nothing_deleted(self):
        with tempfile.TemporaryDirectory() as home:
            first = self.ago(138)
            fake.claude_settings(home, '{"cleanupPeriodDays": 365}')
            fake.claude_code_log(home, 'old', [(first, fake.OPENER)], modified=self.ago(8))
            fake.claude_code_log(home, 'recent', [(self.ago(2), fake.OPENER)], modified=self.ago(57))
            scope, row, _ = self.claude_scope(home)
            self.assertEqual(scope['retention_days'], 365)
            self.assertEqual(scope['oldest_claude_log'], self.local_day(first))
            self.assertIs(scope['at_retention_edge'], False)
            self.assertNotIn('cut', row)

    def test_an_old_session_in_a_recently_written_file_sets_the_oldest_log(self):
        with tempfile.TemporaryDirectory() as home:
            first = self.ago(138)
            fake.claude_code_log(home, 'moved', [(first, fake.OPENER)], modified=self.ago(8))
            fake.claude_code_log(home, 'untouched', [(self.ago(50), fake.OPENER)], modified=self.ago(57))
            scope, row, agg = self.claude_scope(home)
            # default retention, and logs from long before it: nothing here says weeks were deleted
            self.assertEqual(scope['retention_days'], 30)
            self.assertEqual(scope['oldest_claude_log'], self.local_day(first))
            self.assertEqual(scope['oldest_claude_log'], collect.coverage([agg])['claude_code']['first'])
            self.assertIs(scope['at_retention_edge'], False)
            self.assertNotIn('cut', row)

    def test_logs_that_stop_at_the_retention_limit_are_cut_at_the_first_session(self):
        with tempfile.TemporaryDirectory() as home:
            first = self.ago(29)
            fake.claude_settings(home, '{"cleanupPeriodDays": 30}')
            fake.claude_code_log(home, 'first', [(first, fake.OPENER)], modified=self.ago(3))
            fake.claude_code_log(home, 'recent', [(self.ago(1), fake.OPENER)])
            scope, row, agg = self.claude_scope(home)
            self.assertIs(scope['at_retention_edge'], True)
            self.assertEqual(row['cut'], self.local_day(first))
            self.assertEqual(row['cut'], collect.coverage([agg])['claude_code']['first'])
            self.assertEqual(scope['oldest_claude_log'], row['cut'])

    def test_context_an_app_adds_is_not_a_repeated_instruction(self):
        with tempfile.TemporaryDirectory() as home:
            rule = "Remember to run the linter and the unit tests before you commit anything."
            for i in range(4):
                fake.claude_code_log(home, f'canvas-{i}', [(self.ago(i + 1), fake.WONDER_CONTEXT + f"Design screen {i}. " + rule),
                                                           (self.ago(i + 1), "Carry on from this earlier turn: " + fake.WONDER_CONTEXT),
                                                           (self.ago(i + 1), "Apply this review feedback to the design. Each comment is placed at a point inside this node."),
                                                           (self.ago(i + 1), fake.WONDER_CONTEXT)])
                fake.claude_code_log(home, f'scheduled-{i}', [(self.ago(i + 1), fake.SCHEDULED)])
            fake.claude_code_log(home, 'markup', [(self.ago(1), "<saved-design-preferences>" + rule + "</saved-design-preferences>")])
            _, _, agg = self.claude_scope(home)
            phrases = collect.repeated_phrases(agg.prompts)
            self.assertTrue(phrases)
            said = " ".join(p['phrase'] for p in phrases)
            self.assertIn("run the linter and the unit tests", said)
            for boilerplate in ("comes first", "govern its conventions", "authorizes running commands", "follow only the latest", "align text left",
                                "changed in the notes folder", "inside this node"):
                self.assertNotIn(boilerplate, said)
            # the same tag typed by the user, with no app wrapper around it, still counts
            self.assertEqual(max(p['sessions'] for p in phrases), 5)

    def test_export_file_timestamp_is_not_latest_session(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home)/'export.json'; path.write_text('{}')
            scope = collect.data_scope(home,[],{'chatgpt':str(path)})
            row = next(s for s in scope['sources'] if s['id']=='chatgpt')
            self.assertEqual(row['state'],'export')
            self.assertIsNone(row['latest_session'])
            self.assertIn('through',scope)

    def test_review_app_marks_only_its_own_source(self):
        with tempfile.TemporaryDirectory() as home:
            (Path(home)/'.gemini/antigravity').mkdir(parents=True)
            sources = {r['id']: r for r in collect.data_scope(home, [], {}, 'antigravity')['sources']}
            self.assertIs(sources['antigravity']['review_app'], True)
            self.assertEqual(sources['antigravity']['state'], 'logs')
            self.assertNotIn('read_issue', sources['antigravity'])
            self.assertFalse(any('review_app' in r for i, r in sources.items() if i != 'antigravity'))

    def test_source_diagnostics_preserve_readable_sessions(self):
        with tempfile.TemporaryDirectory() as home:
            since = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
            log = Path(home)/'.claude/projects/example/session.jsonl'
            log.parent.mkdir(parents=True)
            log.write_text('broken JSON\n' + json.dumps({
                'type': 'user', 'timestamp': '2026-11-16T12:00:00Z',
                'message': {'role': 'user', 'content': 'Review this example.'},
            }))
            db = Path(home)/'.config/Cursor/User/globalStorage/state.vscdb'
            db.parent.mkdir(parents=True)
            db.write_text('unreadable database')
            export = Path(home)/'conversations.json'
            export.write_text('[{"chat_messages": []}]')
            aggs = [collect.claude_code(home, since), collect.cursor(home, since),
                    collect.chatgpt_export(str(export), since)]
            scope = collect.data_scope(home, aggs, {'chatgpt': str(export)})
            sources = {row['id']: row for row in scope['sources']}
            self.assertEqual(len(aggs[0].sessions), 1)
            self.assertEqual(sources['claude_code']['read_issue'], 'partial')
            self.assertEqual(sources['cursor']['read_issue'], 'unreadable')
            self.assertEqual(sources['chatgpt']['read_issue'], 'invalid_export')
            self.assertNotIn('read_issue', sources['gemini_web'])
            self.assertIsNone(sources['chatgpt']['latest_session'])
            result = subprocess.run([sys.executable, str(SCRIPTS/'collect.py'),
                                     '--home', home, '--check-cursor-access'],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout), {'status': 'unreadable', 'sessions': 0})
            self.assertEqual(db.read_text(), 'unreadable database')

    def test_blocked_grok_build_folder_reads_as_unreadable_not_missing(self):
        # a command sandbox refuses the folder, so even os.path.exists says no
        since = collect.dt.datetime(2026, 11, 1, tzinfo=collect.dt.timezone.utc)
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)/'.config/Cursor/User/globalStorage'
            folder.mkdir(parents=True)
            (folder/'state.vscdb').write_text('history')
            folder.chmod(0)
            try:
                if os.access(folder, os.R_OK):
                    self.skipTest('running as a user that ignores folder permissions')
                agg = collect.cursor(home, since)
                row = {r['id']: r for r in collect.data_scope(home, [agg], {})['sources']}['cursor']
            finally:
                folder.chmod(0o755)
            self.assertEqual(row['read_issue'], 'unreadable')
            self.assertEqual(row['state'], 'logs')

    def test_no_evidence_preflight_has_no_skills_promise(self):
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run([sys.executable,str(SCRIPTS/'collect.py'),'--home',home,'--days','14','--trend'],capture_output=True,text=True,check=True)
            data = json.loads(result.stdout)
            self.assertEqual(data['preflight']['status'],'no_session_evidence')
            self.assertEqual(data['preflight']['available_skill_files'],0)
            self.assertEqual(data['cube'],[])

    def test_weekly_only_history_remains_valid(self):
        row = collect.session_cube([self.session('2026-10-12T12:00:00')])[0]
        del row['days']
        self.assertEqual(check.cube_problems([row],dt.date(2026,10,19)),[])

    def test_projects_keep_separate_daily_and_weekly_totals(self):
        sessions = [self.session('2026-10-12T12:00:00') for _ in range(3)]
        sessions[0]['project'] = 'Atlas'
        sessions[1]['project'] = 'Streak'
        rows = collect.session_cube(sessions)
        self.assertEqual({r['project']: r['sessions'] for r in rows}, {'': 1, 'Atlas': 1, 'Streak': 1})
        self.assertEqual(check.cube_problems(rows, dt.date(2026,10,19)), [])
        self.assertTrue(any('repeats' in p for p in check.cube_problems(rows + rows[:1], dt.date(2026,10,19))))
        rows[0]['project'] = '/private/project'
        self.assertTrue(any('never a path' in p for p in check.cube_problems(rows, dt.date(2026,10,19))))

    def test_worktree_and_subfolder_resolve_to_main_repository(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)/'Atlas'
            (repo/'.git/worktrees/branch').mkdir(parents=True)
            (repo/'src').mkdir()
            worktree = Path(root)/'branch'
            worktree.mkdir()
            (worktree/'.git').write_text(f'gitdir: {repo}/.git/worktrees/branch\n')
            (repo/'.git/worktrees/branch/commondir').write_text('../..\n')
            self.assertEqual(collect.project_name(str(repo/'src')), 'Atlas')
            self.assertEqual(collect.project_name(str(worktree)), 'Atlas')
            self.assertEqual(collect.project_name(root), '')
            self.assertEqual(collect.project_name('relative/project'), '')

    def test_collectors_take_project_from_metadata_even_before_date_window(self):
        with tempfile.TemporaryDirectory() as home:
            repo = Path(home)/'Atlas'
            (repo/'.git').mkdir(parents=True)
            claude = Path(home)/'.claude/projects/test/session.jsonl'
            codex = Path(home)/'.codex/sessions/session.jsonl'
            claude.parent.mkdir(parents=True)
            codex.parent.mkdir(parents=True)
            old = '2026-10-01T12:00:00+00:00'
            new = '2026-10-12T12:00:00+00:00'
            claude.write_text('\n'.join(json.dumps(e) for e in [
                {'timestamp': old, 'cwd': str(repo)},
                {'timestamp': new, 'type': 'user', 'message': {'role': 'user', 'content': 'Please research this feature'}}]))
            codex.write_text('\n'.join(json.dumps(e) for e in [
                {'timestamp': old, 'type': 'session_meta', 'payload': {'cwd': str(repo)}},
                {'timestamp': new, 'payload': {'type': 'user_message', 'message': 'Please research this feature'}}]))
            since = dt.datetime.fromisoformat('2026-10-10T00:00:00+00:00')
            sessions = collect.sessions_of([collect.claude_code(home, since), collect.codex(home, since)])
            self.assertEqual(len(sessions), 2)
            self.assertEqual({s['project'] for s in sessions}, {'Atlas'})
            self.assertNotIn(str(repo), json.dumps(collect.session_cube(sessions)))

    def test_codex_helper_runs_are_not_counted_as_the_users_sessions(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)/'.codex/sessions/2026/10/12'
            at = dt.datetime.fromisoformat('2026-10-12T12:00:00+00:00')
            usage = {'timestamp': at.isoformat(), 'payload': {'type': 'token_count', 'info': {
                'total_token_usage': {'input_tokens': 900, 'output_tokens': 100},
                'last_token_usage': {'input_tokens': 900, 'output_tokens': 100}}}}
            fake.codex_session(folder, 'mine', [(at, 'Please research this feature')], extra=[usage])
            fake.codex_session(folder, 'reviewer', [(at, fake.HELPER)], source={'subagent': {'other': 'guardian'}}, extra=[usage])
            since = dt.datetime.fromisoformat('2026-10-10T00:00:00+00:00')
            agg = collect.codex(home, since)
            self.assertEqual(agg.sessions, {'mine'})
            self.assertEqual([k for k in collect.usage_by_session(home, since) if k[0] == 'codex'], [('codex', 'mine')])
            self.assertEqual({t['session']: t['main'] for t in collect.codex_turns(home, since)}, {'mine': True, 'reviewer': False})

    def test_lookup_carry_counts_lookup_results_on_the_replies_after_the_one_that_read_them(self):
        at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)
        def reply(mid, ctx, tools, side=False):
            usage = {"input_tokens": 0, "cache_read_input_tokens": ctx, "cache_creation_input_tokens": 0, "output_tokens": 100}
            return [{"type": "assistant", "timestamp": at.isoformat(), "isSidechain": side, "message": {
                "id": mid, "usage": usage, "content": [{"type": "tool_use", "name": n, "input": i}]}} for n, i in tools]
        rows = (reply("m1", 10_000, [("Read", {"file_path": "a.py"}), ("Grep", {"pattern": "x"})])   # one reply, two entries
                + reply("helper", 90_000, [("Read", {"file_path": "b.py"})], side=True)                 # a helper agent's own reading
                + reply("m2", 30_100, [("Bash", {"command": "npm test"})])    # the 20,000 tokens the lookups returned, read once
                + reply("m3", 30_200, [("Edit", {"file_path": "a.py"})])      # carried: 20,000 x 0.1
                + reply("m4", 160_000, [("Bash", {"command": "sed -n 1,9p a.py"})]))   # carried again, 10,000 of it past the long line
        with tempfile.TemporaryDirectory() as home:
            fake.jsonl(Path(home)/".claude/projects/app/crowded.jsonl", rows)
            folder = Path(home)/".codex/sessions/2026/12/01"
            def count(n, ctx):
                return {"timestamp": at.isoformat(), "type": "event_msg", "payload": {"type": "token_count", "info": {
                    "total_token_usage": {"input_tokens": n}, "last_token_usage": {"input_tokens": ctx, "output_tokens": 0}}}}
            def call(cmd):
                return {"timestamp": at.isoformat(), "type": "response_item", "payload": {
                    "type": "function_call", "name": "exec_command", "arguments": json.dumps({"cmd": cmd})}}
            fake.codex_session(folder, "lookups", [(at, "Find where the limit is read")], extra=[
                call("rg limit src"), count(1, 5_000), call("apply_patch"), count(2, 15_000), count(3, 16_000)])
            metered = collect.usage_by_session(home, at - dt.timedelta(days=1))
        claude = metered[("claude_code", "crowded")]
        self.assertEqual((claude["turns"], claude["lookup_carry"], claude["lookup_carry_long"]), (4, 4_000, 1_000))
        codex = metered[("codex", "lookups")]
        self.assertEqual((codex["lookup_carry"], codex["lookup_carry_long"]), (1_000, 0))

    def test_delegation_saving_is_the_lookup_carry_of_crowded_sessions(self):
        start = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
        row = dict(source="claude_code", start=start, first="Read the repo", peak=200_000, delegations={})
        rows = [dict(row, id="aaaaaaaa", read_heavy=True, reads=40, usage=100_000, lookup_carry=4_000, lookup_carry_long=1_000),
                dict(row, id="bbbbbbbb", read_heavy=False, reads=3, usage=100_000, lookup_carry=500, lookup_carry_long=0)]
        with mock.patch.object(collect, "evidence_id", lambda r: "claude_code:" + r["id"]):
            got = collect.delegation_summary(rows)
        # the whole usage of the crowded sessions is 50%; a helper agent saves the 2% their lookups cost after being read
        self.assertEqual((got["read_heavy_usage_share"], got["lookup_carry_share"], got["lookup_carry_share_without_long"]),
                         (0.5, 0.02, 0.015))

    def test_checker_holds_the_helper_agent_saving_to_the_lookup_carry(self):
        def card(cid, saves):
            return (f'<article id="{cid}" class="icard"><div class="ic-head"><h3>t</h3></div><section class="try">'
                    f'<p class="try-saves"><span class="term" tabindex="0" aria-describedby="s-{cid}">{saves}'
                    f'<span class="term-card" role="tooltip" id="s-{cid}"><span class="saves-how">About 22% of about 81% is about 18%.</span>'
                    '</span></span></p></section></article>')
        record = {"candidates": [
            {"card": "p-long", "area": "usage", "decision": "kept", "evidence": ["usage.long_share", "claude_code:26b786f2"]},
            {"card": "p-reads", "area": "delegation", "decision": "kept", "evidence": ["delegation.read_heavy_usage_share", "claude_code:26b786f2"]}]}
        # the Dec 5 Grok Build report's numbers, with what this collector adds
        deleg = {"read_heavy_usage_share": 0.38, "lookup_carry_share": 0.031, "lookup_carry_share_without_long": 0.008,
                 "read_heavy_reread_share": 0.12}
        def problems(reads, long="About 18% of your Claude Code and Codex usage", **change):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"run.json"
                path.write_text(json.dumps({"preflight": {"all_history": False}, "delegation": dict(deleg, **change)}))
                html = card("p-long", long) + card("p-reads", reads)
                return check.usage_saving_problems(html, record, [str(path)])
        dec5 = problems("About 38% of your Claude Code and Codex usage")
        self.assertEqual(len(dec5), 1)
        self.assertIn("whole usage of the sessions crowded with lookups", dec5[0])
        self.assertEqual(problems("About 1% of your Claude Code and Codex usage"), [])
        # beside the long-session card, the part past the long line is already counted there
        self.assertIn("lookup_carry_share_without_long is 0.8%", problems("About 3% of your Claude Code and Codex usage")[0])
        self.assertEqual(problems("About 3% of your Claude Code and Codex usage", long="Fewer restarts"), [])
        # two cards never claim more of the crowded sessions than they used
        over = problems("About 1% of your Claude Code and Codex usage", read_heavy_reread_share=0.38)
        self.assertEqual(len(over), 1)
        self.assertIn("claim 39% of usage from sessions that used 38%", over[0])
        # a collector run from before the lookup carry still catches the whole-usage saving
        old = problems("About 38% of your Claude Code and Codex usage", lookup_carry_share=None,
                       lookup_carry_share_without_long=None, read_heavy_reread_share=None)
        self.assertEqual(len(old), 1)

    def test_helper_agent_card_goes_when_the_long_session_card_covers_its_saving(self):
        def card(cid, saves):
            return f'<article id="{cid}" class="icard"><section class="try"><p class="try-saves">{saves}</p></section></article>'
        long = {"card": "p-long", "area": "usage", "decision": "kept", "evidence": ["usage.long_share", "claude_code:aaaaaaaa"]}
        reads = {"card": "p-reads", "area": "delegation", "decision": "kept", "evidence": ["claude_code:aaaaaaaa", "claude_code:bbbbbbbb"]}
        def problems(*candidates, without_long=0.004, saves="Fewer lookups re-read in your main session", long_saves="About 20% of your Claude Code usage"):
            deleg = {"sessions": 60, "read_heavy_usage_share": 0.35, "lookup_carry_share": 0.03,
                     "lookup_carry_share_without_long": without_long, "read_heavy_reread_share": 0.12}
            record = {"areas": {"delegation": {"status": "checked", "note": "Read the crowded sessions."}}, "candidates": list(candidates)}
            html = "".join(card(c["card"], long_saves if c["card"] == "p-long" else saves) for c in candidates if c["decision"] == "kept")
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"run.json"
                path.write_text(json.dumps({"preflight": {"all_history": False}, "delegation": deleg}))
                return check.usage_saving_problems(html, record, [str(path)]) + check.signal_problems(record, [str(path)])
        covered = problems(long, reads)
        self.assertEqual(len(covered), 1)
        self.assertIn("p-reads", covered[0])
        self.assertIn("p-long", covered[0])
        self.assertIn("lookup_carry_share_without_long is 0.4%", covered[0])
        # the long-session card covers it whether or not its own saving line has a number
        self.assertEqual(len(problems(long, reads, long_saves="Fewer limits")), 1)
        # dropped with its reason, the delegation area stays checked and the strong signal stays considered
        dropped = {"area": "delegation", "decision": "dropped", "evidence": reads["evidence"],
                   "reason": "The long-session card covers it: delegation.lookup_carry_share_without_long is 0.4%."}
        self.assertEqual(problems(long, dropped), [])
        self.assertEqual(len(problems(long)), 1)   # leaving the candidate out is not dropping it
        # it stands with no long-session card, kept or merged into one card, and when its own saving rounds to 1% or more
        self.assertEqual(problems(reads), [])
        self.assertEqual(problems(dict(long, decision="dropped", card=None), reads), [])
        self.assertEqual(problems(dict(long, card="p-reads"), reads), [])
        self.assertEqual(problems(long, reads, without_long=0.012, saves="About 1% of your Claude Code and Codex usage"), [])
        # 0.5% rounds up, for the card and for its saving line
        self.assertEqual(problems(long, reads, without_long=0.005, saves="About 1% of your Claude Code and Codex usage"), [])
        # a collector run from before this number says nothing about it
        self.assertEqual(problems(long, reads, without_long=None), [])

    def test_review_notes_stay_folded_in_settings_without_copy_or_sidebar_link(self):
        template = (SCRIPTS.parent / "report-template.html").read_text(encoding="utf-8")
        self.assertEqual(check.review_log_problems(template), [])
        scope = 'const SCOPE = {"sources": [{"id": "claude_ai", "state": "sampled"}, {"id": "codex", "state": "not_readable"}]};\n'
        section = '<section class="icard" id="review-log" aria-labelledby="review-log-title"%s><h3>Notes for your next review</h3><details class="nested"><summary>View notes</summary><div class="body">%s</div></details></section>'
        side = '<div class="side-about" id="side-about">%s</div></aside>'
        good = side % "" + section % ("", "<pre># Second Look profile</pre>") + scope
        self.assertEqual(check.review_log_problems(good), [])
        self.assertTrue(any("hidden" in p for p in check.review_log_problems(side % "" + section % (" hidden", "<pre></pre>") + scope)))
        self.assertTrue(any("Copy" in p for p in check.review_log_problems(
            side % "" + section % ("", '<div class="field"><button type="button" class="copy">Copy</button><pre>x</pre></div>') + scope)))
        self.assertTrue(any("sidebar" in p for p in check.review_log_problems(
            side % '<a class="side-about-link" href="#review-log">Profile and review log</a>' + section % ("", "<pre>x</pre>") + scope)))
        self.assertTrue(any("#review-log" in p for p in check.review_log_problems(side % "" + scope)))


if __name__ == '__main__':
    unittest.main()
