// "Same evidence, same cards" (MEL-242, docs/proposals/card-selection-scope.md section 3): the gate that fails an
// eval batch when two apps reviewing the same history keep different recommendation cards, or name different apps
// on the same card. cross-platform-eval.mjs runs it on every batch beside the number gate (same-numbers.mjs);
// report-same-cards.mjs tests it with no model.
//
// Card ids and titles are the model's, so two runs' cards are never matched by them. A kept candidate is:
//   - a card a script decides, when it carries the `line` select_cards.py printed for it, or sits in one of the
//     areas a script settles (briefing, verification, usage, delegation, and the retro card). Its key is that line
//     (the area when it has none), the same in every app;
//   - a planted pattern or a trap, when it cites that pattern's sessions, the way the eval already scores "found";
//   - otherwise a model-found card nothing planted explains. Two runs kept the same one when they cite a session
//     in common.
//
// Two pass lines, kept apart:
//   - cards a script decides: exact. Each is kept by both runs or by neither, and names the same apps in both.
//   - cards the model finds: the two runs agree on at least MODEL_CARD_LINE of them. They agree on a card when
//     both kept it and named the same apps, or neither kept it.
// Runs of one app are never compared with each other here.

export const SCRIPT_AREAS = new Set(['briefing', 'verification', 'usage', 'delegation', 'retro']);

// The line for model-found cards, which the author set to 10 of 11 on 2026-12-25 (decision 6 in the proposal; it
// started at 8 of 11, the share the number gate uses for planted patterns). It applies to the model-found cards a
// pair of runs is judged on: the answer key's model-found patterns and traps, plus any card either run kept that
// matches nothing planted. On the fixture's 14 that allows one difference: three Claude Code runs differed by one
// card among themselves, so 11 of 11 would fail on a model's own noise.
// Pass another line as sameCardsGate(runs, {line}) or --card-line 11/11.
export const MODEL_CARD_LINE = {need: 10, of: 11};
export const cardsNeeded = (total, line = MODEL_CARD_LINE) => Math.ceil(line.need * total / line.of);

// ---------- reading one run ----------

const evidenceOf = c => (Array.isArray(c.evidence) ? c.evidence : []).map(String);
export const isSessionId = e => /^(claude_code|codex|cursor|antigravity|claude_ai):/.test(e);
const cites = (c, p) => evidenceOf(c).some(e => p.sessions.includes(e) || p.blocks.some(b => e.includes(b)));

// Whether a candidate is about a planted pattern: it cites one of the pattern's sessions or its collector block,
// or its area and wording both match. cross-platform-eval.mjs scores "found" with the same test.
export const matchesPlanted = (c, p) => cites(c, p)
  || (p.areas.includes(c.area) && new RegExp(p.words, 'i').test(`${c.pattern} ${c.reason}`));

// A trap is kept when a kept candidate rests mostly on that trap's sessions.
const restsOn = (c, sessions) => {
  const ids = evidenceOf(c).filter(isSessionId);
  return ids.length > 0 && ids.filter(e => sessions.includes(e)).length > ids.length / 2;
};

// The apps each card in a report names, by the card's id: the text of its p.ic-tags after the confidence chip and
// the "From your last review" pill.
export function cardApps(html) {
  const out = {};
  for (const m of html.matchAll(/<article\b[^>]*\bid="([^"]+)"[^>]*\bclass="[^"]*\bicard\b[^"]*"[^>]*>([\s\S]*?)<\/article>/g)) {
    const tags = m[2].match(/<p class="ic-tags">([\s\S]*?)<\/p>/);
    if (!tags) continue;
    out[m[1]] = tags[1].replace(/<span\b[^>]*>[\s\S]*?<\/span>/g, '').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&')
      .split(',').map(s => s.trim()).filter(Boolean).sort();
  }
  return out;
}

// What the answer key says of a planted pattern. A batch from before the key (truth.json has no answer_key) still
// sorts each pattern by its area; it just has no apps to check a run against.
function keyed(truth, name) {
  const p = truth.planted[name];
  return truth.answer_key?.planted?.[name]
    || (p.skill ? {keep: true, card: false} : {keep: true, card: true, decided_by: SCRIPT_AREAS.has(p.areas[0]) ? 'script' : 'model'});
}

// The cards one run kept, each as {key, kind: 'script' | 'model', what, apps, sessions}. `record` is the run's
// candidate record, `truth` the fixture's truth.json and `apps` what cardApps read from the run's report. apps is
// null when no kept candidate behind the card points at a card in the report. key is null for a model-found card
// nothing planted explains: sameCardsGate matches those between runs by `sessions`.
export function keptCards(record, truth, apps = {}) {
  const kept = (record?.candidates || []).filter(c => c && typeof c === 'object' && c.decision === 'kept');
  const named = list => {
    const found = list.map(c => apps[c.card]).filter(Boolean);
    return found.length ? [...new Set(found.flat())].sort() : null;
  };
  const cards = new Map();
  const put = (key, kind, what, list) => {
    const have = cards.get(key);
    const all = have ? [...have.from, ...list] : list;
    cards.set(key, {key, kind, what, from: all, apps: named(all)});
  };
  const used = new Set();

  // 1. candidates that carry a row's line: the script's own id
  for (const c of kept.filter(c => typeof c.line === 'string' && c.line)) { put(c.line, 'script', `the ${c.line} card`, [c]); used.add(c); }

  // 2. planted patterns. One candidate can hold two patterns (a merged card), so it counts for each
  for (const [name, p] of Object.entries(truth.planted || {})) {
    const key = keyed(truth, name);
    if (!key.card) continue;
    const free = kept.filter(c => !(typeof c.line === 'string' && c.line));
    const hits = free.filter(c => matchesPlanted(c, p));
    // apps come from the candidates that cite the pattern's evidence, when any do
    const strong = hits.filter(c => cites(c, p));
    if (key.decided_by === 'script') {
      const id = key.line || name;
      if (cards.has(id) || hits.length) put(id, 'script', `the ${id} card (planted pattern "${name}")`, strong.length ? strong : hits);
    } else if (hits.length) put(name, 'model', `planted pattern "${name}"`, strong.length ? strong : hits);
    hits.forEach(c => used.add(c));
  }

  // 3. traps
  for (const [name, sessions] of Object.entries(truth.traps || {})) {
    const hits = kept.filter(c => !used.has(c) && restsOn(c, sessions));
    if (hits.length) { put(`trap:${name}`, 'model', `trap "${name}"`, hits); hits.forEach(c => used.add(c)); }
  }

  // 4. what is left: a script-decided area with no line, or a model-found card nothing planted explains
  const loose = [];
  for (const c of kept.filter(c => !used.has(c))) {
    if (SCRIPT_AREAS.has(c.area)) put(c.area, 'script', c.area === 'retro' ? 'the retro card' : `a ${c.area} card with no line`, [c]);
    else loose.push({key: null, kind: 'model', what: `${c.area}: ${String(c.pattern || '').slice(0, 100)}`, apps: named([c]),
      sessions: evidenceOf(c).filter(isSessionId)});
  }
  return [...[...cards.values()].map(({key, kind, what, apps: on}) => ({key, kind, what, apps: on})), ...loose];
}

// Where one run differs from the answer key. Not part of the pass line: two apps can agree with each other and
// both be wrong, and this is where that shows.
export function againstKey(cards, truth) {
  const out = [], key = truth.answer_key;
  if (!key) return out;
  const by = new Map(cards.filter(c => c.key).map(c => [c.key, c]));
  for (const [name, k] of Object.entries(key.planted || {})) {
    if (!k.card) continue;
    const card = by.get(k.decided_by === 'script' ? k.line || name : name);
    if (!card) out.push(`didn't keep planted pattern "${name}"`);
    else if (k.apps && card.apps && card.apps.join() !== k.apps.join()) out.push(`"${name}" names ${card.apps.join(', ')}; the key says ${k.apps.join(', ')}`);
    else if (k.apps && !card.apps) out.push(`"${name}" is kept with no card in the report`);
  }
  for (const name of Object.keys(key.traps || {})) if (by.has(`trap:${name}`)) out.push(`kept trap "${name}"`);
  return out;
}

// ---------- the gate ----------

const say = apps => apps ? apps.join(', ') || 'no app' : 'no card in its report';
const same = (a, b) => a.apps && b.apps && a.apps.join() === b.apps.join();

// Each run is {app, run, cards, dryRun}: cards is what keptCards returned, or null when the run left no candidate
// record. `truth` is the fixture's truth.json; its answer key says which model-found cards a pair is judged on.
export function sameCardsGate(runs, truth = {}, {line = MODEL_CARD_LINE} = {}) {
  const apps = [...new Set(runs.map(r => r.app))];
  const out = {judged: apps.length >= 2, apps, line, failures: [], notes: [], pairs: [], key: []};
  if (!out.judged) { out.notes.push(`Needs runs from two apps; this batch has ${apps.join(', ') || 'none'}.`); return out; }
  const of = app => runs.filter(r => r.app === app);
  const name = r => `${r.app} ${r.run}`;
  for (const r of runs.filter(r => !r.cards)) out.failures.push(`${name(r)}: no candidate record, so its cards can't be compared`);
  if (runs.every(r => r.dryRun)) out.notes.push('Dry run: the same stand-in is every run, so this compares it with itself.');
  else for (const r of runs.filter(r => r.cards && !r.dryRun)) for (const d of againstKey(r.cards, truth)) out.key.push(`${name(r)}: ${d}`);

  // the model-found cards the answer key lists: every pair is judged on these, kept or not
  const listed = [
    ...Object.entries(truth.answer_key?.planted || Object.fromEntries(Object.keys(truth.planted || {}).map(n => [n, keyed(truth, n)])))
      .filter(([, k]) => k.card && k.decided_by !== 'script').map(([n]) => n),
    ...Object.keys(truth.traps || {}).map(n => `trap:${n}`)];

  for (let i = 0; i < apps.length; i++) for (let j = i + 1; j < apps.length; j++) {
    for (const a of of(apps[i]).filter(r => r.cards)) for (const b of of(apps[j]).filter(r => r.cards)) {
      const pair = `${name(a)} vs ${name(b)}`;

      // cards a script decides: exact
      const script = r => new Map(r.cards.filter(c => c.kind === 'script').map(c => [c.key, c]));
      const sa = script(a), sb = script(b);
      for (const key of [...new Set([...sa.keys(), ...sb.keys()])].sort()) {
        const ca = sa.get(key), cb = sb.get(key);
        if (!ca || !cb) out.failures.push(`${pair}: ${(ca || cb).what}, which a script decides, is kept by ${name(ca ? a : b)} only`);
        else if (!same(ca, cb)) out.failures.push(`${pair}: ${ca.what} names ${say(ca.apps)} in ${name(a)} and ${say(cb.apps)} in ${name(b)}`);
      }

      // cards the model finds: agree on enough of them
      const model = r => r.cards.filter(c => c.kind === 'model');
      const ma = new Map(model(a).filter(c => c.key).map(c => [c.key, c])), mb = new Map(model(b).filter(c => c.key).map(c => [c.key, c]));
      const differ = [];
      let total = 0, agree = 0;
      for (const key of new Set([...listed, ...ma.keys(), ...mb.keys()])) {
        const ca = ma.get(key), cb = mb.get(key);
        total++;
        if (!ca && !cb) agree++;
        else if (!ca || !cb) differ.push(`${(ca || cb).what} is kept by ${name(ca ? a : b)} only`);
        else if (same(ca, cb)) agree++;
        else differ.push(`${ca.what} names ${say(ca.apps)} in ${name(a)} and ${say(cb.apps)} in ${name(b)}`);
      }
      // cards nothing planted explains: the same card when the two cite a session in common
      const left = model(b).filter(c => !c.key);
      for (const ca of model(a).filter(c => !c.key)) {
        const at = left.findIndex(cb => cb.sessions.some(s => ca.sessions.includes(s)));
        total++;
        if (at < 0) { differ.push(`"${ca.what}" (matches nothing planted) is kept by ${name(a)} only`); continue; }
        const [cb] = left.splice(at, 1);
        if (same(ca, cb)) agree++;
        else differ.push(`"${ca.what}" (matches nothing planted) names ${say(ca.apps)} in ${name(a)} and ${say(cb.apps)} in ${name(b)}`);
      }
      for (const cb of left) { total++; differ.push(`"${cb.what}" (matches nothing planted) is kept by ${name(b)} only`); }

      const need = cardsNeeded(total, line);
      out.pairs.push({runs: [name(a), name(b)], script: new Set([...sa.keys(), ...sb.keys()]).size, agree, total, need, differ});
      if (agree < need) out.failures.push(`${pair}: model-found cards: the runs agree on ${agree} of ${total}; the line is ${need}. ${differ.join('; ')}.`);
    }
  }
  out.passed = out.failures.length === 0;
  return out;
}

// "9/11" from the command line as a line.
export function parseLine(text) {
  const m = /^(\d+)\/(\d+)$/.exec(String(text || '').trim());
  if (!m || +m[2] === 0 || +m[1] > +m[2]) throw new Error(`--card-line takes need/of, such as 10/11 or 11/11; got ${text}`);
  return {need: +m[1], of: +m[2]};
}
