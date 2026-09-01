/**
 * MANUAL browser smoke check -- NOT part of the automated suite.
 *
 * Nothing runs this for you: it needs a live API, a live page and a browser with
 * a remote-debugging port open. `make test` does not call it.
 *
 * It keeps only the three checks a real browser can fail and a DOM stub cannot:
 * an uncaught console error, an SVG chart that produced no geometry (a NaN
 * coordinate blanks a path silently), and a mobile layout that overflows.
 *
 * Run in three terminals:
 *   1) PYTHONPATH=. /opt/homebrew/bin/python3.12 -m src.api.server
 *   2) /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
 *        --headless=new --remote-debugging-port=9333
 *   3) node tests/integration/smoke_browser.mjs
 *
 * Env: CDP_PORT (default 9333), PAGE_URL (default http://localhost:5001/).
 */

const CDP_PORT = process.env.CDP_PORT || 9333;
const PAGE_URL = process.env.PAGE_URL || 'http://localhost:5001/';
const ROWS = [
    [607.681, 280.405, 407.518, 127.005, 0, 0.150, 0.130, 0.000],
    [607.681, 280.405, 407.668, 127.005, 0, 0.152, 0.130, 0.002],
    [607.681, 280.390, 407.668, 127.005, 0, 0.148, 0.131, 0.001],
    [607.681, 280.390, 407.688, 127.005, 0, 0.151, 0.129, 0.002],
    [607.681, 280.400, 407.668, 127.005, 0, 0.149, 0.130, 0.001],
];

let failed = 0;
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function check(label, condition, detail = '') {
    if (!condition) failed += 1;
    console.log(`  ${condition ? '\u2713' : '\u2717'} ${label}${!condition && detail ? ` -- ${detail}` : ''}`);
}

/** Minimal CDP client: Node 18+ ships a global WebSocket, so no dependency. */
class Cdp {
    constructor(wsUrl) {
        this.wsUrl = wsUrl;
        this.nextId = 1;
        this.pending = new Map();
        this.events = [];
    }

    async connect() {
        if (!globalThis.WebSocket) throw new Error('needs Node 18 or newer');
        this.socket = new globalThis.WebSocket(this.wsUrl);
        await new Promise((resolve, reject) => {
            this.socket.addEventListener('open', resolve, { once: true });
            this.socket.addEventListener('error', reject, { once: true });
        });
        this.socket.addEventListener('message', (event) => {
            const message = JSON.parse(event.data);
            const slot = message.id && this.pending.get(message.id);
            if (slot) {
                this.pending.delete(message.id);
                if (message.error) slot.reject(new Error(JSON.stringify(message.error)));
                else slot.resolve(message.result);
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
                if (this.pending.delete(id)) reject(new Error(`${method} timed out`));
            }, 30000);
        });
    }

    async evaluate(expression) {
        const r = await this.send('Runtime.evaluate',
            { expression, returnByValue: true, awaitPromise: true });
        if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || 'page exception');
        return r.result.value;
    }

    /** Console errors plus uncaught exceptions, favicon noise dropped. */
    errors() {
        return this.events
            .filter((e) => (e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error')
                || e.method === 'Runtime.exceptionThrown')
            .map((e) => (e.params.exceptionDetails
                ? e.params.exceptionDetails.exception?.description || 'exception'
                : e.params.args.map((a) => a.value || a.description).join(' ')))
            .filter((message) => !/favicon/i.test(message));
    }
}

async function main() {
    const list = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`).then((r) => r.json());
    const target = list.find((t) => t.type === 'page')
        || await fetch(`http://127.0.0.1:${CDP_PORT}/json/new?about:blank`, { method: 'PUT' })
            .then((r) => r.json());

    const cdp = new Cdp(target.webSocketDebuggerUrl);
    await cdp.connect();
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride',
        { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

    // The app reopens the last run from localStorage, so clear it and reload:
    // otherwise the charts below could be left over from an earlier session.
    await cdp.send('Page.navigate', { url: PAGE_URL });
    await wait(1500);
    await cdp.evaluate('localStorage.clear()');
    await cdp.send('Page.navigate', { url: PAGE_URL });
    await wait(3000);

    await cdp.evaluate(`(() => {
        const fields = ['tz','ay','az','r','a1','a2','b1','b2'];
        const rows = document.querySelectorAll('#entry-tbody tr[data-row-id]');
        ${JSON.stringify(ROWS)}.forEach((values, i) => {
            if (!rows[i]) throw new Error('no entry row ' + i);
            fields.forEach((field, j) => {
                const input = rows[i].querySelector('input[data-field="' + field + '"]');
                if (input) input.value = String(values[j]);
            });
        });
        document.getElementById('btn-calculate').click();
    })()`);
    await wait(1600);

    const drawnShapes = await cdp.evaluate(`[...document.querySelectorAll('#charts-panel svg')]
        .reduce((n, s) => n + s.querySelectorAll('circle,rect,line,path').length, 0)`);
    check('charts actually drew geometry', drawnShapes > 60, String(drawnShapes));

    await cdp.send('Emulation.setDeviceMetricsOverride',
        { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await wait(900);
    const overflow = await cdp.evaluate(
        'document.documentElement.scrollWidth > window.innerWidth + 2');
    check('no horizontal overflow on mobile', overflow === false);

    const errors = cdp.errors();
    check('clean console after full interaction', errors.length === 0, errors.join(' | '));
    process.exit(failed === 0 ? 0 : 1);
}

main().catch((error) => {
    console.error('\nSmoke check error:', error.message);
    process.exit(1);
});
