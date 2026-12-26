// Run with Playwright installed, or SECOND_LOOK_PLAYWRIGHT pointing to its module.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = fs.readFileSync(process.env.SECOND_LOOK_TEMPLATE || path.join(root, 'plugins/second-look/skills/second-look/report-template.html'), 'utf8');
const output = process.env.SECOND_LOOK_QA_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-designs-'));
fs.mkdirSync(output, {recursive:true});
const chrome = process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const fixture = (name, text) => { const file = path.join(output, name+'.html'); fs.writeFileSync(file,text); return 'file://'+file; };
const main = fixture('sample', source);
(async () => {
 const browser = await chromium.launch({executablePath:chrome, headless:true});
 try {
  for (const width of [1440,390,320]) for (const theme of ['dark','light']) {
   const page = await browser.newPage({viewport:{width,height:1000},reducedMotion:'reduce'}), errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('https://**/*',r=>r.abort());
   await page.goto(main+'#part-1');
   await page.evaluate(t=>document.documentElement.dataset.mode=t,theme);
   if (width === 1440 && theme === 'dark') {
    const questions = await page.locator('#habit-questions a').all();
    assert.equal(questions.length, 5);
    const coverage = await page.locator('#coverage-card').textContent();
    assert.match(coverage, /Claude Code · Since Aug 3/);
    for (const question of questions) {
     await question.click();
     assert.equal(await page.locator('#coverage-card').textContent(), coverage);
     const charts = await page.locator('.grp-panel:visible .chart-plot svg').evaluateAll(plots =>
      plots.map(plot => {
       const firstPoint = plot.querySelector('path[stroke="var(--series)"]').getAttribute('d').match(/^M([\d.]+)/);
       return Number(firstPoint?.[1]) === Number(plot.querySelector('line').getAttribute('x1'));
      }));
     assert.ok(charts.length && charts.every(Boolean), 'Sample charts start in the same opening week');
    }
    await questions[0].click();
   }
   await page.locator('#f-range').waitFor({state:'visible'});
   assert.equal(await page.locator('#f-reset').isDisabled(),true);
   const initial = await page.locator('#f-sum').innerText();
   assert.match(await page.locator('#grp-clear .grp-sum').textContent(), /hasn’t caught on yet/);
   assert.match(await page.locator('#grp-usage .grp-sum').textContent(), /^Very long sessions take about half of your measured usage. Two of your longest sessions carried on into a second project/);
   const centerY = async id => {
    const bounds = await page.locator(id).boundingBox();
    return bounds.y + bounds.height / 2;
   };
   const countY = await centerY('#f-sum');
   const resetY = await centerY('#f-reset');
   assert.ok(Math.abs(countY - resetY) < 6, 'Clear and the count share a row');
   const filterRows = await Promise.all(['#f-range','#f-source','#f-cat','#f-project','#f-reset'].map(centerY));
   if (width === 1440) {
    assert.ok(filterRows.every(y => Math.abs(y - resetY) < 6), 'Filters share a row on desktop');
   } else {
    assert.ok(filterRows.every((y, index) => index === 0 || y > filterRows[index - 1] + 6), 'Filters stack above Clear on mobile');
   }
   await page.locator('#f-range').focus(); await page.keyboard.press('Enter');
   await page.locator('#f-range-menu').waitFor({state:'visible'});
   assert.equal(await page.locator('#f-apply').isDisabled(),true);
   const box=await page.locator('#f-range-menu').boundingBox();assert.ok(box.x>=0&&box.x+box.width<=width);
   assert.deepEqual(await page.locator('#f-presets button').allTextContents(),['4 weeks','3 months','6 months','12 months','All history']);
   await page.locator('#f-presets button').filter({hasText:'4 weeks'}).click();
   assert.equal(await page.locator('#f-range-value').innerText(),'4 weeks');
   assert.equal(await page.locator('#f-range-menu').isVisible(),false);
   assert.notEqual(await page.locator('#f-sum').innerText(),initial);
   await page.locator('#f-source').selectOption('codex');await page.locator('#f-cat').selectOption('coding');
   await page.locator('#f-project').selectOption('project:Atlas');
   assert.doesNotMatch(await page.locator('#groups').textContent(), /hasn’t caught on yet|carried on into a second project/);
   await page.locator('#f-range').click(); await page.locator('#f-from').fill('2026-11-24'); await page.locator('#f-to').fill('2026-11-23');
   assert.equal(await page.locator('#f-apply').isDisabled(),true);assert.match(await page.locator('#f-date-error').innerText(),/on or before/);
   await page.locator('#f-to').fill('2026-11-24');assert.equal(await page.locator('#f-apply').isDisabled(),false);
   await page.keyboard.press('Escape');assert.equal(await page.locator('#f-range-value').innerText(),'4 weeks');
   assert.equal(await page.locator('#f-range').evaluate(n=>document.activeElement===n),true);
   await page.locator('#f-range').click(); await page.locator('#f-from').fill('2026-11-24'); await page.locator('#f-to').fill('2026-11-30'); assert.equal(await page.locator('#f-apply').isDisabled(),true); await page.keyboard.press('Escape');
   await page.locator('#f-range').click();assert.equal(await page.locator('#f-from').inputValue(),'');
   await page.locator('#f-from').fill('2026-11-23');await page.locator('#f-to').fill('2026-11-23');await page.locator('#f-apply').click();
   assert.match(await page.locator('#f-range-value').innerText(),/Nov 23/);
   assert.equal(await page.locator('#f-cat').inputValue(),'coding');
   assert.equal(await page.locator('#f-project').inputValue(),'project:Atlas');
   assert.equal(await page.locator('#f-source').inputValue(),'codex');
   await page.locator('#f-reset').click();assert.equal(await page.locator('#f-sum').innerText(),initial);
   assert.match(await page.locator('#grp-clear .grp-sum').textContent(), /hasn’t caught on yet/);
   assert.equal(await page.locator('#f-cat').inputValue(),'all');assert.equal(await page.locator('#f-source').inputValue(),'all');assert.equal(await page.locator('#f-project').inputValue(),'all');assert.equal(await page.locator('#f-reset').isDisabled(),true);
   await page.locator('#f-range').click();await page.locator('#f-from').fill('2026-11-24');await page.locator('#f-to').fill('2026-11-25');
   await page.locator('#f-apply').click();
   assert.equal(await page.locator('.filters').evaluate(n=>n.scrollWidth<=n.clientWidth),true,'filters fit viewport');
   await page.locator('#trends').screenshot({path:path.join(output,`${width}-${theme}-filters.png`)});
   assert.deepEqual(errors,[]);
   if(width===1440&&theme==='dark'){
    await page.locator('#f-range').click();await page.locator('#f-range-menu').screenshot({path:path.join(output,'time-menu.png')});await page.keyboard.press('Escape');
   }
   await page.close(); console.log(`PASS ${width} ${theme}: responsive filters, presets, drafts, exact dates, selection preservation, reset`);
  }
  // Known daily fixture verifies inclusion boundaries and no leakage from newer weeks.
  const cube=[{week:'2026-11-16',source:'codex',category:'research',sessions:12,prompts:12,briefable:12,briefed:8,
    days:[{date:'2026-11-16',sessions:5,prompts:5,briefable:5,briefed:3},{date:'2026-11-22',sessions:7,prompts:7,briefable:7,briefed:5}]},
    {week:'2026-11-23',source:'codex',category:'research',sessions:100,prompts:100,briefable:100,briefed:100,
    days:[{date:'2026-11-23',sessions:100,prompts:100,briefable:100,briefed:100}]}];
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('https://**/*',r=>r.abort());
  const selectRange=async(from,to)=>{await page.locator('#f-range').click();await page.locator('#f-from').fill(from);await page.locator('#f-to').fill(to);await page.locator('#f-apply').click();};
  await page.goto(fixture('daily',source.replace('const CUBE = sampleCube();','const CUBE = '+JSON.stringify(cube)+';'))+'#part-1');
  await selectRange('2026-11-22','2026-11-22');assert.equal(await page.locator('#f-sum').innerText(),'7 sessions');
  assert.match(await page.locator('#cat-table').textContent(),/7/);assert.doesNotMatch(await page.locator('#cat-table').textContent(),/100/);
  await selectRange('2026-11-17','2026-11-21');assert.equal(await page.locator('#f-sum').innerText(),'0 sessions');assert.match(await page.locator('.filter-empty').innerText(),/112 sessions in this report are outside them/);
  const clearButtons = page.getByRole('button', {name: /clear.*filters/i});
  assert.equal(await clearButtons.count(), 1);
  await clearButtons.click();
  assert.equal(await page.locator('#f-sum').innerText(), '112 sessions');
  assert.equal(await page.locator('.filter-empty').isHidden(), true);
  await page.locator('#f-range').click();await page.locator('#f-from').fill('2025-12-01');await page.locator('#f-to').fill('2025-12-01');assert.equal(await page.locator('#f-apply').isDisabled(),true);assert.match(await page.locator('#f-date-error').innerText(),/within this saved report/);await page.locator('#f-from').fill('2026-11-16');await page.locator('#f-to').fill('2026-11-16');await page.locator('#f-apply').click();assert.equal(await page.locator('#f-sum').innerText(),'5 sessions');
  await page.goto(fixture('legacy',source.replace('const CUBE = sampleCube();','const CUBE = '+JSON.stringify(cube.map(row=>Object.fromEntries(Object.entries(row).filter(([key])=>key!=='days'))))+';'))+'#part-1');
  await page.locator('#f-range').click();await page.locator('#f-from').fill('2026-11-22');await page.locator('#f-to').fill('2026-11-22');
  assert.equal(await page.locator('#f-apply').isDisabled(),true);assert.match(await page.locator('#f-date-error').innerText(),/weekly totals only/);
  await page.locator('#f-from').fill('2026-11-16');await page.locator('#f-to').fill('2026-11-22');await page.locator('#f-apply').click();assert.equal(await page.locator('#f-sum').innerText(),'12 sessions');
  console.log('PASS daily/legacy: inclusive boundaries, single-day count, empty recovery, earliest available date, dates before history rejected, weekly-only validation');
  const projectCube = [
   {...cube[0],project:'Atlas'},
   {...cube[0],project:'all',sessions:5,prompts:5,briefable:5,briefed:5,days:[{date:'2026-11-22',sessions:5,prompts:5,briefable:5,briefed:5}]},
   {...cube[0],source:'claude_code',category:'coding',project:'Atlas',sessions:8,prompts:8,briefable:8,briefed:8,days:[{date:'2026-11-22',sessions:8,prompts:8,briefable:8,briefed:8}]},
   {...cube[0],sessions:30,prompts:30,briefable:30,briefed:30,days:[{date:'2026-11-22',sessions:30,prompts:30,briefable:30,briefed:30}]}
  ];
  await page.goto(fixture('projects',source.replace('const CUBE = sampleCube();','const CUBE = '+JSON.stringify(projectCube)+';'))+'#part-1');
  assert.equal(await page.locator('#f-sum').innerText(),'55 sessions');
  assert.deepEqual(await page.locator('#f-project option').allTextContents(),['All projects','Atlas','all','Unknown']);
  await page.locator('#f-project').selectOption('project:Atlas');
  assert.equal(await page.locator('#f-sum').innerText(),'20 sessions');
  assert.equal(await page.locator('#cat-table tbody tr .num').allTextContents().then(c=>c.filter((_,i)=>i%5===0).reduce((n,c)=>n+Number(c),0)),20);
  assert.match(await page.locator('#src-bars').textContent(),/Codex/);
  assert.match(await page.locator('#src-bars').textContent(),/Claude Code/);
  await page.locator('#f-source').selectOption('codex');await page.locator('#f-cat').selectOption('research');
  await selectRange('2026-11-22','2026-11-22');
  assert.equal(await page.locator('#f-sum').innerText(),'7 sessions');
  assert.equal(await page.locator('#f-project').inputValue(),'project:Atlas');
  assert.equal(await page.locator('#cat-table tbody tr .num').first().textContent(),'7');
  await page.locator('#f-reset').click();
  await page.locator('#f-project').selectOption('project:all');assert.equal(await page.locator('#f-sum').innerText(),'5 sessions');
  await page.locator('#f-project').selectOption('project:');assert.equal(await page.locator('#f-sum').innerText(),'30 sessions');
  await page.locator('#f-source').selectOption('claude_code');
  assert.equal(await page.locator('#f-sum').innerText(),'0 sessions');
  assert.match(await page.locator('.filter-empty').innerText(),/55 sessions in this report are outside them/);
  await page.locator('#f-reset').click();
  assert.equal(await page.locator('#f-project').inputValue(), 'all');
  assert.equal(await page.locator('#f-sum').innerText(), '55 sessions');
  const manyProjects = Array.from({length:40},(_,i)=>({...cube[0],project:'A long repository name with words '+i}));
  await page.goto(fixture('many-projects',source.replace('const CUBE = sampleCube();','const CUBE = '+JSON.stringify(manyProjects)+';'))+'#part-1');
  assert.equal(await page.locator('#f-project option').count(),41);
  await page.locator('#f-project').selectOption('project:A long repository name with words 39');
  for(const width of [1440,390,320]) {
   await page.setViewportSize({width,height:1000});
   assert.equal(await page.locator('.filters').evaluate(n=>n.scrollWidth<=n.clientWidth),true,'long project fits '+width);
   await page.locator('.filters').screenshot({path:path.join(output,`long-project-${width}.png`)});
  }
  await page.setViewportSize({width:1440,height:1000});
  console.log('PASS projects: legacy history, project/app/work/date intersections, tables, reset, empty recovery, reserved names, 40 long names');

  const earlier = [
   {week:'2026-10-05',source:'codex',category:'coding',sessions:4,briefable:4,briefed:2},
   {week:'2026-11-09',source:'codex',category:'coding',sessions:5,briefable:5,briefed:2},
   {week:'2026-11-16',source:'codex',category:'coding',sessions:2,briefable:2,briefed:1},
   {week:'2026-11-23',source:'codex',category:'coding',sessions:3,briefable:3,briefed:3},
  ];
  // a few weeks of one app, with a quiet stretch in the middle: the chart keeps its latest value and compares nothing
  await page.goto(fixture('insufficient-comparison', source.replace('const CUBE = sampleCube();', 'const CUBE = '+JSON.stringify(earlier)+';').replace(/const MILESTONES = [^\n]+;/, 'const MILESTONES = [];')
    .replace(/const SINCE = [^\n]+;/, 'const SINCE = {"status": "few_before"};'))+'#part-1');
  await page.locator('#f-source').selectOption('codex');
  const chart = page.locator('[data-id="briefed"]');
  // the script's overview is one sentence: at most three charts, each as a phrase, and no list of chart names
  const overview = await page.locator('.grp-sum:visible').innerText();
  assert.match(overview, /^Over the last [^:]+, you briefed 57% of your new work/);
  assert.doesNotMatch(overview, /briefed starts|:/);
  assert.ok(overview.split(/, | and /).length <= 4, overview);
  // every chart a group can name in that sentence has a phrase; the handoff group writes its own line
  const phrases = source.slice(source.indexOf('const SAYS = {'), source.indexOf('const SAY_MOST'));
  for (const [, id] of source.matchAll(/\{id: "(\w+)", el: "g-(?!delegate)/g)) assert.match(phrases, new RegExp(`\\n    ${id}: v => \``), `no overview phrase for ${id}`);
  assert.equal(await page.locator('.grp-since:visible, .overall-label:visible').count(), 0);
  assert.equal(await chart.locator('text.pt.now').textContent(), '60%');
  assert.equal(await chart.locator('text.pt').count(), 1);
  assert.equal(await chart.locator('rect.comparison-gap').count(), 0);
  await page.locator('#part-1').screenshot({path:path.join(output,'insufficient-comparison.png')});
  await page.setViewportSize({width:320,height:1000});
  assert.equal(await chart.evaluate(node => node.scrollWidth <= node.clientWidth), true);
  await page.setViewportSize({width:1440,height:1000});

  const readingIssues = JSON.parse(source.match(/const SCOPE = (\{[\s\S]*?\});/)[1]);
  Object.assign(readingIssues.sources.find(s => s.id === 'claude_code'), {read_issue:'partial'});
  Object.assign(readingIssues.sources.find(s => s.id === 'cursor'), {read_issue:'unreadable'});
  Object.assign(readingIssues.sources.find(s => s.id === 'chatgpt'), {read_issue:'invalid_export'});
  await page.goto(fixture('reading-issues', source.replace(/const SCOPE = \{[\s\S]*?\};/, 'const SCOPE = '+JSON.stringify(readingIssues)+';'))+'#scope-details');
  assert.match(await page.locator('#scope-read-issues').innerText(), /couldn’t fully read 3 sources/);
  const claudeRow = page.locator('.tl-row').filter({has:page.getByText('Claude Code',{exact:true})});
  assert.ok(await claudeRow.locator('.seg-data').count() > 0);
  assert.match(await claudeRow.locator('.tl-status > span').innerText(), /Partly read/);
  await page.locator('summary[aria-label="How to fix for Grok Build"]').press('Enter');
  assert.equal(await page.getByText('check my Grok Build access',{exact:true}).isVisible(),true);
  const chatgptRow = page.locator('.tl-row').filter({has:page.getByText('ChatGPT',{exact:true})});
  assert.match(await chatgptRow.locator('.tl-status > span').innerText(), /Export not recognized/);
  await chatgptRow.getByText('Replace export',{exact:true}).click();
  assert.equal(await chatgptRow.getByRole('button',{name:'Copy'}).isVisible(),true);
  await page.locator('#scope-details').screenshot({path:path.join(output,'reading-issues.png')});

  // Codex compressed its older logs and nothing on the computer opens them: the row says so, with the collector's count
  const compressed = (rows, name) => {
    const scope = JSON.parse(source.match(/const SCOPE = (\{[\s\S]*?\});/)[1]);
    for (const [id, change] of Object.entries(rows)) Object.assign(scope.sources.find(s => s.id === id), change);
    return fixture(name, source.replace(/const SCOPE = \{[\s\S]*?\};/, 'const SCOPE = '+JSON.stringify(scope)+';'))+'#scope-details';
  };
  const codexRow = page.locator('#tl-sources .tl-row').filter({has:page.getByText('Codex',{exact:true})});
  await page.goto(compressed({codex:{read_issue:'partial', compressed_unread:138}}, 'compressed-partial'));
  assert.equal(await page.locator('#scope-read-issues').innerText(), 'Second Look couldn’t fully read 1 source. This report includes the sessions it could read. 138 compressed Codex session logs were left out.');
  assert.match(await codexRow.locator('.tl-status > span').innerText(), /Partly read/);
  await page.locator('summary[aria-label="How to fix for Codex"]').press('Enter');
  assert.equal((await codexRow.locator('details p').innerText()).replace(/\s+/g, ' '), 'Codex compressed 138 older session logs, and this computer has nothing to open them. Install zstd, then run another review to include them.');
  await page.locator('#scope-details').screenshot({path:path.join(output,'compressed-partial.png')});
  await page.goto(compressed({codex:{read_issue:'unreadable', compressed_unread:1380}}, 'compressed-alone'));
  assert.match(await codexRow.locator('.tl-status > span').innerText(), /Compressed, not read/);
  assert.equal(await page.locator('#scope-read-issues').innerText(), 'Second Look couldn’t fully read 1 source. This report includes the sessions it could read. 1,380 compressed Codex session logs were left out.');
  await page.locator('summary[aria-label="How to fix for Codex"]').press('Enter');
  assert.match(await codexRow.locator('details p').innerText(), /compressed 1,380 older session logs,/);
  // the same row also had a log it couldn't open: the count isn't the whole gap, and the access advice stays
  await page.goto(compressed({codex:{read_issue:'unreadable', compressed_unread:138, other_read_issue:true}}, 'compressed-and-blocked'));
  assert.match(await codexRow.locator('.tl-status > span').innerText(), /Couldn’t open history/);
  assert.equal(await page.locator('#scope-read-issues').innerText(), 'Second Look couldn’t fully read 1 source. This report includes the sessions it could read. 138 compressed Codex session logs were left out. The number of other missing sessions is unknown.');
  await page.locator('summary[aria-label="How to fix for Codex"]').press('Enter');
  assert.deepEqual((await codexRow.locator('details p').allInnerTexts()).map(t => t.replace(/\s+/g, ' ')), ['Codex compressed 138 older session logs, and this computer has nothing to open them. Install zstd, then run another review to include them.', 'Ask your assistant to check access to your Codex logs, then run another review once it can read them.']);
  await page.goto(compressed({codex:{read_issue:'unreadable', compressed_unread:1}, cursor:{read_issue:'unreadable'}}, 'compressed-unreadable'));
  assert.match(await codexRow.locator('.tl-status > span').innerText(), /Compressed, not read/);
  assert.equal(await page.locator('#scope-read-issues').innerText(), 'Second Look couldn’t fully read 2 sources. This report includes the sessions it could read. 1 compressed Codex session log was left out. The number of other missing sessions is unknown.');
  await page.locator('summary[aria-label="How to fix for Codex"]').press('Enter');
  assert.equal((await codexRow.locator('details p').innerText()).replace(/\s+/g, ' '), 'Codex compressed 1 older session log, and this computer has nothing to open it. Install zstd, then run another review to include it.');
  assert.match(await page.locator('#tl-sources .tl-row').filter({has:page.getByText('Grok Build',{exact:true})}).locator('.tl-status > span').innerText(), /Couldn’t open history/);

  await page.goto(main+'#part-3');
  assert.equal(await page.locator('#part-3 .skill-inventory').count(), 0, 'Skills page has no list of every skill');
  assert.equal(await page.locator('#part-3 > details').count(), 0, 'Skills page has no collapsed skill lists');
  await page.setViewportSize({width:1440,height:1000});

  await page.goto(fixture('empty-skills',source.replace('data-skills-state="available"','data-skills-state="none"').replace(/<p class="part-meta">Second Look couldn’t open[\s\S]*?<\/p>/, '<p class="part-meta">Example data · Saved skill folders checked and readable; no skill files found.</p>'))+'#part-3');
  assert.equal(await page.locator('.skills-empty').isVisible(),true);assert.equal(await page.locator('#fix-first').isVisible(),false);
  assert.deepEqual(await page.locator('.skill-resources a').allTextContents(),['skills.shCommunity directory · Browse skills and installation instructions↗','Anthropic skillsAnthropic · Browse skills for Claude and learn how to install them↗','Skill authoring best practicesClaude Docs · Naming, descriptions, structure and testing↗']);
  assert.equal(await page.locator('.skill-resources .dest').nth(1).evaluate(n=>getComputedStyle(n).borderTopWidth),'1px');
  assert.equal(await page.locator('.skill-resources .dest').nth(1).evaluate(n=>getComputedStyle(n).borderBottomWidth),'0px');
  await page.locator('#part-3').screenshot({path:path.join(output,'empty-skills.png')});
  for (const width of [390,320]) {
   await page.setViewportSize({width,height:1000});
   await page.locator('#part-3').screenshot({path:path.join(output,`empty-skills-${width}.png`)});
   assert.equal(await page.locator('.skills-empty').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
  }
  await page.setViewportSize({width:1440,height:1000});
  const twoCards=source.replace(/  <article id="p-trust"[\s\S]*?(?=  <article id="p-brief")/,'').replace(/  <article id="p-retro"[\s\S]*?(?=  <section class="explore briefs-more")/,'').replace('briefs-more" aria-labelledby="briefs-more-h" hidden>','briefs-more" aria-labelledby="briefs-more-h">');
  assert.equal(await page.locator('.briefs-more').isVisible(),false);
  await page.goto(fixture('two-recommendations',twoCards)+'#part-2');
  assert.equal(await page.locator('#part-2 > .icard').count(),2);
  assert.equal(await page.locator('.briefs-more').isVisible(),true);
  assert.equal(await page.locator('.briefs-more h3').innerText(),'More to act on in this report');
  assert.equal(await page.locator('.briefs-more a.dest').count(),3);
  assert.equal(await page.locator('.briefs-more').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
  await page.locator('#part-2').screenshot({path:path.join(output,'two-recommendations.png')});
  await page.locator('.briefs-more a.dest').first().click();
  assert.equal(await page.locator('#part-3').isVisible(),true);
  await page.goto(fixture('no-findings',source.replace('data-findings-state="available"','data-findings-state="none"'))+'#part-2');
  assert.equal(await page.locator('.briefs-empty').isVisible(),true);
  assert.equal(await page.locator('.briefs-empty p').first().innerText(),'No recommendation this time.');
  assert.equal(await page.locator('#part-2 h2').innerText(),'Recommendations based on your AI sessions');
  await page.locator('#part-2').screenshot({path:path.join(output,'no-findings.png')});
  await page.goto(fixture('sparse-findings',source.replace('data-findings-state="available"','data-findings-state="sparse"'))+'#part-2');
  assert.equal(await page.locator('.briefs-sparse').isVisible(),true);assert.equal(await page.locator('.briefs-empty').isVisible(),false);
  assert.equal(await page.locator('#part-2 .icard').first().isVisible(),false);assert.equal(await page.locator('#part-2 .headline').isVisible(),false);
  assert.deepEqual(await page.locator('#part-2 .as-local .as-name').allTextContents(),['Codex','Claude Code','Grok Build','Antigravity']);
  assert.deepEqual(await page.locator('#part-2 .as-chat .as-name').allTextContents(),['claude.ai','Gemini','ChatGPT']);
  assert.equal(await page.locator('#part-2 .as-local .as-keep .fix-approve').innerText(),'Keep a year of logs');
  assert.equal(await page.locator('#part-2 .as-local .as-row').filter({hasText:'Antigravity'}).locator('.def').innerText(),'Not found on this computer');
  assert.equal(await page.locator('#part-2 .as-chat .as-row').first().locator('.as-t').last().innerText(),'Settings → Privacy → Export data');
  assert.equal(await page.locator('#part-2 .add-sessions button.copy').isVisible(),true);
  assert.equal(await page.locator('.briefs-sparse .btn-accent').innerText(),'View sample report');
  assert.equal(await page.locator('.briefs-sparse .btn-accent').getAttribute('href'),'https://txz8096.github.io/second-look/sample-report.html');
  assert.equal(await page.locator('.briefs-sparse .btn-accent').evaluate(n=>getComputedStyle(n).color),'rgb(10, 10, 10)');
  await page.evaluate(()=>document.documentElement.dataset.mode='light');
  assert.deepEqual(await page.locator('.briefs-sparse .btn-accent').evaluate(n=>{const c=getComputedStyle(n);return [c.color,c.backgroundColor,c.borderTopColor];}),['rgb(10, 10, 10)','rgb(242, 167, 184)','rgb(176, 42, 85)']);
  await page.locator('.briefs-sparse .sample-callout').screenshot({path:path.join(output,'sample-callout-light.png')});
  await page.evaluate(()=>delete document.documentElement.dataset.mode);
  assert.equal(await page.locator('#part-2 .as-local .as-row').nth(1).evaluate(n=>getComputedStyle(n).borderTopWidth),'1px');
  await page.locator('#part-2').screenshot({path:path.join(output,'sparse-findings.png')});
  for (const width of [390,320]) {
   await page.setViewportSize({width,height:1000});
   assert.equal(await page.locator('#part-2 .add-sessions').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   await page.locator('#part-2').screenshot({path:path.join(output,`sparse-findings-${width}.png`)});
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.locator('.briefs-sparse > a[href="#scope-details"]').click();
  assert.equal(await page.locator('#scope-details').isVisible(),true);assert.equal(await page.locator('#coverage-return').isVisible(),true);
  await page.goto(fixture('sparse-overview',source.replace('data-history="full"','data-history="sparse"'))+'#overview');
  assert.equal(await page.locator('.overview-sparse').isVisible(),true);
  for (const hidden of ['.work-mix','#last-cycle','.explore']) assert.equal(await page.locator(`#overview ${hidden}`).isVisible(),false);
  assert.deepEqual(await page.locator('#overview .as-local .as-name').allTextContents(),['Codex','Claude Code','Grok Build','Antigravity']);
  assert.deepEqual(await page.locator('#overview .as-chat .as-name').allTextContents(),['claude.ai','Gemini','ChatGPT']);
  assert.equal(await page.locator('#overview .as-keep .fix-approve').innerText(),'Keep a year of logs');
  assert.equal(await page.locator('#overview .sample-callout .btn-accent').isVisible(),true);
  assert.deepEqual(await page.locator('.add-sessions h3').allTextContents(),['Add more AI sessions from different sources','Add more AI sessions from different sources','Add your full history']);
  await page.locator('#overview').screenshot({path:path.join(output,'sparse-overview.png')});
  for (const width of [390,320]) {
   await page.setViewportSize({width,height:1000});
   assert.equal(await page.locator('.overview-sparse').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   await page.locator('#overview').screenshot({path:path.join(output,`sparse-overview-${width}.png`)});
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.goto(main);assert.equal(await page.locator('.overview-sparse').isVisible(),false);assert.equal(await page.locator('#work-mix .work-mix-week').count(),13);
  assert.deepEqual(await page.locator('#overview .explore .dest:not(.dest-sampled) .dest-t').allTextContents(),['Recommendations','Skills','Habits & usage']);
  assert.equal(await page.locator('#side a[data-page="part-2"]').innerText(),'Recommendations');
  await page.locator('.explore a[href="#part-2"]').click();
  assert.equal(new URL(page.url()).hash,'#part-2');
  assert.equal(await page.getByRole('heading',{name:'Recommendations based on your AI sessions',exact:true}).isVisible(),true);
  assert.deepEqual(errors,[]);await page.close();
  console.log('PASS conditional skill discovery, no findings, Overview summary/chart/destinations. Evidence: '+output);
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
