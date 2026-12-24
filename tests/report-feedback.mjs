// The feedback popover against a running inbox. Start it first:
//   cd feedback-worker && npx wrangler d1 execute second-look-feedback --local --file=schema.sql
//   printf 'DEV_INBOX=1\n' > .dev.vars && npx wrangler dev --host localhost --port 8787
// Run with the same Playwright and Chrome overrides as report-designs.mjs. SECOND_LOOK_FEEDBACK_URL picks another inbox.
// One run sends five entries; the inbox allows ten a minute, so wait a minute between runs.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const output = process.env.SECOND_LOOK_QA_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-feedback-'));
fs.mkdirSync(output, {recursive: true});
const inboxBase = process.env.SECOND_LOOK_FEEDBACK_URL || 'http://localhost:8787';
const endpoint = inboxBase + '/v1/feedback';
const template = fs.readFileSync(path.join(root, 'plugins/second-look/skills/second-look/report-template.html'), 'utf8');
const fixture = path.join(output, 'report.html');
fs.writeFileSync(fixture, template);
// a real PNG, so the inbox's type check passes
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEklEQVR4nGP4z8DAwMDAwMAAABj4Af/6v3n8AAAAAElFTkSuQmCC', 'base64');
const pngPath = path.join(output, 'shot.png');
fs.writeFileSync(pngPath, png);

const inbox = async () => {
  const html = await (await fetch(inboxBase + '/inbox')).text();
  return {count: Number(html.match(/Feedback inbox · (\d+)/)[1]), html};
};
// the hosted sample: the same file served over http, so the request carries a real origin
const server = http.createServer((req, res) => { res.setHeader('Content-Type', 'text/html; charset=utf-8'); res.end(template); });
await new Promise(r => server.listen(0, '127.0.0.1', r));
const hosted = `http://127.0.0.1:${server.address().port}/sample-report.html`;

const browser = await chromium.launch({
  executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  headless: true,
});
const openPage = async (url, {width = 1440, theme = 'dark'} = {}) => {
  const page = await browser.newPage({viewport: {width, height: 1000}, reducedMotion: 'reduce'});
  const errors = [], sent = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', r => { if (r.url().startsWith(inboxBase)) sent.push(r); });
  await page.route('https://fonts.googleapis.com/**', r => r.abort());
  await page.route('https://fonts.gstatic.com/**', r => r.abort());
  await page.goto(url);
  await page.evaluate(([mode, ep]) => {
    if (mode === 'light') document.documentElement.dataset.mode = 'light';
    document.getElementById('fb').dataset.endpoint = ep;
  }, [theme, endpoint]);
  return {page, errors, sent};
};
const note = 'Test note ' + Date.now();

try {
  // 1. A downloaded report: pick a chip, add an image, send, see the receipt; the inbox has exactly one entry with the image
  {
    const before = (await inbox()).count;
    const {page, errors, sent} = await openPage(pathToFileURL(fixture).href + '#part-2');
    const btn = page.locator('#report-issue');
    await btn.click();
    assert.equal(await btn.getAttribute('aria-expanded'), 'true');
    assert.ok(await page.locator('#fb-send').isDisabled(), 'Send waits for a chip');
    assert.equal(await page.locator('#fb-title').innerText(), 'Help us improve');
    assert.equal(await page.locator('#fb-note-l').innerText(), 'What would you like to share?', 'note and screenshot show before a chip');
    assert.equal(await page.locator('#fb-note').getAttribute('placeholder'), 'Write your feedback here.');
    assert.ok(await page.locator('#fb-shot').isVisible() && await page.locator('#fb-section-f').isHidden());
    await page.getByText('Something broke', {exact: true}).click();
    assert.equal(await page.locator('#fb-section-l').innerText(), 'Where did it break?');
    assert.equal(await page.locator('#fb-section').inputValue(), 'recommendations', 'defaults to the page the reader is on');
    assert.ok(await page.locator('#fb-note-opt').isVisible());
    assert.equal(await page.locator('#fb-note').getAttribute('placeholder'), 'What happened just before it broke?');
    await page.locator('#fb-note').fill(note);
    // choose, remove, then paste
    await page.locator('#fb-file').setInputFiles(pngPath);
    await page.locator('#fb-thumb').waitFor();
    await page.locator('#fb-remove').click();
    assert.ok(await page.locator('#fb-thumb').isHidden());
    await page.evaluate(async b64 => {
      const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
      const dt = new DataTransfer();
      dt.items.add(new File([bytes], 'image.png', {type: 'image/png'}));
      document.getElementById('fb-note').dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
    }, png.toString('base64'));
    await page.locator('#fb-thumb').waitFor();
    assert.match(await page.locator('#fb-thumb-name').innerText(), /^Pasted image · \d+ KB$/);
    assert.equal(sent.length, 0, 'no request before Send');
    await page.screenshot({path: path.join(output, 'file-filled.png')});
    await page.locator('#fb-send').click();
    await page.locator('#fb-done').waitFor();
    assert.ok(await page.locator('#fb-done-t').evaluate(el => el === document.activeElement), 'receipt takes focus');
    assert.equal(sent.length, 1, 'one request');
    const body = sent[0].postData() || '';
    for (const field of ['id', 'kind', 'section', 'note', 'image']) assert.ok(body.includes(`name="${field}"`), field);
    assert.ok(!body.includes('name="impact"'), 'no impact field');
    assert.ok(!/Same rules|beta-feedback/.test(body), 'no recommendation titles or report text in the request');
    await page.screenshot({path: path.join(output, 'file-receipt.png')});
    const after = await inbox();
    assert.equal(after.count, before + 1, 'exactly one new entry');
    assert.ok(after.html.includes(note) && /<img src="\/inbox\/shots\//.test(after.html), 'entry has the note and image');
    assert.match(after.html, new RegExp(note + '[\\s\\S]*?<span>file</span>'), 'origin recorded as file');
    // closing after the receipt starts a fresh draft
    await page.locator('#fb-done [data-fb-close]').first().click();
    assert.ok(await btn.evaluate(el => el === document.activeElement), 'focus returns to Feedback');
    await btn.click();
    assert.equal(await page.locator('input[name="kind"]:checked').count(), 0);
    assert.deepEqual(errors, []);
    await page.close();
  }

  // 2. The connection drops after the inbox saved it: the draft stays, Try again sends the same id, and the inbox still has one entry
  {
    const before = (await inbox()).count;
    const {page, errors} = await openPage(pathToFileURL(fixture).href + '#part-3');
    let calls = 0;
    await page.route(endpoint, async route => {
      calls += 1;
      if (calls === 1) { await route.fetch(); await route.abort('connectionreset'); } else await route.continue();
    });
    await page.locator('#report-issue').click();
    await page.getByText('A recommendation missed', {exact: true}).click();
    assert.equal(await page.locator('#fb-section-l').innerText(), 'Where was it?');
    assert.equal(await page.locator('#fb-section').inputValue(), 'skills', 'Skills fixes count as recommendations too');
    await page.locator('#fb-note').fill(note + ' retry');
    await page.locator('#fb-file').setInputFiles(pngPath);
    await page.locator('#fb-send').click();
    await page.locator('#fb-err').waitFor();
    assert.match(await page.locator('#fb-err').innerText(), /draft is still here/);
    assert.equal(await page.locator('#fb-send').innerText(), 'Try again');
    assert.equal(await page.locator('#fb-note').inputValue(), note + ' retry');
    assert.ok(await page.locator('#fb-thumb').isVisible(), 'image kept');
    await page.screenshot({path: path.join(output, 'retry-error.png')});
    await page.locator('#fb-send').click();
    await page.locator('#fb-done').waitFor();
    assert.equal(calls, 2);
    assert.equal((await inbox()).count, before + 1, 'retry did not add a second entry');
    assert.deepEqual(errors, []);
    await page.close();
  }

  // 3. Chips that ask a question need an answer; close and reopen keeps the draft; Escape closes
  {
    const {page, errors, sent} = await openPage(pathToFileURL(fixture).href + '#overview');
    await page.locator('#report-issue').click();
    await page.getByText('An idea', {exact: true}).click();
    assert.ok(await page.locator('#fb-section-f').isHidden());
    assert.equal(await page.locator('#fb-note-l').innerText(), 'What would you like to do?');
    assert.ok(await page.locator('#fb-note-opt').isHidden());
    await page.locator('#fb-send').click();
    assert.equal(await page.locator('#fb-err').innerText(), 'Add a few words before you send.');
    assert.equal(sent.length, 0);
    await page.locator('#fb-note').fill('Keep this draft');
    await page.keyboard.press('Escape');
    assert.ok(await page.locator('#fb').isHidden());
    await page.locator('#report-issue').click();
    assert.equal(await page.locator('#fb-note').inputValue(), 'Keep this draft');
    await page.mouse.click(20, 900);
    assert.ok(await page.locator('#fb').isHidden(), 'click away closes');
    assert.deepEqual(errors, []);
    await page.close();
  }

  // 4. The hosted sample: same flow over http
  {
    const before = (await inbox()).count;
    const {page, errors} = await openPage(hosted + '#part-1');
    await page.locator('#report-issue').click();
    await page.getByText('Something I liked', {exact: true}).click();
    assert.equal(await page.locator('#fb-section').inputValue(), 'habits');
    assert.equal(await page.locator('#fb-section-l').innerText(), 'Which part worked well?');
    await page.locator('#fb-note').fill(note + ' hosted');
    await page.locator('#fb-send').click();
    await page.locator('#fb-done').waitFor();
    const after = await inbox();
    assert.equal(after.count, before + 1);
    assert.match(after.html, new RegExp(note + ' hosted[\\s\\S]*?<span>local</span>'));
    assert.deepEqual(errors, []);
    await page.close();
  }

  // 5. The inbox is down: the reader sees the error, not a receipt
  {
    const {page} = await openPage(pathToFileURL(fixture).href);
    await page.route(endpoint, r => r.fulfill({status: 500, body: '{"ok":false}'}));
    await page.locator('#report-issue').click();
    await page.getByText('Something else', {exact: true}).click();
    await page.locator('#fb-note').fill('x');
    await page.locator('#fb-send').click();
    await page.locator('#fb-err').waitFor();
    assert.equal(await page.locator('#fb-err').innerText(), 'The inbox couldn’t save this. Your draft is still here.');
    assert.ok(await page.locator('#fb-done').isHidden());
    await page.unroute(endpoint);
    await page.route(endpoint, r => r.fulfill({status: 429, body: '{"ok":false}'}));
    await page.locator('#fb-send').click();
    await page.waitForFunction(() => document.getElementById('fb-err').textContent.startsWith('Too many'));
    assert.equal(await page.locator('#fb-err').innerText(), 'Too many sends in a row. Wait a minute, then try again.');
    await page.close();
  }

  // 6. Layout: the popover stays on screen and nothing scrolls sideways
  for (const width of [1440, 720, 390, 320]) for (const theme of ['dark', 'light']) {
    const {page, errors} = await openPage(pathToFileURL(fixture).href + '#part-2', {width, theme});
    const pageWidth = () => page.evaluate(() => document.documentElement.scrollWidth);
    const closedWidth = await pageWidth();
    await page.locator('#report-issue').click();
    await page.getByText('Something broke', {exact: true}).click();
    await page.locator('#fb-file').setInputFiles(pngPath);
    await page.locator('#fb-thumb').waitFor();
    const r = await page.locator('#fb').boundingBox();
    assert.ok(r.x >= 0 && r.x + r.width <= width, `popover inside the viewport at ${width}`);
    assert.ok(await pageWidth() <= Math.max(closedWidth, width), `the popover adds no sideways scroll at ${width}`);
    assert.ok(await page.locator('#fb').evaluate(el => el.scrollWidth <= el.clientWidth), `popover content fits at ${width}`);
    await page.screenshot({path: path.join(output, `layout-${width}-${theme}.png`)});
    assert.deepEqual(errors, []);
    await page.close();
  }
  console.log('feedback checks passed; screenshots in ' + output);
} finally {
  await browser.close();
  server.close();
}
