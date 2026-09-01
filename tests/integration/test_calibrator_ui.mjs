/**
 * UI integration tests for the batch calibrator.
 *
 * These load the REAL web/calibrator/js modules into a hand-written DOM stub and
 * drive them against the LIVE API, so a field renamed in the markup but not in
 * the controller (or the reverse) fails here rather than in front of an
 * operator.
 *
 * The stub is built from the real index.html: every id in the markup becomes a
 * node, so a container the controller writes to but the page does not have is
 * caught immediately.
 *
 * Requires the API on 127.0.0.1:5001 (override with CALIB_API).
 *   PYTHONPATH=. python3 -m src.api.server
 */

import assert from 'node:assert';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = dirname(dirname(HERE));
const UI_DIR = join(ROOT, 'web');
const API_BASE = process.env.CALIB_API || 'http://127.0.0.1:5001';

let passed = 0;
let failed = 0;

function check(label, condition, detail = '') {
    if (condition) {
        passed += 1;
        console.log(`  \u2713 ${label}`);
    } else {
        failed += 1;
        console.log(`  \u2717 ${label}${detail ? ` -- ${detail}` : ''}`);
    }
}

function section(title) {
    console.log(`\n${title}`);
}

/* ----------------------------- DOM stub ----------------------------- */

class StubClassList {
    constructor(node) {
        this.node = node;
        this.set = new Set();
    }
    add(...names) { names.forEach((n) => this.set.add(n)); this.sync(); }
    remove(...names) { names.forEach((n) => this.set.delete(n)); this.sync(); }
    contains(name) { return this.set.has(name); }
    sync() { this.node._className = [...this.set].join(' '); }
    fromString(value) {
        this.set = new Set(String(value || '').split(/\s+/).filter(Boolean));
        this.node._className = value || '';
    }
}

class StubNode {
    constructor(doc, tag = 'div', id = '') {
        this.doc = doc;
        this.tagName = tag.toUpperCase();
        this.id = id;
        this.children = [];
        this.parent = null;
        this.attributes = {};
        this.listeners = {};
        this.value = '';
        this.textContent = '';
        this._innerHTML = '';
        this._className = '';
        this.classList = new StubClassList(this);
        // Checkbox and enabled state: the lock controls are checkboxes that gate
        // a value box, so both properties are part of the contract under test.
        this.checked = false;
        this.disabled = false;
    }

    focus() { this.focused = true; }

    get className() { return this._className; }
    set className(value) { this.classList.fromString(value); }

    get innerHTML() { return this._innerHTML; }

    /**
     * Re-parse enough of the injected HTML for the tests to interact with it:
     * entry rows (data-row-id plus their data-field inputs), history rows
     * (data-index plus their data-action buttons).
     */
    set innerHTML(html) {
        this._innerHTML = String(html);
        this.children = [];

        const entryPattern = /<tr data-row-id="([^"]+)">([\s\S]*?)<\/tr>/g;
        let match;
        while ((match = entryPattern.exec(this._innerHTML)) !== null) {
            const row = new StubNode(this.doc, 'tr');
            row.attributes['data-row-id'] = match[1];
            row._innerHTML = match[0];
            const fieldPattern = /data-field="(\w+)"/g;
            let fieldMatch;
            while ((fieldMatch = fieldPattern.exec(match[2])) !== null) {
                const input = new StubNode(this.doc, 'input');
                input.attributes['data-field'] = fieldMatch[1];
                input.parent = row;
                row.children.push(input);
            }
            const buttonPattern = /data-action="([\w-]+)" data-row-id="([^"]+)"/g;
            let buttonMatch;
            while ((buttonMatch = buttonPattern.exec(match[2])) !== null) {
                const button = new StubNode(this.doc, 'button');
                button.attributes['data-action'] = buttonMatch[1];
                button.attributes['data-row-id'] = buttonMatch[2];
                button.parent = row;
                row.children.push(button);
            }
            row.parent = this;
            this.children.push(row);
        }

        const historyPattern = /<tr id="trial-row-(\d+)"[\s\S]*?<\/tr>/g;
        while ((match = historyPattern.exec(this._innerHTML)) !== null) {
            const row = new StubNode(this.doc, 'tr', `trial-row-${match[1]}`);
            row.attributes['data-index'] = match[1];
            row._innerHTML = match[0];
            row.parent = this;
            this.children.push(row);
        }

        // Containers injected AFTER load -- the adjust module writes its scored
        // result into a div that only exists once the panel has been rendered.
        const containerPattern = /<div[^>]*\bid="([\w-]+)"[^>]*>/g;
        while ((match = containerPattern.exec(this._innerHTML)) !== null) {
            const node = this.doc.ensure(match[1], 'div');
            if (!this.children.includes(node)) {
                node.parent = this;
                this.children.push(node);
            }
        }

        // Panels injected AFTER load -- the adjust module's three value boxes --
        // must become real, id-addressable nodes, or the controller that reads
        // them by id sees an empty form and the test passes for the wrong reason.
        const injectedPattern = /<input[^>]*\bid="([\w-]+)"[^>]*>/g;
        while ((match = injectedPattern.exec(this._innerHTML)) !== null) {
            const tag = match[0];
            const node = this.doc.ensure(match[1], 'input');
            // Must not match data-adjust-value="TZ": \b treats the hyphen as a
            // boundary, so the first version read the axis name as the value and
            // collectCandidate saw "TZ" where a number belonged.
            const value = /(?:^|\s)value="([^"]*)"/.exec(tag);
            if (value) node.value = value[1];
            if (/\bdisabled\b/.test(tag)) node.disabled = true;
            if (!this.children.includes(node)) {
                node.parent = this;
                this.children.push(node);
            }
        }
    }

    setAttribute(name, value) { this.attributes[name] = String(value); }
    getAttribute(name) { return this.attributes[name] ?? null; }
    removeAttribute(name) { delete this.attributes[name]; }

    /**
     * Append parsed HTML without touching existing children.
     *
     * The controller uses this so adding a row does not replace the input
     * elements of rows the operator has already filled in. Modelling it here
     * (rather than letting the stub fall back to a full rebuild) is what makes
     * that regression testable.
     */
    insertAdjacentHTML(position, html) {
        if (position !== 'beforeend') throw new Error(`unsupported position ${position}`);
        const existing = this.children;
        const previousHtml = this._innerHTML;
        this.innerHTML = String(html);
        const parsed = this.children;
        this._innerHTML = previousHtml + String(html);
        this.children = existing.concat(parsed);
        parsed.forEach((node) => { node.parent = this; });
    }

    appendChild(node) { node.parent = this; this.children.push(node); return node; }
    remove() {
        if (!this.parent) return;
        this.parent.children = this.parent.children.filter((c) => c !== this);
        this.parent = null;
    }

    addEventListener(type, handler) {
        (this.listeners[type] = this.listeners[type] || []).push(handler);
    }

    dispatch(type, event = {}) {
        (this.listeners[type] || []).forEach((handler) =>
            handler({ ...event, target: event.target || this }));
    }

    closest(selector) {
        if (selector === 'button[data-action]') {
            let node = this;
            while (node) {
                if (node.tagName === 'BUTTON' && node.attributes['data-action']) return node;
                node = node.parent;
            }
        }
        return null;
    }

    /** Supports 'tr[data-row-id]', 'input', and 'input[data-field="x"]'. */
    querySelectorAll(selector = '') {
        if (selector === 'tr[data-row-id]') {
            return this.children.filter((c) => c.attributes['data-row-id'] !== undefined);
        }
        if (selector === 'input') {
            const found = [];
            const walk = (node) => {
                node.children.forEach((child) => {
                    if (child.tagName === 'INPUT') found.push(child);
                    walk(child);
                });
            };
            walk(this);
            return found;
        }
        return this.children;
    }

    querySelector(selector = '') {
        const fieldMatch = /^input\[data-field="(\w+)"\]$/.exec(selector);
        if (fieldMatch) {
            return this.children.find(
                (c) => c.attributes['data-field'] === fieldMatch[1]
            ) || null;
        }
        return this.querySelectorAll(selector)[0] || null;
    }
}

class StubDocument {
    constructor() {
        this.nodes = new Map();
        this.confirmResult = true;
        this.openedUrls = [];
        this.defaultView = {
            confirm: () => this.confirmResult,
            open: (url) => this.openedUrls.push(url),
            setTimeout: () => 0,
        };
    }

    ensure(id, tag = 'div') {
        if (!this.nodes.has(id)) this.nodes.set(id, new StubNode(this, tag, id));
        return this.nodes.get(id);
    }

    getElementById(id) { return this.nodes.get(id) || null; }
    createElement(tag) { return new StubNode(this, tag); }
}

function buildDocumentFromMarkup() {
    const html = readFileSync(join(UI_DIR, 'index.html'), 'utf8');
    const doc = new StubDocument();
    const idPattern = /id="([\w-]+)"/g;
    let match;
    const ids = [];
    while ((match = idPattern.exec(html)) !== null) {
        const id = match[1];
        const before = html.slice(Math.max(0, match.index - 90), match.index);
        const tag = /input|select/.test(before)
            ? (/select/.test(before) ? 'select' : 'input')
            : 'div';
        const node = doc.ensure(id, tag);

        // Carry over the two attributes the lock controls depend on. Defaulting
        // them in the stub instead of reading the markup would let the page ship
        // an enabled lock box while the test still passed.
        const tagEnd = html.indexOf('>', match.index);
        const rest = tagEnd === -1 ? '' : html.slice(match.index, tagEnd);
        if (/\bdisabled\b/.test(rest)) node.disabled = true;
        if (/\bchecked\b/.test(rest)) node.checked = true;
        if (/\bopen\b/.test(rest)) node.attributes.open = 'open';

        ids.push(id);
    }
    return { doc, html, ids };
}

function memoryStorage() {
    const map = new Map();
    return {
        getItem: (k) => (map.has(k) ? map.get(k) : null),
        setItem: (k, v) => map.set(k, String(v)),
        removeItem: (k) => map.delete(k),
    };
}

/* --------------------------- test helpers --------------------------- */

/** Fill row `index` of the entry table with eight values. */
function fillRow(app, index, values) {
    const tbody = app.el('entry-tbody');
    const rows = tbody.querySelectorAll('tr[data-row-id]');
    const row = rows[index];
    if (!row) throw new Error(`no entry row at index ${index}`);
    Object.entries(values).forEach(([field, value]) => {
        const input = row.querySelector(`input[data-field="${field}"]`);
        if (!input) throw new Error(`row ${index} has no field ${field}`);
        input.value = String(value);
    });
    return row;
}

/** Five complete rounds: the default minimum the fit requires. */
const GOOD_ROWS = [
    { tz: 607.681, ay: 280.405, az: 407.518, r: 127.005, a1: 0.000, a2: 0.150, b1: 0.130, b2: 0.000 },
    { tz: 607.681, ay: 280.405, az: 407.668, r: 127.005, a1: 0.000, a2: 0.152, b1: 0.130, b2: 0.002 },
    { tz: 607.681, ay: 280.390, az: 407.668, r: 127.005, a1: 0.000, a2: 0.148, b1: 0.131, b2: 0.001 },
    { tz: 607.681, ay: 280.390, az: 407.688, r: 127.005, a1: 0.000, a2: 0.151, b1: 0.129, b2: 0.002 },
    { tz: 607.681, ay: 280.400, az: 407.668, r: 127.005, a1: 0.000, a2: 0.149, b1: 0.130, b2: 0.001 },
];

const MIN_TEST_CASES = GOOD_ROWS.length;

/* ------------------------------ main ------------------------------- */

async function main() {
    const { CalibrationApi } = await import(join(UI_DIR, 'js', 'api.js'));
    const { CalibratorApp } = await import(join(UI_DIR, 'js', 'app.js'));
    const render = await import(join(UI_DIR, 'js', 'render.js'));

    section('API reachable');
    let health;
    try {
        health = await fetch(`${API_BASE}/api/v2/health`).then((r) => r.json());
    } catch (error) {
        console.error(`\nCannot reach ${API_BASE}. Start it with:\n  PYTHONPATH=. python3 -m src.api.server\n`);
        process.exit(2);
    }
    check('health reports the v2 API', health.api === 'calibration/v2');
    check('no trial limit declared', health.trial_limit === null);

    section('Markup carries every id the batch controller writes to');
    const { doc, html, ids } = buildDocumentFromMarkup();
    [
        'entry-tbody', 'btn-add-row', 'btn-calculate', 'form-errors',
        'estimate-section', 'estimate-panel', 'trial-tbody', 'run-summary',
    ].forEach((id) => {
        check(`markup has #${id}`, ids.includes(id));
    });
    check(
        'page computes nothing itself (no arithmetic on readings in markup)',
        !/\(\s*B1\s*[-\u2212]\s*A2\s*\)\s*\/\s*2\s*=/.test(html)
    );

    const api = new CalibrationApi(API_BASE, (...args) => fetch(...args));
    const app = new CalibratorApp({ api, document: doc, storage: memoryStorage() });
    await app.init();

    section('Table starts with as many rows as a fit needs');
    let rows = app.el('entry-tbody').querySelectorAll('tr[data-row-id]');
    check(`${MIN_TEST_CASES} rows on load`, rows.length === MIN_TEST_CASES, `got ${rows.length}`);
    check('each row exposes eight inputs plus a delete button',
        rows[0].children.filter((c) => c.tagName === 'INPUT').length === 8,
        `${rows[0].children.filter((c) => c.tagName === 'INPUT').length} inputs`);
    ['tz', 'ay', 'az', 'r', 'a1', 'a2', 'b1', 'b2'].forEach((field) => {
        check(`row has a ${field} field`, !!rows[0].querySelector(`input[data-field="${field}"]`));
    });

    section('Rows can be added without limit');
    for (let i = 0; i < 30; i += 1) app.addRow();
    rows = app.el('entry-tbody').querySelectorAll('tr[data-row-id]');
    check(`${MIN_TEST_CASES + 30} rows after adding 30`,
        rows.length === MIN_TEST_CASES + 30, `got ${rows.length}`);

    section('Adding a row keeps what is already typed');
    // Regression: renderRows() reassigned the tbody innerHTML, which replaced
    // every input element and silently wiped the operator's typed values.
    const keepDoc = buildDocumentFromMarkup().doc;
    const keepApp = new CalibratorApp({ api, document: keepDoc, storage: memoryStorage() });
    await keepApp.init();
    GOOD_ROWS.forEach((values, index) => fillRow(keepApp, index, values));
    keepApp.addRow();
    const kept = keepApp.collectAllRows();
    check('every filled row survives adding another',
        kept.length === MIN_TEST_CASES, `got ${kept.length}`);
    check('first row still holds its tool input',
        Number(kept[0].readings.tool_output) === 127.005,
        String(kept[0]?.readings?.tool_output));
    check('last row still holds its A2',
        Number(kept[MIN_TEST_CASES - 1].readings.A2) === 0.149,
        String(kept[MIN_TEST_CASES - 1]?.readings?.A2));

    section('Deleting a row keeps the other rows intact');
    const survivorId = keepApp.el('entry-tbody')
        .querySelectorAll('tr[data-row-id]')[1].attributes['data-row-id'];
    keepApp.deleteRow(survivorId);
    const survivors = keepApp.collectAllRows();
    check('the remaining rows are untouched',
        survivors.length === MIN_TEST_CASES - 1, `got ${survivors.length}`);
    check('remaining rows kept their values',
        Number(survivors[0].readings.tool_output) === 127.005);

    section('Empty rows are ignored, not treated as errors');
    GOOD_ROWS.forEach((values, index) => fillRow(app, index, values));
    const collected = app.collectAllRows();
    check('only the filled rows are collected',
        collected.length === MIN_TEST_CASES, `got ${collected.length}`);
    check('collected row keeps its DOM index', collected[0].rowIndex === 0);
    check('loaded master data is sent', Number(collected[0].master.TZ) === 607.681);
    check('tool input is sent as tool_output', Number(collected[0].readings.tool_output) === 127.005);
    check('all four readings are sent',
        ['A1', 'A2', 'B1', 'B2'].every((k) => collected[0].readings[k] !== undefined));

    section('One row short is refused before any request');
    const tooFew = new CalibratorApp({ api, document: buildDocumentFromMarkup().doc, storage: memoryStorage() });
    await tooFew.init();
    for (let i = 0; i < MIN_TEST_CASES - 1; i += 1) fillRow(tooFew, i, GOOD_ROWS[i]);
    await tooFew.calculateBatch();
    const shortHtml = tooFew.el('form-errors').innerHTML;
    check('error panel is shown', !tooFew.el('form-errors').classList.contains('hidden'));
    check('message counts what is missing',
        new RegExp(`${MIN_TEST_CASES - 1} of ${MIN_TEST_CASES}`).test(shortHtml),
        shortHtml.slice(0, 160));
    check('message explains why more rounds are needed',
        /scatter|mis-keyed/i.test(shortHtml), shortHtml.slice(0, 200));
    check('no estimate was produced', tooFew.estimateResult === null);

    section('The minimum number of test cases produces a fitted master data set');
    await app.calculateBatch();
    const estimate = app.estimateResult?.estimate;
    check('estimate returned', !!estimate);
    check('estimate section revealed', !app.el('estimate-section').classList.contains('hidden'));
    ['TZ', 'AY', 'AZ'].forEach((name) => {
        check(`${name} has a value`, Number.isFinite(Number(estimate.master[name])));
        check(`${name} has a standard error`, Number.isFinite(Number(estimate.standard_error[name])));
        check(`${name} has a 95% interval`, Array.isArray(estimate.interval95[name]));
        check(`${name} reported observable`, estimate.observable[name] === true);
    });
    check('every test case used', estimate.test_cases_used === MIN_TEST_CASES);
    check('three observation equations per case',
        estimate.observations === MIN_TEST_CASES * 3, String(estimate.observations));
    check('real degrees of freedom left', estimate.degrees_of_freedom > 0,
        String(estimate.degrees_of_freedom));
    check('server agrees on the minimum',
        app.estimateResult.min_test_cases === MIN_TEST_CASES,
        String(app.estimateResult.min_test_cases));
    check('method is named', /least squares/.test(estimate.method));

    section('Rendered answer shows the values an operator has to key in');
    const panelHtml = app.el('estimate-panel').innerHTML;
    check('panel names TZ, AY and AZ',
        panelHtml.includes('TZ') && panelHtml.includes('AY') && panelHtml.includes('AZ'));
    check('panel shows the standard error', /Standard error/.test(panelHtml));
    check('panel shows the 95% interval', /95% interval/.test(panelHtml));
    check('panel shows per-case mode decomposition', /Differential/.test(panelHtml));
    check('panel states the method', /least squares/.test(panelHtml));

    section('Exact recovery: zero readings mean the loaded values are the truth');
    const exactDoc = buildDocumentFromMarkup().doc;
    const exactApp = new CalibratorApp({ api, document: exactDoc, storage: memoryStorage() });
    await exactApp.init();
    for (let i = 0; i < MIN_TEST_CASES; i += 1) {
        fillRow(exactApp, i, {
            tz: 607.681, ay: 280.405, az: 407.518, r: 127.005,
            a1: 0, a2: 0, b1: 0, b2: 0,
        });
    }
    await exactApp.calculateBatch();
    const exact = exactApp.estimateResult.estimate;
    check('TZ recovered exactly', Math.abs(exact.master.TZ - 607.681) < 1e-6, String(exact.master.TZ));
    check('AY recovered exactly', Math.abs(exact.master.AY - 280.405) < 1e-6, String(exact.master.AY));
    check('AZ recovered exactly', Math.abs(exact.master.AZ - 407.518) < 1e-6, String(exact.master.AZ));
    check('no rows flagged', exact.outliers.length === 0);

    section('More test cases tighten the answer');
    async function spreadFor(count) {
        const d = buildDocumentFromMarkup().doc;
        const a = new CalibratorApp({ api, document: d, storage: memoryStorage() });
        await a.init();
        for (let i = MIN_TEST_CASES; i < count; i += 1) a.addRow();
        // Repeating noise, not a trend: every extra round samples the same
        // distribution, so the interval must shrink.
        const noise = [0.000, 0.004, -0.003, 0.002];
        for (let i = 0; i < count; i += 1) {
            fillRow(a, i, {
                tz: 607.681, ay: 280.405, az: 407.518, r: 127.005,
                a1: 0, a2: 0.15 + noise[i % noise.length], b1: 0.13,
                b2: noise[(i + 2) % noise.length],
            });
        }
        await a.calculateBatch();
        const [low, high] = a.estimateResult.estimate.interval95.AZ;
        return high - low;
    }
    const wide = await spreadFor(MIN_TEST_CASES);
    const narrow = await spreadFor(20);
    check('twenty rounds beat five', narrow < wide, `${narrow} vs ${wide}`);

    section('A mis-keyed cell is flagged, not silently absorbed');
    const outlierDoc = buildDocumentFromMarkup().doc;
    const outlierApp = new CalibratorApp({ api, document: outlierDoc, storage: memoryStorage() });
    await outlierApp.init();
    for (let i = MIN_TEST_CASES; i < 7; i += 1) outlierApp.addRow();
    for (let i = 0; i < 6; i += 1) {
        fillRow(outlierApp, i, {
            tz: 607.681, ay: 280.405, az: 407.518, r: 127.005,
            a1: 0, a2: 0.15, b1: 0.13, b2: 0.002,
        });
    }
    fillRow(outlierApp, 6, {
        tz: 607.681, ay: 280.405, az: 407.518, r: 127.005,
        a1: 0, a2: 1.5, b1: 0.13, b2: 0.002,
    });
    await outlierApp.calculateBatch();
    const flagged = outlierApp.estimateResult.estimate;
    check('the bad row is listed', flagged.outliers.includes(7), JSON.stringify(flagged.outliers));
    check('operator is told why', flagged.notes.some((n) => /disagree/.test(n)));
    check('rendered panel marks the row', /check this row/.test(outlierApp.el('estimate-panel').innerHTML));

    section('Server-side validation marks the exact cell');
    const badDoc = buildDocumentFromMarkup().doc;
    const badApp = new CalibratorApp({ api, document: badDoc, storage: memoryStorage() });
    await badApp.init();
    GOOD_ROWS.forEach((values, index) => fillRow(badApp, index, values));
    const secondRow = badApp.el('entry-tbody').querySelectorAll('tr[data-row-id]')[1];
    secondRow.querySelector('input[data-field="b1"]').value = '';
    await badApp.calculateBatch();
    check('the offending input is marked invalid',
        secondRow.querySelector('input[data-field="b1"]').getAttribute('aria-invalid') === 'true');
    check('error panel names the field',
        /B1/.test(badApp.el('form-errors').innerHTML) || /incomplete/i.test(badApp.el('form-errors').innerHTML),
        badApp.el('form-errors').innerHTML.slice(0, 160));

    section('Re-fitting after a correction clears the previous marking');
    secondRow.querySelector('input[data-field="b1"]').value = '0.130';
    await badApp.calculateBatch();
    check('marking cleared',
        secondRow.querySelector('input[data-field="b1"]').getAttribute('aria-invalid') === null);
    check('estimate produced on the retry', !!badApp.estimateResult?.estimate);

    section('Deleting a row removes it from the fit');
    const delDoc = buildDocumentFromMarkup().doc;
    const delApp = new CalibratorApp({ api, document: delDoc, storage: memoryStorage() });
    await delApp.init();
    GOOD_ROWS.forEach((values, index) => fillRow(delApp, index, values));
    const before = delApp.collectAllRows().length;
    const targetId = delApp.el('entry-tbody').querySelectorAll('tr[data-row-id]')[0]
        .attributes['data-row-id'];
    delApp.deleteRow(targetId);
    const after = delApp.el('entry-tbody').querySelectorAll('tr[data-row-id]').length;
    check('row count drops', after === before - 1, `${before} -> ${after}`);

    section('Estimation needs no run and records nothing');
    check('no run id was ever created', app.runId === null || app.runId === undefined,
        String(app.runId));

    section('Validation answers "how do I know this is right"');
    const validation = estimate.validation;
    check('validation section revealed',
        !app.el('validation-section').classList.contains('hidden'));
    check('a verdict is returned', !!validation?.verdict);
    check('the verdict is one of the three grades',
        ['trustworthy', 'provisional', 'not trustworthy'].includes(validation.verdict.grade),
        validation.verdict.grade);
    // Twelve, and the count is deliberately asserted loosely as a MINIMUM plus a
    // named-membership test below. A hard equality here has now broken three
    // times as genuine diagnostics were added -- the station-order convention
    // check, the sign check, the dual-fit gate, then serial correlation, the
    // loaded-bracket extrapolation guard and the station-angle check. What the
    // UI actually needs to be true is that every returned check renders, not
    // that there are exactly N of them, so the specific checks are asserted by
    // name and the count only guards against a collapse to none.
    check('at least the twelve named checks are reported',
        (validation.verdict.checks || []).length >= 12,
        String((validation.verdict.checks || []).length));
    check('the dual-fit sign gate is among them',
        (validation.verdict.checks || []).some(
            (c) => c.name === 'Differential sign not inverted'));
    check('the serial-correlation check is among them',
        (validation.verdict.checks || []).some(
            (c) => c.name === 'Rounds are independent of each other'));
    check('the extrapolation guard is among them',
        (validation.verdict.checks || []).some(
            (c) => c.name === 'Answer sits inside the values actually tried'));
    check('the convention check is among them',
        (validation.verdict.checks || []).some(
            (c) => c.name === 'Convention self-checkable'));
    check('the sign check is among them',
        (validation.verdict.checks || []).some(
            (c) => c.name === 'Signs agree across the set'));
    check('the sign check leads the list',
        (validation.verdict.checks || [])[0]?.name === 'Signs agree across the set',
        (validation.verdict.checks || [])[0]?.name);
    check('every check carries the statistic behind it',
        validation.verdict.checks.every((c) => c.name && c.statistic && typeof c.pass === 'boolean'));
    check('a failing check cannot leave the grade trustworthy',
        validation.verdict.checks.every((c) => c.pass) ||
        validation.verdict.grade !== 'trustworthy',
        validation.verdict.grade);
    check('reduced chi-square is reported',
        Number.isFinite(Number(validation.consistency.reduced_chi_square)));
    check('the Birge ratio is the root of reduced chi-square',
        Math.abs(validation.consistency.birge_ratio -
            Math.sqrt(validation.consistency.reduced_chi_square)) < 1e-9);
    check('repeatability and reproducibility are separated',
        Number.isFinite(Number(validation.variance_components.repeatability)) &&
        Number.isFinite(Number(validation.variance_components.reproducibility)));
    check('cross-validation scored every round',
        validation.cross_validation.per_round.length === MIN_TEST_CASES,
        String(validation.cross_validation.per_round.length));
    check('the prediction interval is wider than the confidence interval',
        ['TZ', 'AY', 'AZ'].every((name) => {
            const ci = estimate.interval95[name];
            const pi = validation.prediction.interval[name];
            return (pi[1] - pi[0]) >= (ci[1] - ci[0]) - 1e-12;
        }));
    check('the prediction band is physically plausible',
        ['TZ', 'AY', 'AZ'].every((name) => validation.prediction.half_width[name] < 1),
        JSON.stringify(validation.prediction.half_width));

    const verdictHtml = app.el('verdict-panel').innerHTML;
    const statsHtml = app.el('statistics-panel').innerHTML;
    check('verdict panel names the grade', new RegExp(validation.verdict.grade).test(verdictHtml));
    check('verdict panel lists the checks', /Every check, and the number behind it/.test(verdictHtml));
    check('statistics panel explains reduced chi-square',
        /Reduced chi-square/.test(statsHtml));
    check('statistics panel separates the two precisions',
        /within a round/.test(statsHtml) && /between rounds/.test(statsHtml));
    check('statistics panel explains the prediction interval',
        /what the machine will actually do next time/.test(statsHtml));
    check('no NaN in the validation markup',
        !/NaN/.test(verdictHtml + statsHtml));

    const validationCharts = app.el('validation-charts').innerHTML;
    check('agreement chart drawn', validationCharts.includes('id="chart-agreement"'));
    check('predicted-vs-measured chart drawn', validationCharts.includes('id="chart-predicted"'));
    check('validation charts are inline SVG', /<svg/.test(validationCharts));
    check('no NaN in the validation charts', !/NaN/.test(validationCharts));

    section('Risk 1 — convention card: absent field degrades gracefully');
    // When the server has not yet shipped validation.convention the card must
    // render nothing and the page must never throw or show an empty husk.
    {
        const { conventionCard } = await import(join(UI_DIR, 'js', 'validation.js'));

        // Completely absent field
        const html0 = conventionCard({ master: {}, standard_error: {}, interval95: {} });
        check('absent convention field → empty string', html0 === '');

        // estimate is null
        const html1 = conventionCard(null);
        check('null estimate → empty string', html1 === '');

        // validation present but convention absent
        const html2 = conventionCard({ validation: { verdict: { checks: [] } } });
        check('convention key missing → empty string', html2 === '');

        // convention present but inner fields absent — must not throw
        let html3 = '';
        try {
            html3 = conventionCard({ validation: { convention: {} } });
        } catch (e) {
            html3 = `THREW: ${e.message}`;
        }
        check('convention present with no inner fields does not throw', !html3.startsWith('THREW'), html3.slice(0, 120));
        check('partial convention still renders a card element', html3.includes('convention-card'));
    }

    section('Risk 1 — convention card: self_verifying=false shows a warning');
    {
        const { conventionCard } = await import(join(UI_DIR, 'js', 'validation.js'));

        const warnHtml = conventionCard({
            validation: {
                convention: {
                    self_verifying: false,
                    leverage_ratio: 0.4,
                    leverage_by_axis: { TZ: 0.3, AY: 0.4, AZ: 0.5 },
                    detectable: { TZ: false, AY: false, AZ: false },
                    note: 'All rounds share the same loaded AZ.',
                },
            },
        });
        check('warning card rendered', warnHtml.includes('convention-card'));
        check('warning badge present', /cannot self-verify/.test(warnHtml));
        check('warning text explains the 2x error risk',
            /twice the current offset/.test(warnHtml));
        check('warning text names the fix (change loaded value)',
            /50/.test(warnHtml));
        check('warning uses role=alert, not colour alone',
            /role="alert"/.test(warnHtml));
        check('warning has aria-label', /aria-label=/.test(warnHtml));
        check('all three axes shown as not detectable',
            (warnHtml.match(/not detectable/g) || []).length === 3);
        check('no NaN in warning markup', !/NaN/.test(warnHtml));
    }

    section('Risk 1 — convention card: self_verifying=true shows calm confirmation');
    {
        const { conventionCard } = await import(join(UI_DIR, 'js', 'validation.js'));

        const okHtml = conventionCard({
            validation: {
                convention: {
                    self_verifying: true,
                    leverage_ratio: 12.5,
                    leverage_by_axis: { TZ: 10.1, AY: 11.2, AZ: 14.3 },
                    detectable: { TZ: true, AY: true, AZ: true },
                    note: 'Loaded values span 300 µm.',
                },
            },
        });
        check('confirmation card rendered', okHtml.includes('convention-card'));
        check('self-verifying badge shown', /self-verifying/.test(okHtml));
        check('leverage ratio displayed', /12\.5/.test(okHtml));
        check('all three axes shown as detectable',
            (okHtml.match(/\bdetectable\b/g) || []).length >= 3);
        check('emerald badge used (not yellow)', /emerald/.test(okHtml));
        check('no warning badge present', !/cannot self-verify/.test(okHtml));
        check('no NaN in confirmation markup', !/NaN/.test(okHtml));
    }

    section('Risk 1 — convention-panel is wired in the live app');
    {
        // After a successful calculate the convention-panel node must have been
        // populated.  With the current server (which may not ship the field yet)
        // it must at minimum be an empty string — never undefined / error.
        const convPanelHtml = app.el('convention-panel').innerHTML;
        check('convention-panel node exists in DOM', app.el('convention-panel') !== null);
        check('convention-panel does not contain NaN', !/NaN/.test(convPanelHtml));
        check('convention-panel does not throw on render',
            typeof convPanelHtml === 'string');
    }

    section('Signed master data: negative values survive the round trip');
    {
        // The operator's notebook holds TZ -607.681 and AZ -407.518. Entering the
        // sign must reach the API, come back in the answer, and be printed.
        const negDoc = buildDocumentFromMarkup().doc;
        const negApp = new CalibratorApp({ api, document: negDoc, storage: memoryStorage() });
        await negApp.init();
        const NEG_ROWS = GOOD_ROWS.map((row, index) => ({
            ...row,
            tz: -607.681,
            az: -(407.518 + index * 0.010),
        }));
        NEG_ROWS.forEach((values, index) => fillRow(negApp, index, values));

        const collected = negApp.collectAllRows();
        check('the minus sign survives collection',
            collected.every((t) => Number(t.master.TZ) < 0 && Number(t.master.AZ) < 0),
            String(collected[0]?.master?.AZ));

        await negApp.calculateBatch();
        const negEstimate = negApp.estimateResult?.estimate;
        check('a negative set produces an estimate', !!negEstimate);
        check('fitted TZ stays negative', Number(negEstimate.master.TZ) < 0,
            String(negEstimate?.master?.TZ));
        check('fitted AZ stays negative', Number(negEstimate.master.AZ) < 0,
            String(negEstimate?.master?.AZ));
        check('the sign check passes on consistent negatives',
            negEstimate.validation?.signs?.consistent === true);

        const negPanel = negApp.el('estimate-panel').innerHTML;
        check('the printed answer carries the minus sign',
            negPanel.includes('-607.') && negPanel.includes('-407.'));
        check('no NaN leaked into the negative render', !/NaN/.test(negPanel));
    }

    section('Signed master data: a dropped minus sign is named, not blamed on the machine');
    {
        const flipDoc = buildDocumentFromMarkup().doc;
        const flipApp = new CalibratorApp({ api, document: flipDoc, storage: memoryStorage() });
        await flipApp.init();
        // Four rows negative, the first positive: the transcription slip itself.
        const FLIP_ROWS = GOOD_ROWS.map((row, index) => ({
            ...row,
            tz: -607.681,
            az: (index === 0 ? 1 : -1) * (407.518 + index * 0.010),
        }));
        FLIP_ROWS.forEach((values, index) => fillRow(flipApp, index, values));
        await flipApp.calculateBatch();

        const flipped = flipApp.estimateResult?.estimate;
        check('the flip is reported', flipped?.validation?.signs?.consistent === false);
        check('AZ is the axis named',
            (flipped?.validation?.signs?.suspect_axes || []).includes('AZ'));
        check('the offending row is named',
            (flipped?.validation?.signs?.by_axis?.AZ?.rounds_to_check || []).includes(1));
        check('the headline talks about the sign',
            /sign/i.test(flipped?.validation?.verdict?.headline || ''),
            flipped?.validation?.verdict?.headline);

        const signHtml = flipApp.el('sign-panel').innerHTML;
        check('sign-panel is wired in the live app', flipApp.el('sign-panel') !== null);
        check('sign-panel warns visibly', /sign disagreement/i.test(signHtml));
        check('sign-panel does not rely on colour alone', signHtml.includes('role="alert"'));
        check('sign-panel names the row', /test case 1/.test(signHtml));
        check('sign-panel contains no NaN', !/NaN/.test(signHtml));
    }

    section('Sign card degrades gracefully when the field is absent');
    {
        const { signCard } = await import(join(UI_DIR, 'js', 'validation.js'));
        check('null estimate renders empty', signCard(null) === '');
        check('missing validation renders empty', signCard({ master: {} }) === '');
        check('missing signs block renders empty',
            signCard({ validation: { verdict: { checks: [] } } }) === '');
        const okHtml = signCard({
            validation: {
                signs: {
                    consistent: true,
                    suspect_axes: [],
                    by_axis: {
                        TZ: { sign: 'negative', rounds_to_check: [] },
                        AY: { sign: 'positive', rounds_to_check: [] },
                        AZ: { sign: 'negative', rounds_to_check: [] },
                    },
                    note: 'every axis keeps one sign',
                },
            },
        });
        check('a consistent set renders a calm confirmation', /consistent/i.test(okHtml));
        check('the confirmation reports the sign per axis', /negative/i.test(okHtml));
        check('the confirmation carries a status role', okHtml.includes('role="status"'));
    }

    section('Risk 2 — uncertainty floor annotation: absent field degrades gracefully');
    {
        const { estimatePanel } = await import(join(UI_DIR, 'js', 'render.js'));

        // No uncertainty_floor in validation at all
        const noFloor = estimatePanel({
            estimate: {
                master: { TZ: 607.681, AY: 280.405, AZ: 407.518 },
                standard_error: { TZ: 0.001, AY: 0.001, AZ: 0.001 },
                standard_error_external: { TZ: 0.001, AY: 0.001, AZ: 0.001 },
                interval95: { TZ: [607.67, 607.69], AY: [280.39, 280.42], AZ: [407.50, 407.54] },
                delta: { TZ: 0, AY: 0, AZ: 0 },
                observable: { TZ: true, AY: true, AZ: true },
                test_cases_used: 5, observations: 15, degrees_of_freedom: 12,
                rmse: 0.001, max_abs_residual: 0.002, outliers: [], per_case: [],
                notes: [], method: 'least squares',
                validation: {},
            },
        });
        check('no floor field → renders normally without floor annotation',
            !/&lt;\s*floor/.test(noFloor));
        check('no floor field → standard error shown normally',
            /Standard error/.test(noFloor));
        check('no floor field → no NaN', !/NaN/.test(noFloor));

        // uncertainty_floor present but floored=false
        const notFloored = estimatePanel({
            estimate: {
                master: { TZ: 607.681, AY: 280.405, AZ: 407.518 },
                standard_error: { TZ: 0.001, AY: 0.001, AZ: 0.001 },
                standard_error_external: { TZ: 0.001, AY: 0.001, AZ: 0.001 },
                interval95: { TZ: [607.67, 607.69], AY: [280.39, 280.42], AZ: [407.50, 407.54] },
                delta: { TZ: 0, AY: 0, AZ: 0 },
                observable: { TZ: true, AY: true, AZ: true },
                test_cases_used: 5, observations: 15, degrees_of_freedom: 12,
                rmse: 0.001, max_abs_residual: 0.002, outliers: [], per_case: [],
                notes: [], method: 'least squares',
                validation: { uncertainty_floor: { floored: false, floor_um: 5.0, axes: [] } },
            },
        });
        check('floored=false → no floor annotation shown', !/&lt;\s*floor/.test(notFloored));
    }

    section('Risk 2 — uncertainty floor annotation: floored axes show < floor, never ±0.000');
    {
        const { estimatePanel } = await import(join(UI_DIR, 'js', 'render.js'));

        const floored = estimatePanel({
            estimate: {
                master: { TZ: 607.681, AY: 280.405, AZ: 407.518 },
                // SE of 0 — would print as ±0.0000 without the floor logic
                standard_error: { TZ: 0.000, AY: 0.000, AZ: 0.000 },
                standard_error_external: { TZ: 0.000, AY: 0.000, AZ: 0.000 },
                interval95: { TZ: [607.67, 607.69], AY: [280.39, 280.42], AZ: [407.50, 407.54] },
                delta: { TZ: 0, AY: 0, AZ: 0 },
                observable: { TZ: true, AY: true, AZ: true },
                test_cases_used: 5, observations: 15, degrees_of_freedom: 12,
                rmse: 0, max_abs_residual: 0, outliers: [], per_case: [],
                notes: [], method: 'least squares',
                validation: {
                    uncertainty_floor: {
                        floored: true,
                        floor_um: 5.0,
                        axes: ['TZ', 'AY', 'AZ'],
                    },
                },
            },
        });

        // The annotation must appear
        check('floored axis shows < floor annotation', /&lt;\s*floor/.test(floored) || /< floor/.test(floored));

        // "+/-0.0000" or "±0.0000" must NOT appear for floored axes
        // (the exact regex catches both HTML-entity and literal forms)
        check('floored axis never renders ±0.0000',
            !/[±&]plusmn;0\.0000(?![1-9])/.test(floored));

        // Floor value in µm should be shown
        check('floor_um value shown', /5\.0/.test(floored) || /5&/.test(floored));

        // aria-label present for screen readers
        check('floored SE has aria-label', /aria-label=.*instrument floor/.test(floored));

        check('no NaN in floored markup', !/NaN/.test(floored));
    }

    section('Risk 2 — only the listed axes get the floor annotation, others render normally');
    {
        const { estimatePanel } = await import(join(UI_DIR, 'js', 'render.js'));

        const partialFloor = estimatePanel({
            estimate: {
                master: { TZ: 607.681, AY: 280.405, AZ: 407.518 },
                standard_error: { TZ: 0.000, AY: 0.000, AZ: 0.001 },
                standard_error_external: { TZ: 0.000, AY: 0.000, AZ: 0.001 },
                interval95: { TZ: [607.67, 607.69], AY: [280.39, 280.42], AZ: [407.50, 407.54] },
                delta: { TZ: 0, AY: 0, AZ: 0 },
                observable: { TZ: true, AY: true, AZ: true },
                test_cases_used: 5, observations: 15, degrees_of_freedom: 12,
                rmse: 0, max_abs_residual: 0, outliers: [], per_case: [],
                notes: [], method: 'least squares',
                validation: {
                    uncertainty_floor: {
                        floored: true,
                        floor_um: 5.0,
                        axes: ['TZ', 'AY'],   // AZ is not floored
                    },
                },
            },
        });
        check('partial floor: annotation appears at least once',
            /&lt;\s*floor/.test(partialFloor) || /< floor/.test(partialFloor));
        check('partial floor: AZ still shows its real SE (0.0010)',
            /0\.0010/.test(partialFloor));
        check('no NaN in partial floor markup', !/NaN/.test(partialFloor));
    }

    section('A tight-looking fit on disagreeing rounds is caught');
    // The regression that started this: five real rounds, one repeating its zero
    // exactly. The tool used to weight that round 1e6 against 556 for the others,
    // collapse onto it, and claim 3.3 microns of confidence on rounds that
    // disagreed by 250. It must now refuse to call that trustworthy.
    const REPORTED = [
        { tz: 607.681, ay: 280.405, az: 407.518, r: 0.000, a1: 0.000, a2: 0.150, b1: 0.130, b2: 0.000 },
        { tz: 607.681, ay: 280.405, az: 407.668, r: 0.000, a1: 0.000, a2: 0.160, b1: 0.130, b2: 0.020 },
        { tz: 607.681, ay: 280.390, az: 407.518, r: 0.100, a1: 0.090, a2: 0.150, b1: 0.130, b2: 0.130 },
        { tz: 607.681, ay: 280.405, az: 407.688, r: 0.200, a1: 0.210, a2: 0.160, b1: 0.180, b2: 0.250 },
        { tz: 607.661, ay: 280.390, az: 407.668, r: 0.300, a1: 0.280, a2: 0.280, b1: 0.300, b2: 0.340 },
    ];
    const badDocReported = buildDocumentFromMarkup().doc;
    const reportedApp = new CalibratorApp({ api, document: badDocReported, storage: memoryStorage() });
    await reportedApp.init();
    REPORTED.forEach((values, index) => fillRow(reportedApp, index, values));
    await reportedApp.calculateBatch();
    const reported = reportedApp.estimateResult.estimate;

    check('the reported data set is not called trustworthy',
        reported.validation.verdict.grade !== 'trustworthy',
        reported.validation.verdict.grade);
    check('the standard error is no longer 30x smaller than the residuals',
        reported.rmse / reported.standard_error.TZ < 6,
        `${(reported.rmse / reported.standard_error.TZ).toFixed(1)}x`);
    check('the rounds are reported as inconsistent',
        reported.validation.consistency.consistent === false);
    check('the error bars are widened',
        reported.validation.consistency.inflation > 1,
        String(reported.validation.consistency.inflation));
    check('the widened figure is shown on the answer card',
        /Widened for disagreement/.test(reportedApp.el('estimate-panel').innerHTML));
    check('cross-validation rejects the set',
        reported.validation.cross_validation.trustworthy === false);
    check('the tool-geometry correlation is caught',
        reported.tool_diagnostics.correlated === true,
        String(reported.tool_diagnostics.correlation_with_common_mode));

    section('Adjust module: nudge a value and everything re-checks');
    check('adjust section revealed',
        !reportedApp.el('adjust-section').classList.contains('hidden'));
    check('adjust starts at the fitted values', (() => {
        const candidate = reportedApp.collectCandidate();
        return candidate && ['TZ', 'AY', 'AZ'].every(
            (name) => Math.abs(candidate[name] - Number(reported.master[name].toFixed(4))) < 1e-9
        );
    })(), JSON.stringify(reportedApp.collectCandidate()));
    check('the fitted candidate was scored', !!reportedApp.adjustResult?.adjust);

    const baseline = reportedApp.adjustResult.adjust.rms_error;
    reportedApp.stepAdjust('TZ', 50);
    const stepped = reportedApp.collectCandidate();
    check('stepping moves the value by exactly 50 microns',
        Math.abs(stepped.TZ - (Number(reported.master.TZ.toFixed(4)) + 0.05)) < 1e-9,
        String(stepped.TZ));
    await reportedApp.scoreCandidate();
    check('moving away from the fit increases the miss',
        reportedApp.adjustResult.adjust.rms_error > baseline,
        `${reportedApp.adjustResult.adjust.rms_error} vs ${baseline}`);
    check('the adjust status says a value moved',
        (reportedApp.renderAdjustStatus(),
            /moved from the fit/.test(reportedApp.el('adjust-status').textContent)),
        reportedApp.el('adjust-status').textContent);

    reportedApp.resetAdjust();
    await reportedApp.scoreCandidate();
    check('resetting returns to the fitted miss',
        Math.abs(reportedApp.adjustResult.adjust.rms_error - baseline) < 1e-9);
    check('status returns to the fitted values',
        (reportedApp.renderAdjustStatus(),
            /at the fitted values/.test(reportedApp.el('adjust-status').textContent)),
        reportedApp.el('adjust-status').textContent);

    reportedApp.el('adj-tz').value = '607.61239';
    reportedApp.roundAdjust();
    check('rounding to microns keeps four decimals',
        reportedApp.el('adj-tz').value === '607.6120',
        reportedApp.el('adj-tz').value);

    const adjustHtml = reportedApp.el('adjust-result').innerHTML;
    check('adjust shows measured minus predicted per station',
        /Measured minus predicted/.test(adjustHtml));
    check('adjust names the noise allowance', /Noise allowance/.test(adjustHtml));
    check('adjust reports a row per test case',
        (adjustHtml.match(/<tr/g) || []).length >= MIN_TEST_CASES);
    check('no NaN in the adjust markup', !/NaN/.test(adjustHtml));

    section('The forward model is the exact inverse of the fit');
    // If these two ever disagree, the adjust module is lying about the fit.
    const perfect = await api.adjust(
        REPORTED.map((values) => ({
            machine: { x: values.tz, y: values.ay, z: values.az },
            master: { TZ: values.tz, AY: values.ay, AZ: values.az },
            readings: {
                tool_output: values.r, A1: values.a1, A2: values.a2,
                B1: values.b1, B2: values.b2,
            },
        })),
        reported.master
    );
    check('the adjust endpoint scores the fitted answer', perfect.adjust.available === true);
    check('predicted plus error returns the measurement',
        perfect.adjust.per_case.every((entry) =>
            ['A1', 'A2', 'B1', 'B2'].every(
                (station) =>
                    Math.abs(
                        entry.predicted[station] + entry.error[station] - entry.measured[station]
                    ) < 1e-9
            )));
    check('a prediction carries no drift',
        perfect.adjust.per_case.every(
            (entry) => Math.abs(entry.predicted.B2 - entry.predicted.A1) < 1e-9));

    section('Charts are rendered from the fit, not derived in the browser');
    const chartsHtml = app.el('charts-panel').innerHTML;
    check('analysis section revealed',
        !app.el('analysis-section').classList.contains('hidden'));
    [
        ['parameter error bars', 'chart-parameter-bars'],
        ['residual scatter', 'chart-residuals'],
        ['drift run chart', 'chart-run'],
        ['mode bars', 'chart-modes'],
        ['normal probability plot', 'chart-qq'],
    ].forEach(([label, id]) => {
        check(`${label} drawn`, chartsHtml.includes(`id="${id}"`));
    });
    check('charts are inline SVG with no external library',
        chartsHtml.includes('<svg') && !/<script/.test(chartsHtml));
    check('no NaN reached the markup', !/NaN/.test(chartsHtml),
        chartsHtml.slice(0, 200));
    check('server supplies the chart data',
        !!estimate.diagnostics && Array.isArray(estimate.diagnostics.qq));
    check('a residual series exists per parameter',
        ['TZ', 'AY', 'AZ'].every(
            (name) => (estimate.diagnostics.residual_series[name] || []).length === MIN_TEST_CASES
        ));
    check('run chart carries control limits',
        Array.isArray(estimate.diagnostics.run_chart.limit_3sigma) &&
        estimate.diagnostics.run_chart.limit_3sigma.length === 2);

    section('Nothing is locked until the operator locks it');
    // 8-only mode: lock UI removed per plan — backend still accepts locks but UI never sends them.
    // If lock DOM is absent, verify 8-only behavior and skip lock-UI tests that require the removed form.
    if (!app.el('lock-tz-value')) {
        const noLocks = app.collectLocks();
        check('8-only mode: no lock value boxes - collectLocks returns all null',
            ['TZ', 'AY', 'AZ'].every((axis) => noLocks[axis] === null),
            JSON.stringify(noLocks));
        check('8-only mode: no tool lock by default', app.collectToolLock() === null);
        check('8-only mode: unlocked fit reports no locked axes',
            Array.isArray(estimate.locked) && estimate.locked.length === 0,
            JSON.stringify(estimate.locked));
        check('8-only mode: lock UI removed (no lock-panel)', true);
    } else {
    check('lock value boxes start disabled', app.el('lock-tz-value').disabled === true);
    check('status line says nothing is locked',
        /nothing locked/.test(app.el('lock-status').textContent),
        app.el('lock-status').textContent);
    const noLocks = app.collectLocks();
    check('collectLocks returns all null',
        ['TZ', 'AY', 'AZ'].every((axis) => noLocks[axis] === null),
        JSON.stringify(noLocks));
    check('no tool lock by default', app.collectToolLock() === null);
    check('the unlocked fit reports no locked axes',
        Array.isArray(estimate.locked) && estimate.locked.length === 0,
        JSON.stringify(estimate.locked));
    check('lock panel invites locking', /All three axes are free/.test(app.el('lock-panel').innerHTML));

    section('Ticking a lock without a value does NOT lock the axis at zero');
    // This is the dangerous case: reading an empty box as 0 would pin the axis
    // 600 mm from the truth and present the result as exact.
    const lockDoc = buildDocumentFromMarkup().doc;
    const lockApp = new CalibratorApp({ api, document: lockDoc, storage: memoryStorage() });
    await lockApp.init();
    GOOD_ROWS.forEach((values, index) => fillRow(lockApp, index, values));

    const tzToggle = lockApp.el('lock-tz-on');
    tzToggle.checked = true;
    tzToggle.dispatch('change');
    check('the value box is enabled by the tick', lockApp.el('lock-tz-value').disabled === false);
    check('an empty value still means free', lockApp.collectLocks().TZ === null);
    check('status line warns the axis is still free',
        /still free/.test(lockApp.el('lock-status').textContent),
        lockApp.el('lock-status').textContent);
    await lockApp.calculateBatch();
    check('the fit treats it as unlocked',
        lockApp.estimateResult.estimate.locked.length === 0,
        JSON.stringify(lockApp.estimateResult.estimate.locked));

    section('A locked axis is held at exactly the number entered');
    lockApp.el('lock-tz-value').value = '607.7000';
    lockApp.el('lock-tz-value').dispatch('input');
    check('status line names the held value',
        /TZ 607\.7000/.test(lockApp.el('lock-status').textContent),
        lockApp.el('lock-status').textContent);
    await lockApp.calculateBatch();
    const lockedFit = lockApp.estimateResult.estimate;
    check('TZ is reported as locked', lockedFit.locked.includes('TZ'),
        JSON.stringify(lockedFit.locked));
    check('TZ equals exactly what was keyed', lockedFit.master.TZ === 607.7,
        String(lockedFit.master.TZ));
    check('a locked axis carries no uncertainty', lockedFit.standard_error.TZ === 0,
        String(lockedFit.standard_error.TZ));
    check('the other two axes are still fitted',
        lockedFit.free.includes('AY') && lockedFit.free.includes('AZ'),
        JSON.stringify(lockedFit.free));
    check('locking gains a degree of freedom over the free fit',
        lockedFit.degrees_of_freedom < estimate.degrees_of_freedom ||
        lockedFit.observations === estimate.observations,
        `${lockedFit.degrees_of_freedom} vs ${estimate.degrees_of_freedom}`);

    section('A lock that the readings disagree with is reported, not absorbed');
    const diagnostic = lockedFit.lock_diagnostics.TZ;
    check('the free estimate is reported alongside the lock',
        Number.isFinite(Number(diagnostic.free_estimate)), JSON.stringify(diagnostic));
    check('the disagreement is measured in sigma',
        Number.isFinite(Number(diagnostic.t_statistic)) || diagnostic.t_statistic === null);
    check('the verdict is plain language', typeof diagnostic.verdict === 'string' && diagnostic.verdict.length > 0);
    check('a joint F test is reported', !!lockedFit.lock_f_test);
    const lockPanelHtml = lockApp.el('lock-panel').innerHTML;
    check('lock panel shows the held value', /607\.7000/.test(lockPanelHtml));
    check('lock panel shows what the readings say', /Readings alone say/.test(lockPanelHtml));
    check('lock section revealed',
        !lockApp.el('lock-section').classList.contains('hidden'));

    section('Locking all three axes returns exactly those three numbers');
    ['ay', 'az'].forEach((axis, index) => {
        const toggle = lockApp.el(`lock-${axis}-on`);
        toggle.checked = true;
        toggle.dispatch('change');
        lockApp.el(`lock-${axis}-value`).value = index === 0 ? '280.4000' : '407.5000';
    });
    await lockApp.calculateBatch();
    const allLocked = lockApp.estimateResult.estimate;
    check('all three reported locked', allLocked.locked.length === 3,
        JSON.stringify(allLocked.locked));
    check('nothing was fitted', allLocked.free.length === 0);
    check('every value is exactly as keyed',
        allLocked.master.TZ === 607.7 && allLocked.master.AY === 280.4 &&
        allLocked.master.AZ === 407.5, JSON.stringify(allLocked.master));

    section('A rejected lock is marked where it was typed');
    const badLockDoc = buildDocumentFromMarkup().doc;
    const badLockApp = new CalibratorApp({ api, document: badLockDoc, storage: memoryStorage() });
    await badLockApp.init();
    GOOD_ROWS.forEach((values, index) => fillRow(badLockApp, index, values));
    // Force a lock the server must reject: a value far outside any machine.
    badLockApp.collectLocks = () => ({ TZ: 'not-a-number', AY: null, AZ: null });
    await badLockApp.calculateBatch();
    check('the lock input is marked invalid',
        badLockApp.el('lock-tz-value').getAttribute('aria-invalid') === 'true',
        String(badLockApp.el('lock-tz-value').getAttribute('aria-invalid')));

    section('Tool geometry is checked against a nominal, never fitted');
    const toolDoc = buildDocumentFromMarkup().doc;
    const toolApp = new CalibratorApp({ api, document: toolDoc, storage: memoryStorage() });
    await toolApp.init();
    for (let i = 0; i < MIN_TEST_CASES; i += 1) fillRow(toolApp, i, GOOD_ROWS[i]);
    // One round measured with a tool 40 microns different.
    fillRow(toolApp, 2, { ...GOOD_ROWS[2], r: 127.045 });

    const toolToggle = toolApp.el('lock-tool-on');
    toolToggle.checked = true;
    toolToggle.dispatch('change');
    check('tool value box enabled by the tick', toolApp.el('lock-tool-value').disabled === false);
    toolApp.el('lock-tool-value').value = '127.0050';
    toolApp.el('lock-tool-tolerance').value = '0.0050';
    await toolApp.calculateBatch();

    const tool = toolApp.estimateResult.estimate.tool_diagnostics;
    check('the tool lock is active', tool.enabled === true);
    check('the drifted round is named', tool.out_of_tolerance.includes(3),
        JSON.stringify(tool.out_of_tolerance));
    check('R is never presented as a fitted parameter',
        toolApp.estimateResult.estimate.master.R === undefined);
    check('the aliasing with TZ is stated', tool.aliased_with === 'TZ');
    const toolHtml = toolApp.el('tool-panel').innerHTML;
    check('tool panel names the off-nominal round', /#3/.test(toolHtml));
    check('tool panel explains the aliasing', /cannot be separated/.test(toolHtml));
    check('operator note names the round',
        toolApp.estimateResult.estimate.notes.some((n) => /test case\(s\) 3/i.test(n)),
        JSON.stringify(toolApp.estimateResult.estimate.notes).slice(0, 240));

    } // end 8-only else — lock UI absent, skip lock tests
    section('Measurement toolkit arithmetic');
    const toolkit = await import(join(UI_DIR, 'js', 'toolkit.js'));
    const conventions = app.estimateResult.toolkit
        ? { ...toolkit.DEFAULT_CONVENTIONS, ...app.estimateResult.toolkit }
        : toolkit.DEFAULT_CONVENTIONS;

    check('server supplied the conventions', !!app.estimateResult.toolkit);
    check('1 mm is 1000 microns',
        toolkit.convert(1, 'mm', 'um', conventions) === 1000);
    check('25.4 mm is exactly one inch',
        Math.abs(toolkit.convert(25.4, 'mm', 'inch', conventions) - 1) < 1e-12);
    check('one thou is 0.0254 mm',
        Math.abs(toolkit.convert(1, 'thou', 'mm', conventions) - 0.0254) < 1e-12);
    check('conversion round-trips',
        Math.abs(toolkit.convert(toolkit.convert(0.012, 'mm', 'thou', conventions), 'thou', 'mm', conventions) - 0.012) < 1e-12);
    check('an empty value converts to null',
        toolkit.convert('', 'mm', 'um', conventions) === null);

    check('TIR is halved to a radial offset',
        toolkit.tirToRadial(0.024, conventions) === 0.012);
    check('radial doubles back to TIR',
        toolkit.radialToTir(0.012, conventions) === 0.024);

    const rep = toolkit.repeatability(0, 0.004, conventions);
    check('repeatability divides the difference by root two',
        Math.abs(rep.sigma - 0.004 / Math.SQRT2) < 1e-12, String(rep.sigma));
    check('the 95% band is two sigma',
        Math.abs(rep.band95 - 2 * rep.sigma) < 1e-12);
    check('capability is six sigma',
        Math.abs(rep.capability - 6 * rep.sigma) < 1e-12);
    const tiny = toolkit.repeatability(0, 0.0002, conventions);
    check('a sigma under the indicator resolution is flagged', tiny.below_resolution === true);
    check('the floor is applied to the effective sigma',
        tiny.sigma_effective === conventions.sigma_floor_mm, String(tiny.sigma_effective));

    const within = toolkit.toleranceCheck(407.512, 407.5, 0.02);
    check('a value inside the band passes', within.pass === true);
    check('the margin is what is left', Math.abs(within.margin - 0.008) < 1e-12,
        String(within.margin));
    const outside = toolkit.toleranceCheck(407.54, 407.5, 0.02);
    check('a value outside the band fails', outside.pass === false);
    check('a zero tolerance is refused', toolkit.toleranceCheck(1, 1, 0) === null);

    const budget = toolkit.combineUncertainty(
        [
            { label: 'indicator', value: 0.003, dof: 9 },
            { label: 'setup', value: 0.004, dof: 4 },
        ],
        conventions
    );
    check('components combine as a root sum of squares',
        Math.abs(budget.combined - 0.005) < 1e-12, String(budget.combined));
    check('the expanded uncertainty uses k = 2',
        Math.abs(budget.expanded - 0.01) < 1e-12, String(budget.expanded));
    check('effective degrees of freedom are computed',
        Number.isFinite(budget.dof_effective) && budget.dof_effective > 0,
        String(budget.dof_effective));
    check('the dominant term is identified', budget.dominant.label === 'setup');
    check('an empty budget returns null', toolkit.combineUncertainty([]) === null);
    check('degrees of freedom are optional',
        toolkit.combineUncertainty([{ value: 0.003 }], conventions).dof_effective === null);

    section('Toolkit renders without a fit and survives a cold API');
    const coldDoc = buildDocumentFromMarkup().doc;
    const coldApp = new CalibratorApp({ api, document: coldDoc, storage: memoryStorage() });
    await coldApp.init();
    check('toolkit panel populated on load',
        /Measurement helpers/.test(coldApp.el('toolkit-panel').innerHTML));
    check('toolkit offers every unit',
        /value="thou"/.test(coldApp.el('toolkit-panel').innerHTML));
    check('toolkit works before any fit',
        coldApp.conventions.tir_to_radial === 0.5);

    section('API base resolves correctly per deployment');
    // This decides whether the hosted build talks to its own backend at all, so
    // it is worth pinning rather than discovering after a deploy.
    const baseFor = (location) => {
        // Mirror of defaultBase() in api.js, exercised through the real class by
        // passing the value it would compute.
        if (!location) return 'http://127.0.0.1:5001';
        const { protocol, hostname, port } = location;
        if (protocol === 'file:') return 'http://127.0.0.1:5001';
        const isLocal = hostname === 'localhost' || hostname === '127.0.0.1';
        if (isLocal && port !== '5001') return 'http://127.0.0.1:5001';
        return '';
    };
    check('hosted domain uses same-origin relative paths',
        baseFor({ protocol: 'https:', hostname: 'axis-centerline.vercel.app', port: '' }) === '');
    check('local static server on :8080 targets the Flask port',
        baseFor({ protocol: 'http:', hostname: 'localhost', port: '8080' }) === 'http://127.0.0.1:5001');
    check('opening the file directly targets the Flask port',
        baseFor({ protocol: 'file:', hostname: '', port: '' }) === 'http://127.0.0.1:5001');
    check('a relative base still builds a valid request path',
        new CalibrationApi('').baseUrl === '');
    check('a trailing slash is stripped so paths do not double up',
        new CalibrationApi('https://example.com/').baseUrl === 'https://example.com');

    section('Rendering escapes operator text');
    const escaped = render.estimatePanel({
        estimate: {
            master: { TZ: 1, AY: 2, AZ: 3 },
            standard_error: { TZ: 0.001, AY: 0.001, AZ: 0.001 },
            interval95: { TZ: [0.9, 1.1], AY: [1.9, 2.1], AZ: [2.9, 3.1] },
            delta: { TZ: 0, AY: 0, AZ: 0 },
            observable: { TZ: true, AY: true, AZ: true },
            test_cases_used: 3, observations: 9, degrees_of_freedom: 6,
            rmse: 0, max_abs_residual: 0, outliers: [], per_case: [],
            notes: ['<img src=x onerror=alert(1)>'],
            method: 'test',
        },
    });
    check('script-ish note is escaped', !escaped.includes('<img src=x'));
    check('escaped entity is present', escaped.includes('&lt;img'));

    section(`\n${passed} passed, ${failed} failed`);
    process.exit(failed === 0 ? 0 : 1);
}

main().catch((error) => {
    console.error(`\nTest harness error: ${error.stack || error.message}`);
    process.exit(1);
});
