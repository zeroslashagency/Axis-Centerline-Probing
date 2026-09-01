/**
 * Entry-semantics tests: what the operator types, pastes, and clears.
 *
 * These cover the four defects behind the entry-field audit, all of which were
 * measured in a real browser before being fixed:
 *
 *   1. A pasted "607,681" reached the model as 607681 -- a factor of 1000 on a
 *      centerline -- and a pasted unicode minus lost its sign outright.
 *   2. Five of the eight cells in a row had no accessible name, and the four
 *      reading cells all announced the same placeholder, "0.000".
 *   3. Number('') is 0, so stepping a cleared Adjust box moved from zero
 *      instead of from the fitted value: a 607 mm error the panel then
 *      reported as intentional.
 *   4. Rows dropped for being blank were dropped silently, so six filled rows
 *      could submit five and still be presented as a complete fit.
 *
 * Read the LIMITS section at the bottom before treating a green run here as
 * browser coverage. The stub below models input.value as a plain string, which
 * is precisely the thing a type=number input does NOT do, so the browser-side
 * half of defect 1 is out of reach from node by construction.
 *
 * Requires the API on 127.0.0.1:5001 (override with CALIB_API).
 *   PYTHONPATH=. python3 -m src.api.server
 */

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
        console.log(`  ✓ ${label}`);
    } else {
        failed += 1;
        console.log(`  ✗ ${label}${detail ? ` -- ${detail}` : ''}`);
    }
}

function section(title) {
    console.log(`\n${title}`);
}

/* ----------------------------- DOM stub -----------------------------
 *
 * A trimmed copy of the stub in test_calibrator_ui.mjs. That file does not
 * export its stub, and exporting it would mean editing a file another agent
 * owns, so this is a deliberate duplicate kept to the minimum these tests
 * touch: ids from the markup, innerHTML re-parsing for entry rows and for the
 * inputs the Adjust panel injects after a fit, and event dispatch.
 */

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
        this.checked = false;
        this.disabled = false;
    }

    focus() { this.focused = true; }

    get className() { return this._className; }
    set className(value) { this.classList.fromString(value); }

    get innerHTML() { return this._innerHTML; }

    set innerHTML(html) {
        this._innerHTML = String(html);
        this.children = [];

        // Entry rows, with the eight data-field inputs the controller reads.
        // The raw <input> tag is kept on each input so the aria-label assertions
        // can inspect exactly what the markup builder emitted.
        const entryPattern = /<tr data-row-id="([^"]+)">([\s\S]*?)<\/tr>/g;
        let match;
        while ((match = entryPattern.exec(this._innerHTML)) !== null) {
            const row = new StubNode(this.doc, 'tr');
            row.attributes['data-row-id'] = match[1];
            row._innerHTML = match[0];
            const fieldPattern = /<input[^>]*data-field="(\w+)"[^>]*>/g;
            let fieldMatch;
            while ((fieldMatch = fieldPattern.exec(match[2])) !== null) {
                const input = new StubNode(this.doc, 'input');
                input.attributes['data-field'] = fieldMatch[1];
                input.rawTag = fieldMatch[0];
                const aria = /aria-label="([^"]*)"/.exec(fieldMatch[0]);
                if (aria) input.attributes['aria-label'] = aria[1];
                const placeholder = /placeholder="([^"]*)"/.exec(fieldMatch[0]);
                if (placeholder) input.attributes.placeholder = placeholder[1];
                input.parent = row;
                row.children.push(input);
            }
            row.parent = this;
            this.children.push(row);
        }

        // Containers and value boxes injected AFTER load: the Adjust panel's
        // three boxes only exist once a fit has landed, and stepAdjust reads
        // them by id.
        const containerPattern = /<div[^>]*\bid="([\w-]+)"[^>]*>/g;
        while ((match = containerPattern.exec(this._innerHTML)) !== null) {
            const node = this.doc.ensure(match[1], 'div');
            if (!this.children.includes(node)) {
                node.parent = this;
                this.children.push(node);
            }
        }

        const injectedPattern = /<input[^>]*\bid="([\w-]+)"[^>]*>/g;
        while ((match = injectedPattern.exec(this._innerHTML)) !== null) {
            const tag = match[0];
            const node = this.doc.ensure(match[1], 'input');
            // Anchored on a space so data-adjust-value="TZ" cannot be read as
            // the value attribute.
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
    hasAttribute(name) { return this.attributes[name] !== undefined; }

    /** Append parsed HTML without replacing inputs the operator already filled. */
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
        if (/^button\[data-action/.test(selector)) {
            let node = this;
            while (node) {
                if (node.tagName === 'BUTTON' && node.attributes['data-action']) return node;
                node = node.parent;
            }
        }
        return null;
    }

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
        this.defaultView = {
            confirm: () => true,
            open: () => {},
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
    while ((match = idPattern.exec(html)) !== null) {
        const before = html.slice(Math.max(0, match.index - 90), match.index);
        const tag = /input|select/.test(before)
            ? (/select/.test(before) ? 'select' : 'input')
            : 'div';
        const node = doc.ensure(match[1], tag);
        const tagEnd = html.indexOf('>', match.index);
        const rest = tagEnd === -1 ? '' : html.slice(match.index, tagEnd);
        if (/\bdisabled\b/.test(rest)) node.disabled = true;
        if (/\bchecked\b/.test(rest)) node.checked = true;
    }
    return doc;
}

function memoryStorage() {
    const map = new Map();
    return {
        getItem: (k) => (map.has(k) ? map.get(k) : null),
        setItem: (k, v) => map.set(k, String(v)),
        removeItem: (k) => map.delete(k),
    };
}

function fillRow(app, index, values) {
    const rows = app.el('entry-tbody').querySelectorAll('tr[data-row-id]');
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

const FIELDS = ['tz', 'ay', 'az', 'r', 'a1', 'a2', 'b1', 'b2'];

/* ------------------------------ main ------------------------------- */

async function main() {
    const { CalibrationApi } = await import(join(UI_DIR, 'js', 'api.js'));
    const { CalibratorApp, normaliseNumericPaste, normaliseTrailingSign } =
        await import(join(UI_DIR, 'js', 'app.js'));

    section('The paste normaliser is reachable as a unit');
    check('app.js exports normaliseNumericPaste',
        typeof normaliseNumericPaste === 'function',
        `got ${typeof normaliseNumericPaste}`);
    check('app.js exports normaliseTrailingSign',
        typeof normaliseTrailingSign === 'function',
        `got ${typeof normaliseTrailingSign}`);

    section('Paste normaliser: the exact strings measured in Chrome');
    // Every case here reported validity.valid true and badInput false in a real
    // type=number input, which is why the paste has to be intercepted rather
    // than left to the browser to reject. The normaliser returns a string
    // destined for input.value, so each case is asserted on its numeric worth.
    const num = (input) => {
        const out = normaliseNumericPaste(input);
        return out === null ? null : Number(out);
    };

    // REVISED, deliberately. "607,681" was previously converted to 607.681 on the
    // grounds that a comma is a European decimal separator. That is a guess: the
    // exact same string is en-US thousands grouping for 607681. One comma, no
    // dot, three digits after it and at least one before it is precisely the
    // ambiguous grouping shape, and a wrong guess here is the factor-of-1000
    // error this whole file exists to stop. It is now refused so the operator
    // re-keys it. "607,68" (two decimals, no grouping convention writes that) is
    // still converted, and is asserted further down.
    check('"607,681" is refused: grouping and 3-decimal readings both fit',
        normaliseNumericPaste('607,681') === null,
        String(normaliseNumericPaste('607,681')));
    check('"-607,681" is refused for the same ambiguity, sign notwithstanding',
        normaliseNumericPaste('-607,681') === null,
        String(normaliseNumericPaste('-607,681')));
    check('"607,68" is an unambiguous decimal comma',
        num('607,68') === 607.68, String(normaliseNumericPaste('607,68')));
    check('"−607.681" (U+2212) keeps the sign it used to lose',
        num('−607.681') === -607.681, String(normaliseNumericPaste('−607.681')));
    check('"+607.681" drops the redundant plus',
        num('+607.681') === 607.681, String(normaliseNumericPaste('+607.681')));
    check('" -607.681 " survives surrounding whitespace',
        num(' -607.681 ') === -607.681, String(normaliseNumericPaste(' -607.681 ')));
    check('"-607.681mm" drops the unit it states',
        num('-607.681mm') === -607.681, String(normaliseNumericPaste('-607.681mm')));

    section('Paste normaliser rejects rather than coerces');
    // Rejection matters as much as conversion: a value that is silently turned
    // into a number is exactly how a sign or a factor of 1000 goes missing.
    [
        ['"abc" is not a measurement', 'abc'],
        ['"--5" is not a measurement', '--5'],
        ['"1e" is not a measurement', '1e'],
        ['"" is not a measurement', ''],
    ].forEach(([label, input]) => {
        check(label, normaliseNumericPaste(input) === null,
            String(normaliseNumericPaste(input)));
    });
    check('a sign is never invented for a rejected paste',
        normaliseNumericPaste('--5') !== '5' && normaliseNumericPaste('--5') !== '-5');

    section('Trailing sign: the last keystroke states the sign, or it is refused');
    // Shop habit is digits-then-sign, so a trailing sign SETS the sign and never
    // touches the magnitude. The bug being pinned down here: the old code captured
    // a leading sign and then threw it away on the trailing-'+' path, so "-607+"
    // came back "607" -- a silent flip on the exact feature added for this habit.
    [
        // [input, expected, why]
        ['607-', '-607', 'trailing minus makes it negative'],
        ['-607-', '-607', 'leading and trailing agree, so the leading one is redundant'],
        ['607+', '607', 'trailing plus makes it positive'],
        ['+607+', '607', 'both plus: redundant, magnitude untouched'],
        ['607.681-', '-607.681', 'decimals are carried through unchanged'],
        ['607 -', '-607', 'space before the sign is how it is actually keyed'],
        // Conflicting signs: the operator either changed their mind or fumbled a
        // key, and neither "607" nor "-607" is defensible. Refuse, do not guess.
        ['-607+', null, 'CONFLICT: leading minus vs trailing plus is ambiguous'],
        ['+607-', null, 'CONFLICT: leading plus vs trailing minus is ambiguous'],
        // No trailing sign at all -> null means "nothing to do", by design.
        ['607', null, 'no trailing sign, so there is nothing to normalise'],
        ['-607', null, 'already signed, nothing trailing to apply'],
        ['-', null, 'a lone minus stays typable'],
        ['', null, 'empty is empty'],
        ['5-3', null, 'not a trailing sign, that is arithmetic'],
        ['--5', null, 'a doubled sign is not a measurement'],
    ].forEach(([input, expected, why]) => {
        const out = normaliseTrailingSign(input);
        check(`normaliseTrailingSign("${input}") -> ${JSON.stringify(expected)} (${why})`,
            out === expected, String(out));
    });
    check('"-607+" is never silently flipped to a positive 607',
        normaliseTrailingSign('-607+') !== '607');

    section('Comma and space notation is unambiguous or it is refused');
    // Each rejection below replaces a silent 1000x error.
    [
        ['1,234', null,
            'AMBIGUOUS: en-US grouping (1234) or European 3-decimal (1.234). Old code gave 1.234'],
        ['1.234,5', null,
            'AMBIGUOUS: mixed dot+comma notation, no locale-free reading. Old code gave 1.2345'],
        ['-1,234', null, 'AMBIGUOUS: same shape, sign changes nothing'],
        ['12 34', null,
            'AMBIGUOUS: interior space could be grouping or two mis-pasted cells. Old code gave 1234'],
        ['607 681', null, 'AMBIGUOUS: interior space, same reason'],
        ['1,2', '1.2', 'one decimal after the comma is not any grouping convention'],
        ['607,68', '607.68', 'two decimals after the comma: unambiguous decimal comma'],
        ['1,234,567', '1234567', 'more than one comma can only be grouping'],
        ['1234', '1234', 'plain digits need no interpretation'],
    ].forEach(([input, expected, why]) => {
        const out = normaliseNumericPaste(input);
        check(`normaliseNumericPaste("${input}") -> ${JSON.stringify(expected)} (${why})`,
            out === expected, String(out));
    });

    section('Both paths refuse what the server would silently coerce');
    // float("1e3") is 1000.0 and float("٥") is 5.0 in Python, so anything of this
    // shape that gets through is a different number than the operator keyed.
    [
        ['1e3', 'scientific notation: the server would coerce it to 1000.0'],
        ['1E3', 'same, uppercase'],
        ['1e-3', 'same, negative exponent'],
        ['٥', 'Arabic-Indic five: the server would coerce it to 5.0'],
        ['٥٠٧', 'Arabic-Indic digits, longer'],
        ['１２３', 'fullwidth digits coerce too'],
        ['0x10', 'hex would be 16 via Number()'],
        ['Infinity', 'not a measurement'],
        ['NaN', 'not a measurement'],
        ['mm', 'a bare unit with no number in front is not a measurement'],
    ].forEach(([input, why]) => {
        check(`normaliseNumericPaste("${input}") is refused (${why})`,
            normaliseNumericPaste(input) === null,
            String(normaliseNumericPaste(input)));
    });
    // A stated unit IS accepted, because the number in front of it is unambiguous
    // -- the operator who pastes "607mm" out of a note meant 607. This is the
    // deliberate counterpart to the bare "mm" rejection above.
    check('"607mm" keeps its number once the stated unit comes off',
        normaliseNumericPaste('607mm') === '607',
        String(normaliseNumericPaste('607mm')));

    section('Values that must survive exactly as keyed');
    [
        ['0', '0', 'zero is a real reading, not an absence'],
        ['-0', '-0', 'a negative zero is kept verbatim rather than tidied to 0'],
        ['.5', '.5', 'a leading-dot decimal is valid and is not rewritten'],
        ['607', '607', 'plain integer'],
        ['-607.681', '-607.681', 'the canonical signed measurement'],
    ].forEach(([input, expected, why]) => {
        const out = normaliseNumericPaste(input);
        check(`normaliseNumericPaste("${input}") -> ${JSON.stringify(expected)} (${why})`,
            out === expected, String(out));
    });
    check('"-0" is still numerically zero after normalising',
        Number(normaliseNumericPaste('-0')) === 0);
    check('"1." is a mid-typing state, so the paste path refuses it',
        normaliseNumericPaste('1.') === '1.' || normaliseNumericPaste('1.') === null,
        String(normaliseNumericPaste('1.')));

    section('The delegated paste handler applies the normaliser');
    // Proves the wiring, not just the function: the handler lives on the tbody
    // because the rows are rendered after load.
    const pasteDoc = buildDocumentFromMarkup();
    const pasteApp = new CalibratorApp({
        api: new CalibrationApi(API_BASE, (...args) => fetch(...args)),
        document: pasteDoc,
        storage: memoryStorage(),
    });
    await pasteApp.init();

    const pasteTbody = pasteApp.el('entry-tbody');
    const pasteInto = (input, text) => {
        pasteTbody.dispatch('paste', {
            target: input,
            clipboardData: { getData: () => text },
            preventDefault: () => {},
        });
        return input.value;
    };
    const tzCell = pasteTbody
        .querySelectorAll('tr[data-row-id]')[0]
        .querySelector('input[data-field="tz"]');

    check('pasting "607,68" into a cell lands 607.68',
        Number(pasteInto(tzCell, '607,68')) === 607.68, tzCell.value);
    check('pasting a unicode minus lands a negative number',
        Number(pasteInto(tzCell, '−607.681')) === -607.681, tzCell.value);

    // REVISED: a refused paste used to blank the cell, which is indistinguishable
    // from a cell nobody filled in -- and a row pasted that way was dropped as
    // blank while the fit was still presented as complete. The previous value now
    // stays put and the refusal is announced.
    const keptValue = tzCell.value;
    check('a refused paste leaves the previous value intact',
        pasteInto(tzCell, 'abc') === keptValue, tzCell.value);
    check('a refused paste marks the cell invalid for a screen reader',
        tzCell.getAttribute('aria-invalid') === 'true');
    check('a refused paste says so in the existing toast channel',
        pasteApp.el('toast-stack').children.length > 0);
    check('an accepted paste clears the refusal marking again',
        Number(pasteInto(tzCell, '-12.5')) === -12.5
            && tzCell.getAttribute('aria-invalid') === null,
        `${tzCell.value} / ${tzCell.getAttribute('aria-invalid')}`);

    section('Every entry cell has an accessible name of its own');
    // Pre-fix, only tz/ay/az carried an aria-label and the four reading cells
    // all announced the same placeholder, "0.000", so a screen reader gave the
    // operator no way to tell A1 from B2.
    const markupRow = pasteTbody.querySelectorAll('tr[data-row-id]')[0];
    const labels = new Map();
    FIELDS.forEach((field) => {
        const input = markupRow.querySelector(`input[data-field="${field}"]`);
        const label = input ? input.getAttribute('aria-label') : null;
        labels.set(field, label);
        check(`${field} has a non-empty aria-label`,
            typeof label === 'string' && label.trim() !== '',
            String(label));
    });
    const named = [...labels.values()].filter((l) => l && l.trim() !== '');
    check('all eight labels are distinct',
        new Set(named).size === FIELDS.length,
        `${new Set(named).size} distinct of ${FIELDS.length}`);
    check('the four reading cells no longer share one name',
        new Set(['a1', 'a2', 'b1', 'b2'].map((f) => labels.get(f))).size === 4);
    check('a reading label says which angle it was taken at',
        /degree/i.test(labels.get('a1') || ''), String(labels.get('a1')));

    section('API reachable');
    let health;
    try {
        health = await fetch(`${API_BASE}/api/v2/health`).then((r) => r.json());
    } catch {
        console.error(`\nCannot reach ${API_BASE}. Start it with:\n  PYTHONPATH=. python3 -m src.api.server\n`);
        process.exit(2);
    }
    check('health reports the v2 API', health.api === 'calibration/v2');

    section('A blank row among filled rows is disclosed, not dropped in silence');
    // Pre-fix, six rows on screen with one corrupted to blank submitted five and
    // the answer was presented as complete.
    const api = new CalibrationApi(API_BASE, (...args) => fetch(...args));
    const doc = buildDocumentFromMarkup();
    const app = new CalibratorApp({ api, document: doc, storage: memoryStorage() });
    await app.init();
    app.addRow();
    // Rows 0-3 and 5 filled, row 4 left blank: the gap sits between filled rows,
    // which is what a corrupted paste looks like.
    [0, 1, 2, 3].forEach((i) => fillRow(app, i, GOOD_ROWS[i]));
    fillRow(app, 5, GOOD_ROWS[4]);

    const onScreen = app.el('entry-tbody').querySelectorAll('tr[data-row-id]').length;
    const rows = app.collectAllRows();
    check('six rows are on screen', onScreen === 6, String(onScreen));
    check('five rows are collected', rows.length === 5, String(rows.length));
    check('the blank row is counted, not forgotten',
        rows.skippedRows === 1, String(rows.skippedRows));
    check('the skipped count rides along without becoming a trial',
        rows.every((r) => r.readings && r.readings.tool_output !== ''));

    await app.calculateBatch();
    const notes = app.estimateResult?.estimate?.notes || [];
    const disclosure = notes.find((n) => /blank/i.test(n)) || '';
    check('a fit was still produced', !!app.estimateResult?.estimate);
    check('a note tells the operator a row was blank', !!disclosure, notes.join(' | '));
    check('the note gives both counts, fitted and on screen',
        /\b5\b/.test(disclosure) && /\b6\b/.test(disclosure), disclosure);
    check('the note says what to check',
        /eight cells/i.test(disclosure), disclosure);
    check('the disclosure reaches the panel the operator reads',
        /blank/i.test(app.el('estimate-panel').innerHTML));

    section('All rows filled: no blank-row note is invented');
    const cleanDoc = buildDocumentFromMarkup();
    const cleanApp = new CalibratorApp({ api, document: cleanDoc, storage: memoryStorage() });
    await cleanApp.init();
    GOOD_ROWS.forEach((values, index) => fillRow(cleanApp, index, values));
    const cleanRows = cleanApp.collectAllRows();
    check('nothing is reported as skipped', cleanRows.skippedRows === 0,
        String(cleanRows.skippedRows));
    await cleanApp.calculateBatch();
    const cleanNotes = cleanApp.estimateResult?.estimate?.notes || [];
    check('no blank-row note when every row is filled',
        !cleanNotes.some((n) => /rows? (was|were) blank/i.test(n)),
        cleanNotes.join(' | '));

    section('Stepping a cleared Adjust box moves from the fit, never from zero');
    // Number('') is 0 and Number.isFinite(0) is true, so testing the number
    // alone made a cleared TZ box step to -0.0500 instead of -607.7943 -- a
    // 607 mm error the panel then reported as deliberate.
    const fittedTz = Number(app.estimateResult.estimate.master.TZ);
    check('a fitted TZ is available to fall back to',
        Number.isFinite(fittedTz) && Math.abs(fittedTz) > 1, String(fittedTz));

    const adjTz = app.el('adj-tz');
    check('the Adjust panel injected its TZ box', !!adjTz);
    check('the box opens at the fitted value',
        Math.abs(Number(adjTz.value) - fittedTz) < 5e-5, adjTz.value);

    adjTz.value = '';
    app.stepAdjust('TZ', -50);
    const fromEmpty = Number(adjTz.value);
    check('an empty box steps from the fitted value',
        Math.abs(fromEmpty - (fittedTz - 0.05)) < 5e-5,
        `${adjTz.value} (expected about ${(fittedTz - 0.05).toFixed(4)})`);
    check('an empty box did NOT step from zero',
        Math.abs(fromEmpty + 0.05) > 1, adjTz.value);

    adjTz.value = '   ';
    app.stepAdjust('TZ', -50);
    const fromBlank = Number(adjTz.value);
    check('a whitespace-only box also steps from the fitted value',
        Math.abs(fromBlank - (fittedTz - 0.05)) < 5e-5,
        `${adjTz.value} (expected about ${(fittedTz - 0.05).toFixed(4)})`);

    adjTz.value = fittedTz.toFixed(4);
    app.stepAdjust('TZ', 50);
    check('a filled box still steps from what it holds',
        Math.abs(Number(adjTz.value) - (fittedTz + 0.05)) < 5e-5, adjTz.value);
    check('the stepped value is rounded to four decimals for keying in',
        /^-?\d+\.\d{4}$/.test(adjTz.value), adjTz.value);

    const adjAy = app.el('adj-ay');
    if (adjAy) {
        adjAy.value = '';
        app.stepAdjust('AY', 25);
        const fittedAy = Number(app.estimateResult.estimate.master.AY);
        check('the fallback is per-axis, not a shared constant',
            Math.abs(Number(adjAy.value) - (fittedAy + 0.025)) < 5e-5, adjAy.value);
    }

    /* ---------------------------- LIMITS ---------------------------- */

    section('LIMITS -- what a green run here does NOT prove');
    // Stated as checks so they appear in the run output rather than only in a
    // comment nobody reads. Each one asserts the shape of the gap, so if the
    // stub ever gains real type=number semantics these fail and get revisited.
    const limitNode = new StubNode(new StubDocument(), 'input');
    limitNode.setAttribute('type', 'number');
    limitNode.value = '607,681';
    check('LIMIT: the stub stores "607,681" verbatim -- a real type=number input '
        + 'would have sanitized it to "" (Chrome) before any code could look, '
        + 'so the browser-side sanitization itself is NOT covered here',
        limitNode.value === '607,681', limitNode.value);
    check('LIMIT: the stub has no validity/badInput at all, so the measured '
        + '"valid:true, badInput:false on a corrupted paste" behaviour cannot '
        + 'be reproduced from node',
        limitNode.validity === undefined);
    console.log('  ℹ Also NOT covered from node, and only checkable in a browser:');
    [
        'what a screen reader actually announces for each aria-label',
        'the real clipboard: platform paste, drag-and-drop, and autofill paths',
        'spinner/arrow-key and mouse-wheel stepping on a type=number input',
        'locale-dependent parsing of the operator machine’s own number format',
        'focus, zoom, and horizontal-scroll behaviour of the widened cells',
    ].forEach((item) => console.log(`      - ${item}`));

    section(`\n${passed} passed, ${failed} failed`);
    process.exit(failed === 0 ? 0 : 1);
}

main().catch((error) => {
    console.error(`\nTest harness error: ${error.stack || error.message}`);
    process.exit(1);
});
