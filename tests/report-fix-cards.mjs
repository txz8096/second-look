// Run with the same Playwright and Chrome overrides as report-designs.mjs.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const output = process.env.SECOND_LOOK_QA_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-fix-cards-'));
fs.mkdirSync(output, {recursive: true});
const fixture = path.join(output, 'report.html');
fs.writeFileSync(fixture, fs.readFileSync(path.join(root, 'plugins/second-look/skills/second-look/report-template.html')));
const url = process.env.SECOND_LOOK_REPORT_URL || pathToFileURL(fixture).href;
const browser = await chromium.launch({
  executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  headless: true,
});

try {
  for (const width of [1440, 390, 320]) for (const theme of ['dark', 'light']) {
    const page = await browser.newPage({viewport: {width, height: 1000}, reducedMotion: 'reduce'});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.addInitScript(() => {
      Object.defineProperty(navigator, 'clipboard', {value: {
        writeText: async text => { window.copiedFix = text; },
      }});
    });
    await page.goto(url + '#part-2');
    await page.evaluate(mode => { document.documentElement.dataset.mode = mode; }, theme);
    const cards = page.locator('#part-2 > .icard');
    assert.equal(await cards.count(), 8);
    // the project retro card comes last and shows no saving
    assert.equal(await cards.last().getAttribute('id'), 'p-retro');
    assert.equal(await page.locator('#p-retro .try-saves').count(), 0);
    assert.equal(await page.locator('#p-retro .fix-approve').count(), 1);
    assert.equal(await page.getByText('What happens', {exact: true}).count(), 0);
    assert.equal(await page.locator('#part-2 .try-saves .term-card').count(), 5);
    assert.doesNotMatch(await page.locator('#trends').textContent(), /Savings are estimates|one odd week|spot-checks a dozen sessions/);
    for (const estimate of await page.locator('#part-2 .try-saves > .term').all()) {
      const tooltip = estimate.locator('.term-card');
      assert.equal(await estimate.getAttribute('aria-describedby'), await tooltip.getAttribute('id'));
      assert.equal(await tooltip.isVisible(), false);
      await estimate.hover();
      assert.equal(await tooltip.isVisible(), true);
      const anchorBox = await estimate.boundingBox();
      const tooltipBox = await tooltip.boundingBox();
      assert.ok(tooltipBox.x >= 0 && tooltipBox.x + tooltipBox.width <= width);
      if (width === 1440) assert.ok(tooltipBox.x > anchorBox.x + anchorBox.width);
      await page.keyboard.press('Escape');
      assert.equal(await tooltip.isVisible(), false);
      await page.mouse.move(0, 0);
      await estimate.focus();
      assert.equal(await tooltip.isVisible(), true);
      await estimate.blur();
      assert.equal(await tooltip.isVisible(), false);
    }
    const savings = page.locator('#try-brief .saves-how');
    assert.match(await savings.textContent(), /2 fewer restarts per week × 15 minutes/);
    await page.locator('#try-brief .term').hover();
    await page.locator('#try-brief').screenshot({path: path.join(output, `${width}-${theme}-savings-tooltip.png`)});
    await page.mouse.move(0, 0);
    for (const card of await cards.all()) {
      const summary = card.locator(':scope > .ic-summary');
      const title = await card.locator('h3').innerText();
      assert.ok((await summary.innerText()).split(/\s+/).length > title.split(/\s+/).length + 10);
      assert.equal(await summary.evaluate(node => getComputedStyle(node).textAlign), 'left');
      const evidence = card.locator('details.ic-evidence');
      const toggle = evidence.locator(':scope > summary');
      assert.equal(await evidence.getAttribute('open'), null);
      assert.equal((await toggle.innerText()).trim(), 'Evidence');
      assert.ok((await toggle.boundingBox()).height >= 44);
      assert.equal(await evidence.locator('.ic-ev').isVisible(), false);
      await toggle.focus();
      await page.keyboard.press('Enter');
      assert.equal(await evidence.evaluate(node => node.open), true);
      assert.equal(await evidence.locator('dt, dl').count(), 0);
      assert.doesNotMatch(await evidence.innerText(), /Why it matters/);
      // every card's evidence names its window; the retro card's is the 90 days its projects are picked from, and
      // the routines card's is the 60 days of requests it reads
      assert.match(await evidence.locator('.ic-ev').innerText(), /last 4 weeks|last 60 days|last 90 days/);
      assert.equal(await card.locator('.try').isVisible(), true);
      await page.keyboard.press('Space');
      assert.equal(await evidence.evaluate(node => node.open), false);
      assert.equal(await toggle.evaluate(node => node === document.activeElement), true);
    }
    await page.locator('#part-2').screenshot({path: path.join(output, `${width}-${theme}-collapsed.png`)});
    const rules = page.locator('#p-rules .ic-evidence');
    const comparison = page.locator('#p-rules .ic-evidence + .ic-rule-comparison');
    assert.equal(await page.locator('.ic-rule-comparison').count(), 1);
    const comparisonToggle = comparison.locator(':scope > summary');
    assert.equal(await comparison.getAttribute('open'), null);
    assert.equal(await comparison.locator('table').isVisible(), false);
    assert.ok((await comparisonToggle.boundingBox()).height >= 44);
    assert.equal(await comparison.evaluate(node => getComputedStyle(node).borderBottomWidth), '0px');
    await comparisonToggle.focus();
    await page.keyboard.press('Enter');
    assert.equal(await rules.evaluate(node => node.open), false);
    assert.equal(await comparison.locator('table').isVisible(), true);
    assert.equal(await comparison.locator('tbody tr').count(), 4);
    const prompt = await page.locator('#try-rules pre').textContent();
    for (const app of await comparison.locator('thead th:not(:first-child)').allTextContents()) {
      assert.ok(prompt.includes(app), `Copyable prompt must name ${app}`);
    }
    assert.match(prompt, /where to paste the exact missing text/);
    const viewPrompt = page.locator('#try-rules details.try-prompt');
    assert.equal(await viewPrompt.getAttribute('open'), null);
    await viewPrompt.locator(':scope > summary').click();
    await page.locator('#try-rules button.copy').click();
    assert.equal(await page.evaluate(() => window.copiedFix), prompt);
    await viewPrompt.locator(':scope > summary').click();
    // the deleted-weeks panels (Overview chart, habit-chart cards) carry their request in data-prompt: one "Keep a year of logs" button for Claude Code, under the link limit, no Decline
    for (const panel of await page.locator('section.try[data-prompt]').all()) {
      assert.equal(await panel.getAttribute('data-app'), 'claude-desktop');
      assert.ok((await panel.getAttribute('data-prompt')).length <= 1800);
      assert.match(await panel.getAttribute('data-prompt'), /cleanupPeriodDays to 365/);
      assert.equal((await panel.locator('.fix-approve').textContent()).trim(), 'Keep a year of logs');
      assert.equal(await panel.locator('.fix-decline, .fix-undo').count(), 0);
    }
    // every fix panel: an app to open, a prompt under the link limit, Open in <app> in the head beside the text, no Decline
    for (const panel of await page.locator('section.try[data-app]:not([data-prompt])').all()) {
      const app = await panel.getAttribute('data-app');
      assert.match(app, /^(codex|claude-desktop|copy)$/);
      assert.ok((await panel.locator('.try-prompt pre').textContent()).length <= 1800);
      if (!await panel.isVisible()) continue;
      assert.equal(await panel.locator('.fix-approve').isVisible(), true);
      assert.equal((await panel.locator('.fix-approve').innerText()).trim(),
        app === 'copy' ? 'Copy prompt' : `Open in ${await panel.getAttribute('data-app-name')}`);
      assert.equal(await panel.locator('.try-do').count(), 0);
      assert.equal((await panel.locator('.prompt-note').textContent()).trim(), app === 'copy'
        ? 'You can edit this prompt before you copy it.'
        : `You can edit this prompt before you copy or open in ${await panel.getAttribute('data-app-name')}.`);
      assert.equal(await panel.locator('.fix-decline, .fix-undo').count(), 0);
      assert.equal(await panel.locator('.try-head > .fix-actions .fix-approve').count(), 1);
      if (width === 1440) {
        const text = await panel.locator('.try-head > .try-text').boundingBox(), btn = await panel.locator('.fix-approve').boundingBox();
        assert.ok(btn.x >= text.x + text.width, `${await panel.getAttribute('id')}: Open sits beside the text on desktop`);
      }
      // inside a table row the open action is a link; a pink panel keeps its filled button
      const look = await panel.locator('.fix-approve').evaluate(node => { const s = getComputedStyle(node); return [s.textDecorationLine, s.backgroundColor]; });
      if (await panel.evaluate(node => node.classList.contains('try-inline'))) assert.deepEqual(look, ['underline', 'rgba(0, 0, 0, 0)']);
      else assert.notEqual(look[1], 'rgba(0, 0, 0, 0)');
    }
    const brief = page.locator('#p-brief > .ic-evidence');
    await brief.locator(':scope > summary').click();
    assert.match(await brief.locator('blockquote').innerText(), /settings screen for atlas/);
    assert.match(await brief.locator('blockquote + .def').innerText(), /5–8 messages/);
    assert.equal(await page.locator('#part-2 .ic-summary, #part-2 .ic-evidence summary, #part-2 .ic-rule-comparison summary, #part-2 .ic-evidence .ic-ev, #part-2 .try').evaluateAll(nodes => nodes.every(node => {
      const box = node.getBoundingClientRect();
      return !box.width || (box.left >= 0 && box.right <= innerWidth);
    })), true);
    await comparisonToggle.click();
    await rules.locator(':scope > summary').click();
    await page.evaluate(() => window.dispatchEvent(new Event('beforeprint')));
    assert.equal(await page.locator('.ic-evidence:not([open]), .ic-rule-comparison:not([open])').count(), 0);
    await page.emulateMedia({media: 'print'});
    assert.equal(await comparison.locator('tbody').isVisible(), true);
    await page.emulateMedia({media: 'screen'});
    await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
    assert.equal(await rules.evaluate(node => node.open), true);
    assert.equal(await brief.evaluate(node => node.open), true);
    assert.equal(await comparison.evaluate(node => node.open), false);
    assert.equal(await page.locator('.ic-evidence[open]').count(), 2);
    // opening a panel says it was sent, and nothing is remembered after a reload
    const briefFix = page.locator('#try-brief');
    await briefFix.evaluate(node => { node.dataset.app = 'copy'; });
    await briefFix.locator('.fix-approve').click();
    assert.match(await briefFix.locator('.fix-status').innerText(), /^Prompt copied/);
    await page.reload();
    assert.equal(await briefFix.locator('.fix-status').innerText(), '');
    assert.equal((await briefFix.locator('.fix-approve').innerText()).trim(), 'Open in Codex');
    // the open button on a copy-only panel copies the full prompt and says so
    const model = page.locator('#try-model');
    await model.evaluate(node => { node.dataset.app = 'copy'; });
    await model.locator('.fix-approve').click();
    assert.equal(await page.evaluate(() => window.copiedFix), await model.locator('.try-prompt pre').textContent());
    assert.match(await model.locator('.fix-status').innerText(), /^Prompt copied/);
    await page.locator('#p-rules').screenshot({path: path.join(output, `${width}-${theme}-rules-expanded.png`)});
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`PASS ${width} ${theme}: summaries, keyboard disclosure, supporting evidence, print state, overflow`);
  }
  const page = await browser.newPage({javaScriptEnabled: false, viewport: {width: 390, height: 844}});
  await page.goto(url + '#part-2');
  const toggle = page.locator('#p-rules .ic-evidence > summary');
  await toggle.focus();
  await page.keyboard.press('Enter');
  assert.equal(await page.locator('#p-rules .ic-ev').isVisible(), true);
  await page.keyboard.press('Space');
  assert.equal(await page.locator('#p-rules .ic-ev').isVisible(), false);
  await page.close();
  console.log('PASS native evidence disclosure with JavaScript disabled. Evidence: ' + output);
  // The collector couldn't read Claude Code's retention setting: the report says so, and offers no "Keep a year of logs"
  // button and no claim about how many days Claude Code keeps.
  const template = fs.readFileSync(fixture, 'utf8'), known = 'const SCOPE = {"retention_days": 30, ';
  assert.ok(template.includes(known), 'The sample SCOPE must open with retention_days for this check');
  const unknownFixture = path.join(output, 'retention-unknown.html');
  fs.writeFileSync(unknownFixture, template.replace(known, 'const SCOPE = {"retention_days": null, "retention_read_issue": "unreadable", '));
  const shown = async report => {
    const errors = [];
    report.on('pageerror', error => errors.push(error.message));
    await report.goto(pathToFileURL(report === unknown ? unknownFixture : fixture).href);
    const text = await report.evaluate(() => { const body = document.body.cloneNode(true);
      body.querySelectorAll('script, style, template').forEach(node => node.remove()); return body.textContent; });
    return {errors, text, keep: await report.locator('section.try[data-prompt]').count()};
  };
  const unknown = await browser.newPage({viewport: {width: 1440, height: 1000}});
  const sample = await browser.newPage({viewport: {width: 1440, height: 1000}});
  const [without, withSetting] = [await shown(unknown), await shown(sample)];
  assert.deepEqual(without.errors, []);
  assert.equal(without.keep, 0);
  assert.doesNotMatch(without.text, /Keep a year of logs|null days|undefined days|deletes its logs after|keeps \d+ days|keeps a year of logs/);
  assert.match(without.text, /couldn’t read Claude Code’s retention setting/);
  // the same sample with the setting read still offers the button, so the check above can fail
  assert.ok(withSetting.keep > 0);
  assert.match(withSetting.text, /Keep a year of logs/);
  await unknown.close();
  await sample.close();
  console.log('PASS unknown Claude Code retention: no Keep button, no retention claim');
} finally {
  await browser.close();
}
