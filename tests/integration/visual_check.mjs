/**
 * Visual smoke check via the Chrome DevTools Protocol.
 *
 * The DOM-stub test (test_calibrator_ui.mjs) proves the data flow.  It cannot
 * prove the page actually renders: a broken stylesheet path, an ES module that
 * fails to parse, or a card that collapses to zero height would all pass there.
 * This script loads the page in a real headless browser, drives the form through
 * the UI, and captures screenshots plus every console error.
 *
 * Prerequisites:
 *   python3 -m src.api.server            (API on 5001)
 *   python3 -m http.server 8080          (from web/)
 *   brave/chrome --headless=new --remote-debugging-port=9333
 *
 * Usage: node tests/integration/visual_check.mjs
 * Screenshots land in .verify/ (git-ignored).
 */

import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = dirname(dirname(HERE));
const OUT_DIR = join(ROOT, '.verify');
const CDP_PORT = process.env.CDP_PORT || 9333;
const PAGE_URL = process.env.PAGE_URL || 'http://localhost:5001/';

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

/** Minimal CDP client over the raw WebSocket endpoint. */
class Cdp {
    constructor(wsUrl) {
        this.wsUrl = wsUrl;
        this.nextId = 1;
        this.pending = new Map();
        this.events = [];
    }

    async connect() {
        // Node 18+ ships a global WebSocket, so this needs no dependency.
        const Impl = globalThis.WebSocket;
        if (!Impl) {
            throw new Error('this Node build has no global WebSocket; use Node 18 or newer');
        }

        this.socket = new Impl(this.wsUrl);
        await new Promise((resolve, reject) => {
            this.socket.addEventListener('open', resolve, { once: true });
            this.socket.addEventListener('error', reject, { once: true });
        });

        this.socket.addEventListener('message', (event) => {
            const message = JSON.parse(event.data);
            if (message.id && this.pending.has(message.id)) {
                const { resolve, reject } = this.pending.get(message.id);
                this.pending.delete(message.id);
                if (message.error) reject(new Error(JSON.stringify(message.error)));
                else resolve(message.result);
            } else if (message.method) {
                this.events.push(message);
            }
        });
    }

    send(method, params = {}) {
        const id = this.nextId++;
        return new Promise((resolve, reject) => {
            this.pending.set(id, { resolve, reject });
            this.socket.send(JSON.stringify({ id, method, params }));
            setTimeout(() => {
                if (this.pending.has(id)) {
                    this.pending.delete(id);
                    reject(new Error(`${method} timed out`));
                }
            }, 30000);
        });
    }

    /** Evaluate an expression in the page and return its value. */
    async evaluate(expression) {
        const result = await this.send('Runtime.evaluate', {
            expression,
            returnByValue: true,
            awaitPromise: true,
        });
        if (result.exceptionDetails) {
            throw new Error(
                result.exceptionDetails.exception?.description ||
                    JSON.stringify(result.exceptionDetails)
            );
        }
        return result.result.value;
    }

    async screenshot(name, fullPage = false) {
        const params = fullPage ? { captureBeyondViewport: true } : {};
        const { data } = await this.send('Page.captureScreenshot', {
            format: 'png',
            ...params,
        });
        const path = join(OUT_DIR, name);
        writeFileSync(path, Buffer.from(data, 'base64'));
        return path;
    }

    consoleErrors() {
        return this.events
            .filter((e) => e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error')
            .map((e) => e.params.args.map((a) => a.value || a.description).join(' '));
    }

    pageErrors() {
        return this.events
            .filter((e) => e.method === 'Runtime.exceptionThrown')
            .map((e) => e.params.exceptionDetails.exception?.description || 'exception');
    }
}

async function main() {
    mkdirSync(OUT_DIR, { recursive: true });

    const targets = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`).then((r) => r.json());
    let target = targets.find((t) => t.type === 'page');
    if (!target) {
        target = await fetch(`http://127.0.0.1:${CDP_PORT}/json/new?about:blank`, {
            method: 'PUT',
        }).then((r) => r.json());
    }

    const cdp = new Cdp(target.webSocketDebuggerUrl);
    await cdp.connect();
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
        width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false,
    });

    console.log('\nPage loads');
    // Start from a clean slate: the app reopens the last run from localStorage,
    // which would otherwise make this check depend on previous runs.
    await cdp.send('Page.navigate', { url: PAGE_URL });
    await new Promise((resolve) => setTimeout(resolve, 1500));
    await cdp.evaluate('localStorage.clear()');
    await cdp.send('Page.navigate', { url: PAGE_URL });
    await new Promise((resolve) => setTimeout(resolve, 3000));

    const title = await cdp.evaluate('document.title');
    check('title rendered', title === 'Rotary Centerline Calibrator', title);

    const errors = [...cdp.consoleErrors(), ...cdp.pageErrors()].filter(
        (message) => !/favicon/i.test(message)
    );
    check('no console or page errors', errors.length === 0, errors.join(' | '));

    const modulesLoaded = await cdp.evaluate('typeof window.calibratorApp === "object"');
    check('ES modules executed (app instance exists)', modulesLoaded === true);

    console.log('\nStyling applied');
    const styling = await cdp.evaluate(`(() => {
        const body = getComputedStyle(document.body);
        const bezel = document.querySelector('.bezel');
        const bezelStyle = bezel ? getComputedStyle(bezel) : null;
        const field = document.querySelector('#entry-tbody input[data-field="tz"]');
        return {
            background: body.backgroundColor,
            bezelRadius: bezelStyle ? bezelStyle.borderRadius : null,
            bezelBlur: bezelStyle ? bezelStyle.backdropFilter : null,
            fieldMono: field ? getComputedStyle(field).fontFamily : null,
            heroHeight: document.querySelector('h1').getBoundingClientRect().height,
            cardCount: document.querySelectorAll('.bezel').length,
        };
    })()`);
    check('near-black ground applied', styling.background === 'rgb(5, 5, 5)', styling.background);
    check('bezel cards have the 2rem radius', styling.bezelRadius === '32px', styling.bezelRadius);
    check('glass blur applied', /blur/.test(styling.bezelBlur || ''), styling.bezelBlur);
    // The headline must render, but the compact header deliberately keeps it small:
    // a single line of text-3xl/md:text-5xl, not the old full-viewport hero.
    check('headline renders and stays compact', styling.heroHeight > 24 && styling.heroHeight < 90, String(styling.heroHeight));
    check('every section card rendered', styling.cardCount >= 4, String(styling.cardCount));

    console.log('\nEntry table renders five rows of eight fields');
    const table = await cdp.evaluate(`(() => {
        const rows = [...document.querySelectorAll('#entry-tbody tr[data-row-id]')];
        const fields = ['tz','ay','az','r','a1','a2','b1','b2'];
        const firstRow = rows[0];
        const boxes = rows.length
            ? [...firstRow.querySelectorAll('input')].map(el => {
                const r = el.getBoundingClientRect();
                return { field: el.dataset.field, w: Math.round(r.width), h: Math.round(r.height) };
              })
            : [];
        const headers = [...document.querySelectorAll('#entry-table thead th')]
            .map(th => th.textContent.replace(/\\s+/g, ' ').trim());
        return {
            rowCount: rows.length,
            inputCount: boxes.length,
            missing: fields.filter(f => !boxes.some(b => b.field === f)),
            tiny: boxes.filter(b => b.h < 28 || b.w < 40).map(b => b.field),
            headers,
        };
    })()`);
    check('five rows on load', table.rowCount === 5, String(table.rowCount));
    check('eight inputs per row', table.inputCount === 8, String(table.inputCount));
    check('no field missing', table.missing.length === 0, table.missing.join(','));
    check('every cell is large enough to hit', table.tiny.length === 0, table.tiny.join(','));
    check('headers name the master data parameters',
        table.headers.some(h => /TZ/.test(h)) && table.headers.some(h => /AY/.test(h)) &&
        table.headers.some(h => /AZ/.test(h)),
        table.headers.join(' | '));
    check('headers name the tool input and four outputs',
        table.headers.some(h => /^R/.test(h)) && ['A1','A2','B1','B2'].every(
            n => table.headers.some(h => h.startsWith(n))),
        table.headers.join(' | '));

    console.log('\nThe page is compact: the table is reachable without scrolling');
    // The whole point of the collapsed layout. A full-viewport hero pushed the
    // data entry table below the fold and cost a scroll on every visit.
    const density = await cdp.evaluate(`(() => {
        const table = document.getElementById('entry-table').getBoundingClientRect();
        return {
            pageHeight: Math.round(document.documentElement.scrollHeight),
            viewport: window.innerHeight,
            screens: document.documentElement.scrollHeight / window.innerHeight,
            tableTop: Math.round(table.top + window.scrollY),
            tableInView: table.top < window.innerHeight,
            collapsed: document.querySelectorAll('details:not([open])').length,
            rowsVisible: [...document.querySelectorAll('#entry-tbody tr[data-row-id]')]
                .filter(r => r.getBoundingClientRect().top < window.innerHeight).length,
        };
    })()`);
    check('entry table is above the fold', density.tableInView === true,
        `table starts at ${density.tableTop}px`);
    check('all five rows are reachable without scrolling', density.rowsVisible === 5,
        `${density.rowsVisible} of 5 in view`);
    check('page is under three viewports tall', density.screens < 3,
        `${density.screens.toFixed(2)} screens`);
    // Locks, toolkit, reference and the optional run section: everything that is
    // not the data table starts as a single line. Charts are the exception --
    // they open on their own once there is a fit to look at.
    check('every secondary section starts collapsed', density.collapsed === 4,
        String(density.collapsed));

    console.log('\nCollapsed sections expand and collapse');
    const toggle = await cdp.evaluate(`(async () => {
        const details = document.getElementById('procedure-details');
        const summary = details.querySelector('summary');
        const closedHeight = details.getBoundingClientRect().height;
        summary.click();
        await new Promise(r => setTimeout(r, 250));
        const openHeight = details.getBoundingClientRect().height;
        const openLabel = details.open;
        summary.click();
        await new Promise(r => setTimeout(r, 250));
        return {
            closedHeight: Math.round(closedHeight),
            openHeight: Math.round(openHeight),
            openedOnClick: openLabel,
            closedAgain: !details.open,
            summaryHasNoMarker: getComputedStyle(summary).listStyleType === 'none',
        };
    })()`);
    check('collapsed summary is a single compact line', toggle.closedHeight < 90,
        `${toggle.closedHeight}px`);
    check('clicking the summary expands it', toggle.openedOnClick === true);
    check('expanding reveals real content', toggle.openHeight > toggle.closedHeight * 3,
        `${toggle.closedHeight}px -> ${toggle.openHeight}px`);
    check('clicking again collapses it', toggle.closedAgain === true);
    check('default disclosure triangle is suppressed', toggle.summaryHasNoMarker === true);

    console.log('\nLayout is sane');
    const layout = await cdp.evaluate(`(() => {
        const visible = (el) => {
            let node = el;
            while (node && node.nodeType === 1) {
                if (getComputedStyle(node).display === 'none') return false;
                node = node.parentElement;
            }
            return true;
        };
        const inputs = [...document.querySelectorAll('input')].filter(visible);
        const labels = [...document.querySelectorAll('label')].filter(l => l.htmlFor);
        const labelled = labels.filter(l => document.getElementById(l.htmlFor));
        return {
            overflow: document.documentElement.scrollWidth > window.innerWidth + 2,
            inputCount: inputs.length,
            labelCount: labels.length,
            labelledCount: labelled.length,
        };
    })()`);
    check('no horizontal overflow', layout.overflow === false);
    check('every label points at a real field',
        layout.labelCount === layout.labelledCount,
        `${layout.labelledCount}/${layout.labelCount}`);
    check('at least 24 entry cells present', layout.inputCount >= 24, String(layout.inputCount));

    await cdp.screenshot('01-hero.png');

    console.log('\nAPI status indicator');
    const apiDot = await cdp.evaluate('document.getElementById("api-dot").className');
    check('API shown as reachable (green)', /emerald/.test(apiDot), apiDot);
    const bannerHidden = await cdp.evaluate(
        'document.getElementById("api-banner").classList.contains("hidden")'
    );
    check('offline banner hidden while API is up', bannerHidden === true);

    /** Fill entry row `index` (0-based) with eight values. */
    const fillRow = async (index, values) => {
        await cdp.evaluate(`(() => {
            const row = document.querySelectorAll('#entry-tbody tr[data-row-id]')[${index}];
            if (!row) throw new Error('no row ${index}');
            const v = ${JSON.stringify(values)};
            Object.entries(v).forEach(([field, value]) => {
                const input = row.querySelector('input[data-field="' + field + '"]');
                if (input) input.value = String(value);
            });
        })()`);
    };

    const calculate = async () => {
        await cdp.evaluate(`document.getElementById('btn-calculate').click()`);
        await new Promise((resolve) => setTimeout(resolve, 1400));
    };

    console.log('\nOne row short is refused with a readable message');
    await fillRow(0, { tz: 607.681, ay: 280.405, az: 407.518, r: 127.005, a1: 0, a2: 0.150, b1: 0.130, b2: 0.000 });
    await fillRow(1, { tz: 607.681, ay: 280.405, az: 407.668, r: 127.005, a1: 0, a2: 0.152, b1: 0.130, b2: 0.002 });
    await fillRow(2, { tz: 607.681, ay: 280.390, az: 407.668, r: 127.005, a1: 0, a2: 0.148, b1: 0.131, b2: 0.001 });
    await fillRow(3, { tz: 607.681, ay: 280.390, az: 407.688, r: 127.005, a1: 0, a2: 0.151, b1: 0.129, b2: 0.002 });
    await calculate();
    const refused = await cdp.evaluate(`(() => {
        const errors = document.getElementById('form-errors');
        return {
            visible: !errors.classList.contains('hidden'),
            height: errors.getBoundingClientRect().height,
            text: errors.textContent.trim(),
            estimateHidden: document.getElementById('estimate-section').classList.contains('hidden'),
        };
    })()`);
    check('error block visible', refused.visible === true);
    check('error block has height', refused.height > 20, String(refused.height));
    check('message counts what is still missing', /4 of 5/.test(refused.text), refused.text.slice(0, 180));
    check('no answer shown yet', refused.estimateHidden === true);

    console.log('\nFive rows produce the fitted master data');
    await fillRow(4, { tz: 607.681, ay: 280.400, az: 407.668, r: 127.005, a1: 0, a2: 0.149, b1: 0.130, b2: 0.001 });
    await calculate();
    const answer = await cdp.evaluate(`(() => {
        const section = document.getElementById('estimate-section');
        const panel = document.getElementById('estimate-panel');
        const text = panel.textContent;
        const values = [...panel.querySelectorAll('.mono')].map(n => n.textContent.trim());
        return {
            visible: !section.classList.contains('hidden'),
            height: panel.getBoundingClientRect().height,
            hasTZ: text.includes('TZ'),
            hasAY: text.includes('AY'),
            hasAZ: text.includes('AZ'),
            hasStdErr: /Standard error/.test(text),
            hasInterval: /95% interval/.test(text),
            hasMethod: /least squares/.test(text),
            hasModes: /Differential/.test(text),
            numericCount: values.filter(v => /^[-+]?\\d+\\.\\d+$/.test(v)).length,
        };
    })()`);
    check('answer section revealed', answer.visible === true);
    check('answer panel has real height', answer.height > 400, String(answer.height));
    check('TZ shown', answer.hasTZ === true);
    check('AY shown', answer.hasAY === true);
    check('AZ shown', answer.hasAZ === true);
    check('standard error shown', answer.hasStdErr === true);
    check('95% interval shown', answer.hasInterval === true);
    check('mode decomposition shown per case', answer.hasModes === true);
    check('method disclosed on the page', answer.hasMethod === true);
    check('numbers actually rendered', answer.numericCount >= 9, String(answer.numericCount));

    await cdp.evaluate(`document.getElementById('estimate-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    await cdp.screenshot('02-fitted-master-data.png');

    console.log('\nValidation section renders the trust evidence');
    const trust = await cdp.evaluate(`(() => {
        const section = document.getElementById('validation-section');
        const verdict = document.getElementById('verdict-panel');
        const stats = document.getElementById('statistics-panel');
        const charts = document.getElementById('validation-charts');
        const text = (verdict.textContent + ' ' + stats.textContent).replace(/\\s+/g, ' ');
        return {
            visible: !section.classList.contains('hidden'),
            verdictHeight: Math.round(verdict.getBoundingClientRect().height),
            statsHeight: Math.round(stats.getBoundingClientRect().height),
            checkRows: verdict.querySelectorAll('[class*="border-white/5"]').length,
            hasGrade: /trustworthy|provisional/.test(text),
            hasChiSquare: /chi-square/i.test(text),
            hasRepeatability: /repeatability/i.test(text),
            hasHeldOut: /held-out/i.test(text),
            hasPrediction: /next round/i.test(text),
            chartCount: charts.querySelectorAll('svg').length,
            chartsSized: [...charts.querySelectorAll('svg')].every(s => {
                const r = s.getBoundingClientRect();
                return r.width > 100 && r.height > 60;
            }),
            drawnShapes: [...charts.querySelectorAll('svg')].reduce(
                (t, s) => t + s.querySelectorAll('circle,rect,line,path').length, 0),
            hasNaN: /NaN/.test(verdict.innerHTML + stats.innerHTML + charts.innerHTML),
        };
    })()`);
    check('validation section revealed', trust.visible === true);
    check('verdict panel has real height', trust.verdictHeight > 200,
        String(trust.verdictHeight));
    check('statistics panel has real height', trust.statsHeight > 150,
        String(trust.statsHeight));
    check('the verdict states a grade', trust.hasGrade === true);
    check('reduced chi-square is explained', trust.hasChiSquare === true);
    check('repeatability is separated from reproducibility',
        trust.hasRepeatability === true);
    check('cross-validation is shown', trust.hasHeldOut === true);
    check('the next-round prediction is shown', trust.hasPrediction === true);
    check('both validation charts drawn', trust.chartCount === 2,
        String(trust.chartCount));
    check('validation charts have real size', trust.chartsSized === true);
    check('validation charts drew geometry', trust.drawnShapes > 20,
        String(trust.drawnShapes));
    check('no NaN in the validation markup', trust.hasNaN === false);

    await cdp.evaluate(`document.getElementById('validation-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 900));
    await cdp.screenshot('11-validation.png');

    console.log('\nSigns read back: the card is on the page for a clean set');
    const signOk = await cdp.evaluate(`(() => {
        const panel = document.getElementById('sign-panel');
        const text = panel.textContent.replace(/\\s+/g, ' ');
        return {
            present: panel !== null,
            height: Math.round(panel.getBoundingClientRect().height),
            consistent: /consistent/i.test(text),
            perAxis: ['TZ', 'AY', 'AZ'].every((name) => text.includes(name)),
            hasNaN: /NaN/.test(panel.innerHTML),
        };
    })()`);
    check('sign panel rendered', signOk.present === true);
    check('sign panel has real height', signOk.height > 100, String(signOk.height));
    check('a clean set is reported consistent', signOk.consistent === true);
    check('the sign is shown for every axis', signOk.perAxis === true);
    check('no NaN in the sign markup', signOk.hasNaN === false);

    console.log('\nSigned entry: the notebook values, negative, keyed through the real DOM');
    const NEG = [
        { tz: -607.681, ay: 280.405, az: -407.518, r: 127.005, a1: 0, a2: 0.150, b1: 0.130, b2: 0.000 },
        { tz: -607.681, ay: 280.405, az: -407.528, r: 127.005, a1: 0, a2: 0.152, b1: 0.130, b2: 0.002 },
        { tz: -607.681, ay: 280.390, az: -407.538, r: 127.005, a1: 0, a2: 0.148, b1: 0.131, b2: 0.001 },
        { tz: -607.681, ay: 280.390, az: -407.548, r: 127.005, a1: 0, a2: 0.151, b1: 0.129, b2: 0.002 },
        { tz: -607.681, ay: 280.400, az: -407.558, r: 127.005, a1: 0, a2: 0.149, b1: 0.130, b2: 0.001 },
    ];
    for (let index = 0; index < NEG.length; index += 1) {
        await fillRow(index, NEG[index]);
    }
    // A number input silently rejects text it cannot parse, so confirm the minus
    // is really in the field before trusting what comes back.
    const kept = await cdp.evaluate(`(() => {
        const rows = [...document.querySelectorAll('#entry-tbody tr[data-row-id]')];
        return rows.slice(0, 5).map((row) => ({
            tz: row.querySelector('input[data-field="tz"]').value,
            az: row.querySelector('input[data-field="az"]').value,
        }));
    })()`);
    check('the minus sign stays in the TZ field',
        kept.every((row) => row.tz.startsWith('-')), JSON.stringify(kept[0]));
    check('the minus sign stays in the AZ field',
        kept.every((row) => row.az.startsWith('-')), JSON.stringify(kept[0]));

    await calculate();
    const negAnswer = await cdp.evaluate(`(() => {
        const panel = document.getElementById('estimate-panel');
        const signs = document.getElementById('sign-panel');
        const text = panel.textContent.replace(/\\s+/g, ' ');
        return {
            negativeTZ: /-607\\.\\d+/.test(text),
            negativeAZ: /-407\\.\\d+/.test(text),
            signsText: signs.textContent.replace(/\\s+/g, ' '),
            hasNaN: /NaN/.test(panel.innerHTML + signs.innerHTML),
        };
    })()`);
    check('the answer prints a negative TZ', negAnswer.negativeTZ === true);
    check('the answer prints a negative AZ', negAnswer.negativeAZ === true);
    check('the sign card reports both axes negative',
        /negative/i.test(negAnswer.signsText), negAnswer.signsText.slice(0, 140));
    check('no NaN on the signed answer', negAnswer.hasNaN === false);

    await cdp.evaluate(`document.getElementById('estimate-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 700));
    await cdp.screenshot('14-signed-negative-answer.png');

    console.log('\nA dropped minus sign is called out instead of blaming the machine');
    await fillRow(0, { ...NEG[0], az: 407.518 });
    await calculate();
    const flip = await cdp.evaluate(`(() => {
        const signs = document.getElementById('sign-panel');
        const verdict = document.getElementById('verdict-panel');
        return {
            warned: /sign disagreement/i.test(signs.textContent),
            namesRow: /test case 1/i.test(signs.textContent),
            headline: verdict.textContent.replace(/\\s+/g, ' ').slice(0, 200),
            alertRole: signs.innerHTML.includes('role="alert"'),
            height: Math.round(signs.getBoundingClientRect().height),
        };
    })()`);
    check('the sign card warns', flip.warned === true);
    check('the offending row is named on screen', flip.namesRow === true);
    check('the verdict headline leads with the sign',
        /sign/i.test(flip.headline), flip.headline);
    check('the warning is announced to assistive tech', flip.alertRole === true);
    check('the warning has real height', flip.height > 150, String(flip.height));

    await cdp.evaluate(`document.getElementById('sign-panel').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 700));
    await cdp.screenshot('15-sign-disagreement.png');

    // Put the whole set back the way it was -- positive, unbroken -- so every
    // section that follows keeps testing what it was written to test.
    const POSITIVE_ROWS = [
        { tz: 607.681, ay: 280.405, az: 407.518, r: 127.005, a1: 0, a2: 0.150, b1: 0.130, b2: 0.000 },
        { tz: 607.681, ay: 280.405, az: 407.668, r: 127.005, a1: 0, a2: 0.152, b1: 0.130, b2: 0.002 },
        { tz: 607.681, ay: 280.390, az: 407.668, r: 127.005, a1: 0, a2: 0.148, b1: 0.131, b2: 0.001 },
        { tz: 607.681, ay: 280.390, az: 407.688, r: 127.005, a1: 0, a2: 0.151, b1: 0.129, b2: 0.002 },
        { tz: 607.681, ay: 280.400, az: 407.668, r: 127.005, a1: 0, a2: 0.149, b1: 0.130, b2: 0.001 },
    ];
    for (let index = 0; index < POSITIVE_ROWS.length; index += 1) {
        await fillRow(index, POSITIVE_ROWS[index]);
    }
    await calculate();
    const restored = await cdp.evaluate(`(() => {
        const text = document.getElementById('estimate-panel').textContent;
        // A positive value prints without a sign: a leading "+" cannot be pasted
        // into a number input, so it is deliberately not shown.
        return /[^-]607\\.\\d+/.test(text) && !/-607\\.\\d+/.test(text);
    })()`);
    check('the positive data set is restored for the sections that follow',
        restored === true);

    console.log('\nAdjust module re-checks a nudged value against every round');
    const adjustInitial = await cdp.evaluate(`(() => {
        const section = document.getElementById('adjust-section');
        const panel = document.getElementById('adjust-panel');
        const result = document.getElementById('adjust-result');
        return {
            visible: !section.classList.contains('hidden'),
            open: document.getElementById('adjust-details').open,
            boxes: ['adj-tz','adj-ay','adj-az'].map(id => document.getElementById(id)?.value),
            stepButtons: panel.querySelectorAll('[data-adjust-step]').length,
            resultHeight: Math.round(result.getBoundingClientRect().height),
            status: document.getElementById('adjust-status').textContent.trim(),
            rows: result.querySelectorAll('tbody tr').length,
        };
    })()`);
    check('adjust section revealed', adjustInitial.visible === true);
    check('adjust starts expanded', adjustInitial.open === true);
    check('three value boxes carry the fitted values',
        adjustInitial.boxes.every(v => /^\d+\.\d{4}$/.test(v || '')),
        JSON.stringify(adjustInitial.boxes));
    check('step buttons rendered for every axis', adjustInitial.stepButtons === 18,
        String(adjustInitial.stepButtons));
    check('the fitted candidate was scored on open', adjustInitial.resultHeight > 200,
        String(adjustInitial.resultHeight));
    check('status starts at the fitted values',
        /at the fitted values/.test(adjustInitial.status), adjustInitial.status);
    check('one row per test case in the prediction table', adjustInitial.rows >= 5,
        String(adjustInitial.rows));

    // Stepping must move the number AND change the scored miss. A panel that
    // renders but does not recompute is the failure mode worth catching.
    const adjustStepped = await cdp.evaluate(`(async () => {
        const readMiss = () => {
            const match = /Average miss\\s*([\\d.]+)/.exec(
                document.getElementById('adjust-result').textContent.replace(/\\s+/g, ' ')
            );
            return match ? Number(match[1]) : null;
        };
        const before = readMiss();
        const beforeValue = document.getElementById('adj-tz').value;
        document.querySelector('[data-adjust-step="TZ"][data-step="50"]').click();
        await new Promise(r => setTimeout(r, 1400));
        return {
            before,
            after: readMiss(),
            beforeValue,
            afterValue: document.getElementById('adj-tz').value,
            status: document.getElementById('adjust-status').textContent.trim(),
            delta: document.querySelector('[data-adjust-delta="TZ"]').textContent.trim(),
        };
    })()`);
    check('stepping moved the value by 50 microns',
        Math.abs(Number(adjustStepped.afterValue) - Number(adjustStepped.beforeValue) - 0.05) < 1e-9,
        `${adjustStepped.beforeValue} -> ${adjustStepped.afterValue}`);
    check('the delta readout shows the move',
        /\+50\.0/.test(adjustStepped.delta), adjustStepped.delta);
    check('the status line notices the move',
        /moved from the fit/.test(adjustStepped.status), adjustStepped.status);
    check('the scored miss actually recomputed',
        adjustStepped.after !== null && adjustStepped.after > adjustStepped.before,
        `${adjustStepped.before} -> ${adjustStepped.after}`);

    await cdp.evaluate(`document.getElementById('adjust-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 900));
    await cdp.screenshot('12-adjust.png');

    const adjustReset = await cdp.evaluate(`(async () => {
        document.getElementById('btn-adjust-reset').click();
        await new Promise(r => setTimeout(r, 1400));
        return {
            value: document.getElementById('adj-tz').value,
            status: document.getElementById('adjust-status').textContent.trim(),
        };
    })()`);
    check('reset returns to the fitted value',
        adjustReset.value === adjustStepped.beforeValue,
        `${adjustReset.value} vs ${adjustStepped.beforeValue}`);
    check('reset clears the moved status',
        /at the fitted values/.test(adjustReset.status), adjustReset.status);

    console.log('\nCharts draw after the fit');
    // The charts are hand-built SVG. A NaN in a coordinate silently blanks a path
    // rather than throwing, so these checks measure the rendered geometry rather
    // than trusting that the markup was produced.
    const charts = await cdp.evaluate(`(() => {
        const section = document.getElementById('analysis-section');
        const panel = document.getElementById('charts-panel');
        const svgs = [...panel.querySelectorAll('svg')];
        const ids = ['chart-parameter-bars','chart-residuals','chart-run','chart-modes','chart-qq'];
        return {
            visible: !section.classList.contains('hidden'),
            open: document.getElementById('analysis-details').open,
            svgCount: svgs.length,
            missing: ids.filter(id => !document.getElementById(id)),
            zeroSized: svgs.filter(s => {
                const r = s.getBoundingClientRect();
                return r.width < 100 || r.height < 60;
            }).length,
            drawnShapes: svgs.reduce(
                (total, s) => total + s.querySelectorAll('circle,rect,line,path').length, 0),
            labelledText: svgs.reduce((total, s) => total + s.querySelectorAll('text').length, 0),
            hasNaN: /NaN/.test(panel.innerHTML),
            externalScripts: [...document.querySelectorAll('script[src]')]
                .map(s => s.src).filter(src => !/tailwindcss/.test(src)).length,
        };
    })()`);
    check('analysis section revealed', charts.visible === true);
    check('charts start expanded after a fit', charts.open === true);
    check('all five charts present', charts.missing.length === 0, charts.missing.join(','));
    check('every chart has real size on screen', charts.zeroSized === 0, String(charts.zeroSized));
    check('charts actually drew geometry', charts.drawnShapes > 60, String(charts.drawnShapes));
    check('charts carry axis labels', charts.labelledText > 20, String(charts.labelledText));
    check('no NaN leaked into a coordinate', charts.hasNaN === false);
    check('no charting library was loaded', charts.externalScripts === 0,
        String(charts.externalScripts));

    await cdp.evaluate(`document.getElementById('analysis-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 900));
    await cdp.screenshot('07-charts.png');

    console.log('\nGeometry lock: a value box is dead until the axis is locked');
    const lockUi = await cdp.evaluate(`(() => {
        const details = document.getElementById('lock-details');
        return {
            collapsed: !details.open,
            valueDisabled: document.getElementById('lock-tz-value').disabled,
            status: document.getElementById('lock-status').textContent.trim(),
            toolDisabled: document.getElementById('lock-tool-value').disabled,
        };
    })()`);
    check('lock section starts collapsed', lockUi.collapsed === true);
    check('lock value box starts disabled', lockUi.valueDisabled === true);
    check('tool nominal starts disabled', lockUi.toolDisabled === true);
    check('status says nothing is locked', /nothing locked/.test(lockUi.status), lockUi.status);

    const lockFlow = await cdp.evaluate(`(async () => {
        document.getElementById('lock-details').open = true;
        const toggle = document.getElementById('lock-tz-on');
        toggle.click();
        await new Promise(r => setTimeout(r, 150));
        const afterTick = {
            enabled: !document.getElementById('lock-tz-value').disabled,
            status: document.getElementById('lock-status').textContent.trim(),
            checkboxColour: getComputedStyle(toggle).backgroundColor,
        };
        const box = document.getElementById('lock-tz-value');
        box.value = '607.9000';
        box.dispatchEvent(new Event('input', { bubbles: true }));
        await new Promise(r => setTimeout(r, 150));
        return { afterTick, held: document.getElementById('lock-status').textContent.trim() };
    })()`);
    check('ticking enables the value box', lockFlow.afterTick.enabled === true);
    check('an empty ticked lock is called out as still free',
        /still free/.test(lockFlow.afterTick.status), lockFlow.afterTick.status);
    // A ticked lock must be obviously ticked: the purple fill is the only signal
    // that an axis is being overridden rather than measured.
    // Purple-dominant is the assertion, not an exact triplet: the browser
    // composites the fill against the panel, so the channel values land a unit
    // off and carry an alpha. Pinning the literal made a correct style fail.
    check('the lock checkbox is visibly checked',
        (() => {
            const [r, g, b] = (lockFlow.afterTick.checkboxColour.match(/[\d.]+/g) || []).map(Number);
            return b > 200 && r > 120 && g < 140;
        })(),
        lockFlow.afterTick.checkboxColour);
    check('status names the held value', /TZ 607\.9000/.test(lockFlow.held), lockFlow.held);

    await calculate();
    const locked = await cdp.evaluate(`(() => {
        const section = document.getElementById('lock-section');
        const panel = document.getElementById('lock-panel');
        const text = panel.textContent.replace(/\\s+/g, ' ');
        const estimatePanel = document.getElementById('estimate-panel').textContent;
        return {
            visible: !section.classList.contains('hidden'),
            height: panel.getBoundingClientRect().height,
            saysLocked: /TZ locked/.test(text),
            showsHeldValue: /607\\.9000/.test(text),
            showsFreeEstimate: /Readings alone say/.test(text),
            saysDisagree: /disagree/i.test(text),
            estimateShowsLocked: /607\\.9000/.test(estimatePanel),
            lockedChartMark: document.querySelectorAll('#chart-parameter-bars path').length,
        };
    })()`);
    check('lock section revealed after a locked fit', locked.visible === true);
    check('lock panel has real height', locked.height > 120, String(locked.height));
    check('the held axis is named', locked.saysLocked === true);
    check('the held value is shown', locked.showsHeldValue === true);
    check('what the readings say is shown next to it', locked.showsFreeEstimate === true);
    check('a wrong lock is reported as a disagreement', locked.saysDisagree === true,
        'expected the 607.9 lock to be rejected by the data');
    check('the answer panel reports the held value', locked.estimateShowsLocked === true);
    check('the locked axis is drawn as a pin', locked.lockedChartMark > 0,
        String(locked.lockedChartMark));

    await cdp.evaluate(`document.getElementById('lock-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    await cdp.screenshot('08-lock-disagreement.png');

    console.log('\nA correct lock is confirmed instead of flagged');
    // Lock at whatever the readings themselves say, read off the panel rather
    // than hardcoded: these rows do not fit to the value that was loaded in the
    // control, which is the entire reason the tool exists.
    const agreed = await cdp.evaluate(`(async () => {
        // The sign has to be part of the capture: master data is signed, and a
        // regex that only matched digits would silently lock at the absolute value.
        const free = /Readings alone say ([-+]?[\\d.]+)/.exec(
            document.getElementById('lock-panel').textContent.replace(/\\s+/g, ' ')
        );
        if (!free) return { agrees: false, text: 'could not read the free estimate' };
        const box = document.getElementById('lock-tz-value');
        box.value = free[1];
        box.dispatchEvent(new Event('input', { bubbles: true }));
        document.getElementById('btn-calculate').click();
        await new Promise(r => setTimeout(r, 1600));
        const text = document.getElementById('lock-panel').textContent.replace(/\\s+/g, ' ');
        return { agrees: /data agree/.test(text), lockedAt: free[1], text: text.slice(0, 200) };
    })()`);
    check('a lock the data support is confirmed', agreed.agrees === true,
        `locked at ${agreed.lockedAt}: ${agreed.text}`);

    console.log('\nTool geometry lock names the round whose tool moved');
    const tool = await cdp.evaluate(`(async () => {
        // Untick the axis lock so this measures the tool check on its own.
        document.getElementById('lock-tz-on').click();
        const toggle = document.getElementById('lock-tool-on');
        toggle.click();
        document.getElementById('lock-tool-value').value = '127.0050';
        document.getElementById('lock-tool-tolerance').value = '0.0050';
        // Round 3 was measured with a different tool.
        const row = document.querySelectorAll('#entry-tbody tr[data-row-id]')[2];
        row.querySelector('input[data-field="r"]').value = '127.0450';
        document.getElementById('btn-calculate').click();
        await new Promise(r => setTimeout(r, 1600));
        const panel = document.getElementById('tool-panel');
        const text = panel.textContent.replace(/\\s+/g, ' ');
        return {
            height: panel.getBoundingClientRect().height,
            namesRound: /#3/.test(text),
            flagsIt: /off nominal|outside the band/i.test(text),
            explainsAliasing: /cannot be separated/.test(text),
            rowCount: panel.querySelectorAll('tbody tr').length,
        };
    })()`);
    check('tool panel rendered', tool.height > 100, String(tool.height));
    check('the drifted round is named', tool.namesRound === true);
    check('it is flagged as off nominal', tool.flagsIt === true);
    check('the aliasing with TZ is explained', tool.explainsAliasing === true);
    check('one row per test case in the tool table', tool.rowCount >= 5, String(tool.rowCount));

    await cdp.evaluate(`document.getElementById('lock-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    await cdp.screenshot('09-tool-geometry.png');

    console.log('\nMeasurement toolkit computes live');
    const toolkit = await cdp.evaluate(`(async () => {
        const details = document.getElementById('toolkit-details');
        const startedCollapsed = !details.open;
        details.open = true;
        await new Promise(r => setTimeout(r, 200));

        const set = (id, value) => {
            const node = document.getElementById(id);
            node.value = value;
            node.dispatchEvent(new Event('input', { bubbles: true }));
        };
        set('tk-unit-value', '0.0120');
        set('tk-tir', '0.0240');
        set('tk-rep-a', '0');
        set('tk-rep-b', '0.0040');
        // 12 microns out against a 20 micron band: passes with 8 microns left.
        set('tk-tol-measured', '407.5120');
        set('tk-tol-nominal', '407.5000');
        set('tk-tol-limit', '0.0200');
        set('tk-unc-1', '0.0030');
        set('tk-unc-2', '0.0040');
        await new Promise(r => setTimeout(r, 250));

        const read = (id) => document.getElementById(id).textContent.replace(/\\s+/g, ' ').trim();
        return {
            startedCollapsed,
            units: read('tk-unit-out'),
            tir: read('tk-tir-out'),
            repeatability: read('tk-rep-out'),
            tolerance: read('tk-tol-out'),
            uncertainty: read('tk-unc-out'),
            panelHeight: document.getElementById('toolkit-panel').getBoundingClientRect().height,
        };
    })()`);
    check('toolkit starts collapsed', toolkit.startedCollapsed === true);
    check('toolkit panel has real height', toolkit.panelHeight > 200, String(toolkit.panelHeight));
    check('0.012 mm is shown as 12 microns', /12\.00/.test(toolkit.units), toolkit.units);
    check('a 0.024 sweep halves to a 0.012 radial offset',
        /0\.0120/.test(toolkit.tir), toolkit.tir);
    check('repeatability divides by root two',
        /0\.0028/.test(toolkit.repeatability), toolkit.repeatability);
    check('the tolerance check passes and shows the margin',
        /PASS/.test(toolkit.tolerance) && /0\.0080/.test(toolkit.tolerance),
        toolkit.tolerance);
    check('3 and 4 micron components combine to 5',
        /0\.0050/.test(toolkit.uncertainty), toolkit.uncertainty);
    check('the expanded uncertainty is reported',
        /0\.0100/.test(toolkit.uncertainty), toolkit.uncertainty);

    await cdp.evaluate(`document.getElementById('toolkit-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    await cdp.screenshot('10-toolkit.png');

    // Put the page back the way the later checks expect it.
    await cdp.evaluate(`(async () => {
        document.getElementById('lock-tool-on').click();
        const row = document.querySelectorAll('#entry-tbody tr[data-row-id]')[2];
        row.querySelector('input[data-field="r"]').value = '127.0050';
        document.getElementById('toolkit-details').open = false;
        document.getElementById('lock-details').open = false;
        document.getElementById('btn-calculate').click();
        await new Promise(r => setTimeout(r, 1500));
    })()`);

    console.log('\nRows can be added without limit');
    for (let i = 0; i < 10; i += 1) {
        // eslint-disable-next-line no-await-in-loop
        await cdp.evaluate(`document.getElementById('btn-add-row').click()`);
    }
    for (let i = 5; i < 15; i += 1) {
        // eslint-disable-next-line no-await-in-loop
        await fillRow(i, {
            tz: 607.681, ay: 280.405, az: 407.518, r: 127.005,
            a1: 0, a2: 0.15 + 0.002 * i, b1: 0.13, b2: 0.004 * (i % 3),
        });
    }
    const grown = await cdp.evaluate(
        `document.querySelectorAll('#entry-tbody tr[data-row-id]').length`
    );
    check('15 rows after adding 10', grown === 15, String(grown));

    await calculate();
    const wide = await cdp.evaluate(`(() => {
        const text = document.getElementById('estimate-panel').textContent;
        const match = /Fitted from (\\d+) test case/.exec(text);
        return {
            used: match ? Number(match[1]) : 0,
            noOverflow: document.documentElement.scrollWidth <= window.innerWidth + 2,
            toastCount: document.querySelectorAll('#toast-stack .toast').length,
            toastOverlapsButton: (() => {
                const button = document.getElementById('btn-calculate').getBoundingClientRect();
                return [...document.querySelectorAll('#toast-stack .toast')].some((toast) => {
                    const box = toast.getBoundingClientRect();
                    return !(box.right < button.left || box.left > button.right ||
                             box.bottom < button.top || box.top > button.bottom);
                });
            })(),
        };
    })()`);
    check('all 15 rows used in the fit', wide.used === 15, String(wide.used));
    check('page still does not overflow horizontally', wide.noOverflow === true);
    check('toasts do not pile up', wide.toastCount <= 3, String(wide.toastCount));
    check('toasts do not cover the calculate button', wide.toastOverlapsButton === false);

    await cdp.evaluate(`document.getElementById('entry').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    await cdp.screenshot('03-many-rows.png');

    console.log('\nA mis-keyed cell is flagged in the answer');
    await fillRow(14, { tz: 607.681, ay: 280.405, az: 407.518, r: 127.005, a1: 0, a2: 1.5, b1: 0.13, b2: 0.002 });
    await calculate();
    const outlier = await cdp.evaluate(`(() => {
        const text = document.getElementById('estimate-panel').textContent;
        return {
            flagged: /check this row/.test(text),
            explained: /disagree/.test(text),
            downWeighted: /Flagged rows/.test(text),
        };
    })()`);
    check('bad row visibly flagged', outlier.flagged === true);
    check('operator told why', outlier.explained === true);
    check('down-weighted count surfaced', outlier.downWeighted === true);

    await cdp.evaluate(`document.getElementById('estimate-section').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    await cdp.screenshot('04-outlier-flagged.png');

    console.log('\nValidation marks the exact offending cell');
    await cdp.evaluate(`(() => {
        const row = document.querySelectorAll('#entry-tbody tr[data-row-id]')[1];
        row.querySelector('input[data-field="b1"]').value = '';
    })()`);
    await calculate();
    const validation = await cdp.evaluate(`(() => {
        const row = document.querySelectorAll('#entry-tbody tr[data-row-id]')[1];
        const field = row.querySelector('input[data-field="b1"]');
        const errors = document.getElementById('form-errors');
        return {
            invalid: field.getAttribute('aria-invalid'),
            borderColor: getComputedStyle(field).borderColor,
            errorsVisible: !errors.classList.contains('hidden'),
            errorText: errors.textContent.trim(),
        };
    })()`);
    check('offending cell marked for assistive tech', validation.invalid === 'true');
    // Any red-dominant border counts: Tailwind's red-500/50 resolves to
    // rgba(239, 68, 68, 0.5), the CSS rule's own red-400/70 to rgba(248,...).
    // Asserting on one literal made a correct style look like a failure.
    check('offending cell is visually distinct',
        (() => {
            const parts = (validation.borderColor.match(/[\d.]+/g) || []).map(Number);
            const [r, g, b] = parts;
            return r > 200 && g < 150 && b < 150;
        })(),
        validation.borderColor);
    check('error block visible', validation.errorsVisible === true);
    check('error explains the problem', validation.errorText.length > 10, validation.errorText.slice(0, 160));

    await cdp.evaluate(`document.getElementById('entry').scrollIntoView()`);
    await new Promise((resolve) => setTimeout(resolve, 700));
    await cdp.screenshot('05-validation.png');

    console.log('\nMobile viewport');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
        width: 390, height: 844, deviceScaleFactor: 2, mobile: true,
    });
    await new Promise((resolve) => setTimeout(resolve, 900));
    const mobile = await cdp.evaluate(`(() => {
        const nav = document.querySelector('nav').getBoundingClientRect();
        return {
            overflow: document.documentElement.scrollWidth > window.innerWidth + 2,
            heroFits: document.querySelector('h1').getBoundingClientRect().width <= window.innerWidth,
            navFits: nav.left >= -1 && nav.right <= window.innerWidth + 1,
            navBox: [Math.round(nav.left), Math.round(nav.right), window.innerWidth],
            tableScrolls: (() => {
                const wrap = document.getElementById('entry-table').parentElement;
                return getComputedStyle(wrap).overflowX !== 'visible';
            })(),
        };
    })()`);
    check('no horizontal overflow on mobile', mobile.overflow === false);
    check('hero fits the viewport', mobile.heroFits === true);
    check('nav pill fits the viewport', mobile.navFits === true, JSON.stringify(mobile.navBox));
    check('wide entry table scrolls rather than breaking layout', mobile.tableScrolls === true);
    await cdp.screenshot('06-mobile.png');

    const finalErrors = [...cdp.consoleErrors(), ...cdp.pageErrors()].filter(
        (message) => !/favicon/i.test(message)
    );
    console.log('\nNo errors across the whole session');
    check('clean console after full interaction', finalErrors.length === 0, finalErrors.join(' | '));

    console.log(`\n${'='.repeat(56)}`);
    console.log(`  ${passed} passed, ${failed} failed`);
    console.log(`  screenshots in .verify/`);
    console.log('='.repeat(56));
    process.exit(failed === 0 ? 0 : 1);
}

main().catch((error) => {
    console.error('\nVisual check error:', error.message);
    process.exit(1);
});
