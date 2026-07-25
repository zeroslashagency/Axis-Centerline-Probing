/**
 * Drives the inline script of web/calibrate.html against the live API
 * using a minimal DOM stub. Verifies the real data flow: configure sweep ->
 * record all 12 historical trials -> analyze -> lock optimal G -> configure
 * refinement -> record iterations.
 *
 * Requires the API server up on port 5001:
 *   python3 -m src.api.server &
 *   node tests/test_calibrate_ui.js
 */

const fs = require('fs');
const path = require('path');

const ROOT = path.dirname(path.dirname(__dirname));
const HTML = fs.readFileSync(path.join(ROOT, 'web', 'calibrate.html'), 'utf8');
const TRIALS = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'data', 'samples', 'hurco_trials.json'), 'utf8')
);

const failures = [];
function check(label, cond, detail = '') {
  if (cond) console.log(`  PASS  ${label}`);
  else { console.log(`  FAIL  ${label} ${detail}`); failures.push(label); }
}

// ---------- minimal DOM stub ----------
function makeEl(id = '') {
  const el = {
    id,
    value: '',
    textContent: '',
    innerHTML: '',
    className: '',
    style: {},
    children: [],
    classList: {
      _s: new Set(),
      add(...c) { c.forEach(x => this._s.add(x)); },
      remove(...c) { c.forEach(x => this._s.delete(x)); },
      contains(c) { return this._s.has(c); },
    },
    _attrs: {},
    setAttribute(k, v) { this._attrs[k] = v; },
    getAttribute(k) { return this._attrs[k]; },
    appendChild(c) { this.children.push(c); registry.set(c.id, c); },
    insertAdjacentHTML(_pos, html) { this.innerHTML = html + this.innerHTML; },
    scrollIntoView() {},
    remove() {},
    // querySelector supports the [data-f="X"] / [data-c="X"] lookups the page uses
    querySelector(sel) {
      const m = sel.match(/\[data-(\w)="(\w+)"\]/);
      if (m) {
        const key = `${m[1]}:${m[2]}`;
        this._cells = this._cells || {};
        this._cells[key] = this._cells[key] || makeEl();
        return this._cells[key];
      }
      if (sel === 'button') {
        this._btn = this._btn || makeEl();
        return this._btn;
      }
      return makeEl();
    },
    querySelectorAll() { return []; },
  };
  return el;
}

const registry = new Map();
function getEl(id) {
  if (!registry.has(id)) registry.set(id, makeEl(id));
  return registry.get(id);
}

global.document = {
  getElementById: getEl,
  createElement: () => makeEl(),
  body: makeEl('body'),
  querySelector: () => makeEl(),
  querySelectorAll: () => [],
};
global.window = global;
global.alert = msg => { throw new Error('unexpected alert: ' + msg); };
// Note: do NOT stub setTimeout — Node's built-in fetch relies on the real
// timer implementation (it calls .unref() on the returned handle).

// Seed the ids the markup declares with their default values so the script
// reads the same numbers a freshly loaded page would.
for (const m of HTML.matchAll(/id="([^"]+)"[^>]*?value="([^"]*)"/g)) {
  getEl(m[1]).value = m[2];
}

// ---------- load the page's inline script ----------
const open = HTML.lastIndexOf('<script>');
const src = HTML.slice(open + '<script>'.length, HTML.indexOf('</script>', open));
// Execute in global scope so its function declarations become reachable.
new Function(src + '\nglobal.__api=api; global.__configureSweep=configureSweep;'
  + 'global.__recordTrial=recordTrial; global.__analyzeSweep=analyzeSweep;'
  + 'global.__sendToPhase2=sendToPhase2; global.__configureRefinement=configureRefinement;'
  + 'global.__recordIteration=recordIteration; global.__buildTable=buildTable;')();

(async () => {
  console.log('Driving calibrate.html logic against the live API\n');

  // ---------- health ----------
  console.log('API reachability');
  try {
    const h = await global.__api('GET', '/api/health');
    check('api() helper reaches the server', h.status === 'healthy', JSON.stringify(h));
  } catch (e) {
    console.log('  FAIL  API unreachable:', e && (e.message || e));
    if (e && e.cause) console.log('        cause:', e.cause.message || e.cause);
    console.log('        (start it with: python3 -m src.api.server)');
    process.exit(1);
  }

  // ---------- Phase 1 configure ----------
  console.log('\nPhase 1 - configureSweep() with page defaults');
  await global.__configureSweep();
  const info = getEl('p1-info').textContent;
  check('sweep info populated', /trials queued/.test(info), info);
  check('table card revealed',
    !getEl('p1-table-card').classList.contains('hidden'));
  console.log(`  info: ${info}`);

  // ---------- Phase 1 record the 12 real trials ----------
  console.log('\nPhase 1 - record all 12 historical trials through the page');
  const trials = TRIALS.trials;
  global.__buildTable(trials.map(t => t.input.calibration_offset_G));

  for (let i = 0; i < trials.length; i++) {
    const t = trials[i];
    const g = t.input.calibration_offset_G;
    const row = getEl('row-' + i);
    const m = t.measurements;
    row.querySelector('[data-f="A1"]').value = String(m.A1);
    row.querySelector('[data-f="A2"]').value = String(m.A2);
    row.querySelector('[data-f="B1"]').value = String(m.B1);
    row.querySelector('[data-f="B2"]').value = String(m.B2);

    await global.__recordTrial(i, g);

    const shown = row.querySelector('[data-c="centerline"]').textContent;
    const expected = (m.B1 - m.A2) / 2;
    const parsed = parseFloat(shown);
    const ok = Math.abs(parsed - expected) < 5e-5; // display rounds to 4dp
    if (!ok) failures.push(`row ${i + 1} centerline display (${shown} vs ${expected})`);
    const q = row.querySelector('[data-c="quality"]').innerHTML;
    console.log(`  row ${String(i + 1).padStart(2)}  G=${String(g).padEnd(4)} `
      + `centerline=${shown.padStart(8)}  ${ok ? 'ok' : 'MISMATCH'}`
      + `  ${/excellent|good|fair|poor/.exec(q) ? /excellent|good|fair|poor/.exec(q)[0] : '?'}`);
  }
  check('all 12 centerlines rendered correctly',
    !failures.some(f => f.includes('centerline display')));

  // ---------- Phase 1 analyze ----------
  console.log('\nPhase 1 - analyzeSweep()');
  await global.__analyzeSweep();
  const res = getEl('p1-results').innerHTML;
  check('results card rendered', res.length > 0);
  check('optimal G shown as 1.000', res.includes('1.000'),
    'optimal G block missing 1.000');
  check('bar chart rows rendered', (res.match(/style="width:/g) || []).length === 12,
    `got ${(res.match(/style="width:/g) || []).length} bars`);
  const reason = /Optimal G[\s\S]*?mean deviation from G = ([\d.]+)/.exec(res);
  console.log(`  mean deviation from G in reasoning: ${reason ? reason[1] : 'not found'}`);
  check('reasoning cites the tie-break metric', !!reason);

  // ---------- lock in G ----------
  console.log('\nPhase 1 -> Phase 2 handoff');
  await global.__sendToPhase2(1.0);
  check('optimal G copied into Phase 2 field',
    getEl('p2-g').value === '1.000', getEl('p2-g').value);

  // ---------- Phase 2 configure ----------
  console.log('\nPhase 2 - configureRefinement()');
  await global.__configureRefinement();
  check('refinement session opened',
    /max \d+ iterations/.test(getEl('p2-info').textContent),
    getEl('p2-info').textContent);
  check('measurement round revealed',
    !getEl('p2-round').classList.contains('hidden'));
  check('current TZ seeded from start value', getEl('p2-tz').value === '607.610',
    getEl('p2-tz').value);
  console.log(`  info: ${getEl('p2-info').textContent}`);

  // ---------- Phase 2: converged case (trial 12) ----------
  console.log('\nPhase 2 - record the calibrated trial 12 reading');
  const t12 = trials[trials.length - 1].measurements;
  getEl('p2-A1').value = String(t12.A1);
  getEl('p2-A2').value = String(t12.A2);
  getEl('p2-B1').value = String(t12.B1);
  getEl('p2-B2').value = String(t12.B2);
  await global.__recordIteration();
  let card = getEl('p2-results').innerHTML;
  check('converged card rendered', card.includes('Axis centred'),
    'expected the converged verdict block');
  check('shows centerline +0.000000', card.includes('0.000000'));
  check('quality gates all pass',
    (card.match(/>pass</g) || []).length === 3,
    `${(card.match(/>pass</g) || []).length} of 3 gates passed`);

  // ---------- Phase 2: off-centre case ----------
  console.log('\nPhase 2 - record an off-centre reading');
  getEl('p2-A1').value = '0.90';
  getEl('p2-A2').value = '0.80';
  getEl('p2-B1').value = '1.10';
  getEl('p2-B2').value = '0.95';
  await global.__recordIteration();
  card = getEl('p2-results').innerHTML;
  check('not-centred card rendered', card.includes('Not centred yet'));
  check('suggested master data shown', card.includes('Suggested master data'));
  const advanced = getEl('p2-tz').value !== '607.610';
  check('master data auto-advanced for next round', advanced,
    `TZ still ${getEl('p2-tz').value}`);
  check('reading fields cleared for re-probe', getEl('p2-A1').value === '');
  console.log(`  advanced to TZ=${getEl('p2-tz').value} AY=${getEl('p2-ay').value} AZ=${getEl('p2-az').value}`);

  // ---------- summary ----------
  console.log('\n' + '='.repeat(60));
  if (failures.length) {
    console.log(`FAILED - ${failures.length} problem(s):`);
    [...new Set(failures)].forEach(f => console.log('  - ' + f));
    process.exit(1);
  }
  console.log('ALL CHECKS PASSED');
})();
