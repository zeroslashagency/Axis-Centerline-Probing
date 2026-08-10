/**
 * Calibrator controller - BATCH MODE.
 *
 * User enters MULTIPLE test cases in a table, then clicks Calculate once.
 * All test cases are sent to the API in a single batch request.
 * No more one-at-a-time recording.
 */

import { CalibrationApi } from './api.js';
import {
    deviationChart,
    escapeHtml,
    estimatePanel,
    resultCard,
    runSummary,
    trialRow,
} from './render.js';
import { chartGrid, lockPanel, toolGeometryPanel } from './charts.js';
import { DEFAULT_CONVENTIONS, refreshToolkit, toolkitPanel } from './toolkit.js';
import { conventionCard, signCard, statisticsPanel, validationCharts, verdictPanel } from './validation.js';
import { adjustPanel, adjustResult } from './adjust.js';

const STORAGE_KEY = 'calibrator.runId';

/** The three axes, in the order they are shown everywhere. */
const AXES = ['TZ', 'AY', 'AZ'];

/**
 * Test cases required before the fit will run.
 *
 * Three is the bare algebraic minimum for three unknowns, but five is where the
 * error bars become meaningful and a bad row can actually be identified. The
 * server enforces the same number; this copy only keeps the UI from making a
 * request that is certain to fail.
 */
const MIN_TEST_CASES = 5;

export class CalibratorApp {
    constructor({ api, document: doc, storage } = {}) {
        this.api = api || new CalibrationApi();
        this.doc = doc || document;
        this.storage = storage || safeStorage();
        this.runId = null;
        this.run = null;
        this.rows = [];
        this.estimateResult = null;
        this.adjustResult = null;
        //: Conventions the toolkit uses. Replaced by the server's copy on the
        //: first successful fit so the toolkit and the fit cannot disagree.
        this.conventions = DEFAULT_CONVENTIONS;
        //: Pending debounce timers, keyed by name.
        this.timers = {};
        //: True while a fit is in flight, so a second click is ignored rather
        //: than racing the first.
        this.calculating = false;
        //: Monotonic sequence for candidate scoring. The step buttons are not
        //: debounced -- they must feel immediate -- so rapid clicks can have
        //: several requests open at once, and only the newest may paint.
        this.scoreSeq = 0;
    }

    /**
     * Run `action` after `delay` ms, cancelling any earlier call under `key`.
     *
     * Falls back to running immediately when there is no window (the DOM stub in
     * the test harness), so tests do not have to wait on wall-clock time.
     */
    debounce(key, action, delay) {
        const view = this.doc.defaultView;
        if (!view || !view.setTimeout) {
            action();
            return;
        }
        if (this.timers[key] && view.clearTimeout) view.clearTimeout(this.timers[key]);
        this.timers[key] = view.setTimeout(action, delay);
    }

    // -- element helpers ---------------------------------------------------- #

    el(id) {
        return this.doc.getElementById(id);
    }

    /**
     * Fire a bubbling 'input' event on `node`.
     *
     * Setting .value from script does not raise one, so anything listening for
     * typed changes would never see a programmatic write. Falls back to the DOM
     * stub's dispatch() in the test harness, which has no Event constructor.
     */
    dispatchInput(node) {
        const view = this.doc.defaultView;
        if (view && typeof view.Event === 'function' && node.dispatchEvent) {
            node.dispatchEvent(new view.Event('input', { bubbles: true }));
        } else if (typeof node.dispatch === 'function') {
            node.dispatch('input', { target: node });
        }
    }

    setHtml(id, html) {
        const node = this.el(id);
        if (node) node.innerHTML = html;
    }

    show(id, visible) {
        const node = this.el(id);
        if (!node) return;
        if (visible) node.classList.remove('hidden');
        else node.classList.add('hidden');
    }

    // -- lifecycle ---------------------------------------------------------- #

    async init() {
        this.bindEvents();
        await this.checkHealth();

        // The table is the input, so a stale run id would only be misleading.
        this.storage.removeItem(STORAGE_KEY);

        // Start with exactly as many rows as a fit needs, so the table itself
        // tells the operator how much data to collect.
        for (let i = 0; i < MIN_TEST_CASES; i += 1) {
            this.addRow();
        }

        this.renderToolkit();
        this.renderLockStatus();
        this.renderRunState();
    }

    bindEvents() {
        const on = (id, event, handler) => {
            const node = this.el(id);
            if (node) node.addEventListener(event, handler);
        };

        on('btn-start-run', 'click', () => this.startRun());
        on('btn-add-row', 'click', () => this.addRow());
        on('btn-calculate', 'click', () => this.calculateBatch());
        on('btn-export', 'click', () => this.exportCsv());

        // A lock's value box is disabled until the axis is actually locked, so an
        // old number left in a disabled field can never be sent as a lock.
        AXES.forEach((axis) => {
            const toggle = this.el(`lock-${axis.toLowerCase()}-on`);
            const value = this.el(`lock-${axis.toLowerCase()}-value`);
            if (!toggle) return;
            toggle.addEventListener('change', () => {
                if (value) {
                    value.disabled = !toggle.checked;
                    if (toggle.checked && typeof value.focus === 'function') value.focus();
                }
                this.renderLockStatus();
            });
            if (value) value.addEventListener('input', () => this.renderLockStatus());
        });

        const toolToggle = this.el('lock-tool-on');
        if (toolToggle) {
            toolToggle.addEventListener('change', () => {
                ['lock-tool-value', 'lock-tool-tolerance'].forEach((id) => {
                    const node = this.el(id);
                    if (node) node.disabled = !toolToggle.checked;
                });
                this.renderLockStatus();
            });
        }
        ['lock-tool-value', 'lock-tool-tolerance'].forEach((id) => {
            const node = this.el(id);
            if (node) node.addEventListener('input', () => this.renderLockStatus());
        });

        // The adjust module is delegated because its inputs are rendered after a
        // fit lands: binding them directly would attach listeners to elements that
        // do not exist yet, which is how the panel ends up inert.
        const adjust = this.el('adjust-panel');
        if (adjust) {
            adjust.addEventListener('click', (event) => {
                const target = event.target?.closest
                    ? event.target.closest('[data-adjust-step]')
                    : null;
                if (target) {
                    this.stepAdjust(
                        target.getAttribute('data-adjust-step'),
                        Number(target.getAttribute('data-step'))
                    );
                    this.renderAdjustStatus();
                    this.scoreCandidate();
                    return;
                }
                const id = event.target?.id;
                if (id === 'btn-adjust-reset') this.resetAdjust();
                else if (id === 'btn-adjust-round') this.roundAdjust();
                else return;
                this.renderAdjustStatus();
                this.scoreCandidate();
            });

            // Typing is debounced: a request per keystroke would leave the panel
            // showing the result of a half-typed number.
            adjust.addEventListener('input', (event) => {
                if (!event.target?.hasAttribute?.('data-adjust-value')) return;
                this.renderAdjustStatus();
                this.debounce('adjust', () => this.scoreCandidate(), 320);
            });
        }

        // The toolkit is pure arithmetic, so it recalculates on every keystroke
        // rather than behind a button.
        const toolkit = this.el('toolkit-panel');
        if (toolkit) {
            const recalculate = () => refreshToolkit(this.doc, this.conventions);
            toolkit.addEventListener('input', recalculate);
            toolkit.addEventListener('change', recalculate);
        }

        // Delegated row delete
        const tbody = this.el('entry-tbody');
        if (tbody) {
            tbody.addEventListener('click', (event) => {
                const button = event.target.closest('button[data-action="delete-row"]');
                if (!button) return;
                const rowId = button.getAttribute('data-row-id');
                this.deleteRow(rowId);
            });

            // Paste is intercepted because a type=number input does not report a
            // paste it could not parse. Measured in Chrome, every one of these
            // reported validity.valid true and badInput FALSE:
            //   "607,681"  -> "607681"   wrong by a factor of 1000
            //   "-607,681" -> "-607681"  wrong by a factor of 1000
            //   "−607.681" (unicode minus) -> "607.681"  SIGN SILENTLY LOST
            // A number keyed by hand is checked by the server; a number pasted
            // from a control screen or a spreadsheet was being changed on its way
            // in, which is the real mechanism behind the sign complaints.
            tbody.addEventListener('paste', (event) => {
                const input = event.target;
                if (!input || input.tagName !== 'INPUT') return;
                if (!input.getAttribute?.('data-field')) return;

                const clipboard = event.clipboardData || this.doc.defaultView?.clipboardData;
                if (!clipboard) return;
                const pasted = clipboard.getData('text');
                if (pasted === undefined || pasted === null) return;

                event.preventDefault?.();

                const normalised = normaliseNumericPaste(pasted);
                // Anything that is still not a number is left as an empty box, so
                // the existing validation path names the cell instead of this
                // handler inventing a second error channel.
                input.value = normalised === null ? '' : normalised;
                this.dispatchInput(input);
            });
        }

        // Delegated history table actions
        const table = this.el('trial-tbody');
        if (table) {
            table.addEventListener('click', (event) => {
                const button = event.target.closest('button[data-action]');
                if (!button) return;
                const index = Number(button.getAttribute('data-index'));
                const action = button.getAttribute('data-action');
                if (action === 'delete') this.deleteTrial(index);
            });
        }
    }

    async checkHealth() {
        const dot = this.el('api-dot');
        try {
            await this.api.health();
            if (dot) dot.className = 'w-2 h-2 rounded-full bg-emerald-400 animate-pulse';
            this.show('api-banner', false);
            return true;
        } catch {
            if (dot) dot.className = 'w-2 h-2 rounded-full bg-red-400';
            this.show('api-banner', true);
            return false;
        }
    }

    // -- runs --------------------------------------------------------------- #

    async startRun() {
        try {
            const machineLabel = this.el('in-machine-label')?.value.trim() || '';
            const rotaryAxis = this.el('in-rotary-axis')?.value.trim() || 'A';

            const run = await this.api.createRun({
                machineLabel,
                rotaryAxis,
            });
            this.runId = run.run_id;
            this.run = run;
            this.storage.setItem(STORAGE_KEY, run.run_id);
            this.setHtml('result-panel', '');
            this.renderRunState();
            this.toast(`Run started: ${run.run_id}`, 'success');
        } catch (error) {
            this.toast(error.message, 'error');
        }
    }

    async loadRun(runId) {
        const run = await this.api.getRun(runId);
        this.runId = run.run_id;
        this.run = run;
        this.storage.setItem(STORAGE_KEY, run.run_id);
        this.renderRunState();
        return run;
    }

    async refreshRun() {
        if (!this.runId) return;
        this.run = await this.api.getRun(this.runId);
        this.renderRunState();
    }

    // -- row management ----------------------------------------------------- #

    /**
     * Append one empty row.
     *
     * Deliberately does NOT re-render the whole table. Reassigning the tbody's
     * innerHTML replaces every input element, which silently wipes everything
     * the operator has already typed -- so pressing "Add test case" after
     * filling three rows used to clear all three.
     */
    addRow() {
        const rowId = `row-${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
        this.rows.push({ id: rowId });

        const tbody = this.el('entry-tbody');
        if (!tbody) return;

        if (typeof tbody.insertAdjacentHTML === 'function') {
            tbody.insertAdjacentHTML('beforeend', this.createRowHtml(rowId));
        } else {
            // The DOM stub in the test harness has no insertAdjacentHTML, so
            // fall back to a full rebuild there.
            this.renderRows();
        }
    }

    /** Remove one row, leaving every other row's typed values untouched. */
    deleteRow(rowId) {
        this.rows = this.rows.filter((row) => row.id !== rowId);

        const tbody = this.el('entry-tbody');
        if (!tbody) return;

        const doomed = Array.from(tbody.querySelectorAll('tr[data-row-id]')).find(
            (row) => (row.getAttribute
                ? row.getAttribute('data-row-id')
                : row.attributes['data-row-id']) === rowId
        );
        if (doomed && typeof doomed.remove === 'function') {
            doomed.remove();
        } else {
            this.renderRows();
        }
    }

    /** Full rebuild. Only for initial layout: it discards typed values. */
    renderRows() {
        const tbody = this.el('entry-tbody');
        if (!tbody) return;

        tbody.innerHTML = this.rows.map((row) => this.createRowHtml(row.id)).join('');
    }

    createRowHtml(rowId) {
        // The entry cells are the entire input surface of this tool, so they are
        // sized for the value and not for the table. px-3 on a 37px cell left an
        // 11px content box, which clipped the minus sign and most of the digits --
        // that, not the sign convention, is why keying a signed value felt wrong.
        // min-w-[7.5rem] opens that to a 94px content box: a sign plus seven
        // digits. text-base is 16px because WebKit zooms the whole page on focus
        // for any input smaller than that. The `field` class supplies the mono
        // font and right alignment every other number in this app is rendered
        // with, plus the focus ring and the spinner suppression -- which is why
        // focus:outline-none is deliberately absent here.
        //
        // Tradeoff accepted: the table now scrolls sideways on a phone
        // (scrollWidth 458 -> 1167 at a 390px viewport). A readable cell that
        // needs a swipe beats a fully visible cell nobody can read.
        const inputClass = 'field bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-base text-white w-full min-w-[7.5rem] focus:border-white/30 transition-colors';
        
        return `
<tr data-row-id="${rowId}">
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="-607.681" aria-label="Loaded delta TZ in mm, signed" class="${inputClass}" data-field="tz"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="280.405" aria-label="Loaded delta AY in mm, signed" class="${inputClass}" data-field="ay"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="-407.518" aria-label="Loaded delta AZ in mm, signed" class="${inputClass}" data-field="az"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="127.005" aria-label="Tool input R in mm" class="${inputClass}" data-field="r"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" aria-label="Reading A1 in mm, at 0 degrees" class="${inputClass}" data-field="a1"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" aria-label="Reading A2 in mm, at minus 90 degrees" class="${inputClass}" data-field="a2"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" aria-label="Reading B1 in mm, at plus 90 degrees" class="${inputClass}" data-field="b1"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" aria-label="Reading B2 in mm, the 0 degree repeat" class="${inputClass}" data-field="b2"></td>
    <td class="py-2 px-2">
        <button type="button" data-action="delete-row" data-row-id="${rowId}"
            class="text-xs bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 text-red-300 rounded-full px-3 py-1 transition-all">
            Delete
        </button>
    </td>
</tr>`;
    }

    // -- batch calculation -------------------------------------------------- #

    collectAllRows() {
        const tbody = this.el('entry-tbody');
        if (!tbody) return [];

        const trials = [];
        const rows = tbody.querySelectorAll('tr[data-row-id]');
        // Rows dropped for being blank, recorded so the caller can disclose them.
        // Silently sending four rows when six are on screen is how a row pasted in
        // a corrupting format got presented as a complete fit.
        let skipped = 0;

        rows.forEach((row, idx) => {
            const getValue = (field) => {
                const input = row.querySelector(`input[data-field="${field}"]`);
                return input ? input.value.trim() : '';
            };

            const tz = getValue('tz');
            const ay = getValue('ay');
            const az = getValue('az');
            const r = getValue('r');
            const a1 = getValue('a1');
            const a2 = getValue('a2');
            const b1 = getValue('b1');
            const b2 = getValue('b2');

            // Skip completely empty rows
            if (!tz && !ay && !az && !r && !a1 && !a2 && !b1 && !b2) {
                skipped += 1;
                return;
            }

            // The loaded master data doubles as the machine position anchor:
            // the operator keys one set of eight numbers, not two.
            trials.push({
                rowIndex: idx,
                machine: { x: tz, y: ay, z: az },
                master: { TZ: tz, AY: ay, AZ: az },
                readings: {
                    tool_output: r,
                    A1: a1,
                    A2: a2,
                    B1: b1,
                    B2: b2,
                },
            });
        });

        // Carried on the array rather than returned as a pair so every existing
        // caller keeps treating the result as the plain list of trials it is.
        Object.defineProperty(trials, 'skippedRows', {
            value: skipped,
            enumerable: false,
        });

        return trials;
    }

    clearFieldErrors() {
        ['tz', 'ay', 'az'].forEach((axis) => {
            const input = this.el(`lock-${axis}-value`);
            if (!input) return;
            input.classList.remove('border-red-500/50');
            input.removeAttribute('aria-invalid');
        });
        ['lock-tool-value', 'lock-tool-tolerance'].forEach((id) => {
            const input = this.el(id);
            if (!input) return;
            input.classList.remove('border-red-500/50');
            input.removeAttribute('aria-invalid');
        });

        const tbody = this.el('entry-tbody');
        if (!tbody) return;

        tbody.querySelectorAll('input').forEach(input => {
            input.classList.remove('border-red-500/50');
            input.removeAttribute('aria-invalid');
        });

        this.setHtml('form-errors', '');
        this.show('form-errors', false);
    }

    showBatchErrors(message) {
        this.setHtml(
            'form-errors',
            `<p class="text-sm text-red-300">${escapeHtml(message)}</p>`
        );
        this.show('form-errors', true);
    }

    // -- locks -------------------------------------------------------------- #

    /**
     * Read the lock controls.
     *
     * A ticked box with an empty value is NOT a lock at zero -- that would pin an
     * axis hundreds of millimetres from the truth and present the result as
     * exact. An empty box means the axis stays free, and the status line says so.
     */
    collectLocks() {
        const locks = {};
        AXES.forEach((axis) => {
            const toggle = this.el(`lock-${axis.toLowerCase()}-on`);
            const input = this.el(`lock-${axis.toLowerCase()}-value`);
            if (!toggle || !toggle.checked || !input) {
                locks[axis] = null;
                return;
            }
            const text = String(input.value ?? '').trim();
            const value = Number(text);
            locks[axis] = text !== '' && Number.isFinite(value) ? value : null;
        });
        return locks;
    }

    collectToolLock() {
        const toggle = this.el('lock-tool-on');
        if (!toggle || !toggle.checked) return null;

        const nominalText = String(this.el('lock-tool-value')?.value ?? '').trim();
        const nominal = Number(nominalText);
        if (nominalText === '' || !Number.isFinite(nominal)) return null;

        const toleranceText = String(this.el('lock-tool-tolerance')?.value ?? '').trim();
        const tolerance = Number(toleranceText);

        const payload = { nominal };
        if (toleranceText !== '' && Number.isFinite(tolerance) && tolerance > 0) {
            payload.tolerance = tolerance;
        }
        return payload;
    }

    /** One-line summary of the locks, shown on the collapsed header. */
    renderLockStatus() {
        const node = this.el('lock-status');
        if (!node) return;

        const locks = this.collectLocks();
        const held = AXES.filter((axis) => locks[axis] !== null);
        const tool = this.collectToolLock();

        const parts = held.map((axis) => `${axis} ${locks[axis].toFixed(4)}`);
        if (tool) parts.push(`R ${tool.nominal.toFixed(4)}`);

        // A ticked box with nothing in it is the one case worth calling out: the
        // operator thinks the axis is locked and it is not.
        const pending = AXES.filter(
            (axis) =>
                this.el(`lock-${axis.toLowerCase()}-on`)?.checked && locks[axis] === null
        );

        if (!parts.length) {
            node.textContent = pending.length
                ? `${pending.join(', ')} ticked but no value yet, still free`
                : 'nothing locked';
            return;
        }

        node.textContent =
            `holding ${parts.join(', ')}` +
            (pending.length ? `; ${pending.join(', ')} need a value` : '');
    }

    // -- batch calculation, continued --------------------------------------- #

    /**
     * Fit the master data from every filled row.
     *
     * No run is required and nothing is recorded: the table is the input, so a
     * mis-keyed cell can be corrected and re-fitted immediately. Empty rows are
     * ignored rather than treated as errors, because the table always carries a
     * few spares.
     */
    async calculateBatch() {
        // One fit at a time. Three impatient clicks used to fire three estimate
        // requests and three adjust requests, and whichever pair landed last won,
        // so the panel could end up showing a fit for data already re-keyed.
        if (this.calculating) return;

        this.clearFieldErrors();
        const rows = this.collectAllRows();

        if (rows.length < MIN_TEST_CASES) {
            const short = MIN_TEST_CASES - rows.length;
            this.showBatchErrors(
                `${rows.length} of ${MIN_TEST_CASES} test cases filled, ` +
                `${short} more to go. Three parameters (TZ, AY, AZ) need more ` +
                `than three rounds to separate real geometry from measurement ` +
                `scatter and to catch a mis-keyed reading.`
            );
            this.toast(
                `${short} more test case${short === 1 ? '' : 's'} needed`,
                'error'
            );
            return;
        }

        const payload = rows.map(({ machine, master, readings }) => ({
            machine, master, readings,
        }));

        this.calculating = true;
        const button = this.el('btn-calculate');
        if (button) {
            button.disabled = true;
            button.setAttribute('aria-busy', 'true');
        }

        try {
            const result = await this.api.estimate(
                payload,
                this.collectLocks(),
                this.collectToolLock()
            );
            this.estimateResult = result;
            if (result.toolkit) {
                this.conventions = { ...DEFAULT_CONVENTIONS, ...result.toolkit };
            }

            const estimate = result.estimate || {};

            // A blank row is legitimate -- the table always carries spares -- so
            // this does not block the fit. But it must not be invisible either: a
            // row whose paste corrupted every cell reads as blank, and the answer
            // was being presented as complete on the rows that survived. The count
            // rides along on the server's own notes list so it lands in "Worth
            // knowing", beside the answer, rather than in a channel of its own.
            const skipped = rows.skippedRows || 0;
            if (skipped > 0) {
                estimate.notes = [
                    `${skipped} row${skipped === 1 ? ' was' : 's were'} blank and ` +
                        `not included, so this answer is fitted from ${rows.length} ` +
                        `of the ${rows.length + skipped} rows on screen. If you ` +
                        `expected one of them to count, check that its eight cells ` +
                        `really hold numbers.`,
                    ...(estimate.notes || []),
                ];
            }

            this.setHtml('estimate-panel', estimatePanel(result));
            this.show('estimate-section', true);

            this.setHtml('lock-panel', lockPanel(estimate));
            this.setHtml('tool-panel', toolGeometryPanel(estimate));
            this.show('lock-section', true);

            this.setHtml('verdict-panel', verdictPanel(estimate));
            // Signs first: when a minus sign is missing every panel below it is
            // reporting the same fault in a different unit.
            this.setHtml('sign-panel', signCard(estimate));
            this.setHtml('convention-panel', conventionCard(estimate));
            this.setHtml('statistics-panel', statisticsPanel(estimate));
            this.setHtml('validation-charts', validationCharts(estimate));
            this.show('validation-section', true);

            // The adjust module starts at the fitted values, so it opens showing
            // agreement rather than a blank form.
            this.setHtml('adjust-panel', adjustPanel(estimate));
            this.show('adjust-section', true);
            this.renderAdjustStatus();
            await this.scoreCandidate();

            this.setHtml('charts-panel', chartGrid(estimate));
            this.show('analysis-section', true);

            // The toolkit conventions may have just changed, so re-render its
            // outputs against whatever the operator already typed.
            refreshToolkit(this.doc, this.conventions);

            const used = estimate.test_cases_used ?? rows.length;
            const flagged = (estimate.outliers || []).length;
            const disagreeing = Object.keys(estimate.lock_diagnostics || {}).filter(
                (axis) => estimate.lock_diagnostics[axis].agrees === false
            );
            const verdict = estimate.validation?.verdict;

            // The verdict outranks everything else in the toast: a fit that failed
            // its own checks must not be announced as a success.
            if (verdict && verdict.grade === 'not trustworthy') {
                this.toast(
                    `${verdict.checks_total - verdict.checks_passed} validation ` +
                        `check(s) failed — see Validation before keying these in.`,
                    'error'
                );
            } else if (disagreeing.length) {
                this.toast(
                    `${disagreeing.join(', ')} locked, but the readings disagree.`,
                    'error'
                );
            } else if (verdict && verdict.grade === 'provisional') {
                this.toast(`Fitted from ${used} test cases, with one reservation.`, 'info');
            } else {
                this.toast(
                    flagged
                        ? `Fitted from ${used} test cases; ${flagged} row(s) look off.`
                        : `Master data fitted from ${used} test cases.`,
                    flagged ? 'info' : 'success'
                );
            }
        } catch (error) {
            this.markRowErrors(error.fields);
            this.showBatchErrors(error.message);
            this.toast(error.message, 'error');
        } finally {
            // In a finally, so a failed request cannot leave the button dead and
            // the operator with no way to retry short of reloading the page.
            this.calculating = false;
            if (button) {
                button.disabled = false;
                button.removeAttribute('aria-busy');
            }
        }
    }

    // -- adjust module ------------------------------------------------------ #

    /** The three candidate values currently typed, or null if any is unusable. */
    collectCandidate() {
        const candidate = {};
        for (const axis of AXES) {
            const input = this.el(`adj-${axis.toLowerCase()}`);
            if (!input) return null;
            const text = String(input.value ?? '').trim();
            const value = Number(text);
            if (text === '' || !Number.isFinite(value)) return null;
            candidate[axis] = value;
        }
        return candidate;
    }

    /**
     * Score the typed candidate against every measured round.
     *
     * Debounced by the caller rather than here: a step button should feel
     * immediate, while typing should not fire a request per keystroke.
     *
     * Because the step buttons are not debounced, several requests can be open at
     * once and the responses are not guaranteed to come back in order. Each call
     * takes a sequence number and drops its own result if a newer request has
     * been issued since, so a slow response for a candidate the operator has
     * already stepped past cannot repaint the panel over the current one.
     */
    async scoreCandidate() {
        const candidate = this.collectCandidate();
        if (!candidate || !this.estimateResult) return;

        const rows = this.collectAllRows();
        if (!rows.length) return;

        const payload = rows.map(({ machine, master, readings }) => ({
            machine, master, readings,
        }));

        this.scoreSeq += 1;
        const seq = this.scoreSeq;

        try {
            const result = await this.api.adjust(payload, candidate);
            if (seq !== this.scoreSeq) return;
            this.adjustResult = result;
            this.setHtml(
                'adjust-result',
                adjustResult(result, this.estimateResult.estimate)
            );
        } catch (error) {
            if (seq !== this.scoreSeq) return;
            this.setHtml(
                'adjust-result',
                `<p class="text-sm text-red-300">${escapeHtml(error.message)}</p>`
            );
        }
    }

    /** Header line and per-axis deltas: how far the candidate has been moved. */
    renderAdjustStatus() {
        const candidate = this.collectCandidate();
        const fitted = this.estimateResult?.estimate?.master;
        if (!fitted || !candidate) return;

        let moved = 0;
        AXES.forEach((axis) => {
            // Compared at four decimals, which is the precision the boxes hold.
            // Comparing the raw floats counted a value as moved when it differed
            // only in binary dust, so "back to fitted values" never cleared.
            const delta =
                Number(candidate[axis].toFixed(4)) - Number(Number(fitted[axis]).toFixed(4));
            if (Math.abs(delta) > 5e-5) moved += 1;

            const node = this.doc.querySelector
                ? this.doc.querySelector(`[data-adjust-delta="${axis}"]`)
                : null;
            if (node) {
                const microns = delta * 1000;
                node.textContent = `${microns >= 0 ? '+' : ''}${microns.toFixed(1)} \u00b5m`;
                node.className = `mono ${Math.abs(delta) > 5e-5 ? 'text-sky-300' : 'text-white/40'}`;
            }
        });

        const status = this.el('adjust-status');
        if (status) {
            status.textContent = moved
                ? `${moved} value${moved === 1 ? '' : 's'} moved from the fit`
                : 'at the fitted values';
        }
    }

    /** Move one axis by a whole number of microns. */
    stepAdjust(axis, microns) {
        const input = this.el(`adj-${axis.toLowerCase()}`);
        if (!input || input.disabled) return;
        // An empty box must fall back to the fitted value, never to zero.
        // Number('') is 0 and Number.isFinite(0) is true, so testing the number
        // alone made a cleared box step from zero: clearing TZ and clicking -50µm
        // produced -0.0500 instead of -607.7943, and the Adjust panel then
        // reported a 607 mm miss as if the operator had asked for it. Whitespace
        // counts as empty for the same reason.
        const text = String(input.value ?? '').trim();
        const current = Number(text);
        const base = text !== '' && Number.isFinite(current)
            ? current
            : Number(this.estimateResult?.estimate?.master?.[axis] ?? 0);
        // Rounded to 4 decimals so repeated stepping cannot accumulate binary
        // floating point dust into the value the operator will key in.
        input.value = (Math.round((base + microns / 1000) * 1e4) / 1e4).toFixed(4);
    }

    resetAdjust() {
        const fitted = this.estimateResult?.estimate?.master;
        if (!fitted) return;
        AXES.forEach((axis) => {
            const input = this.el(`adj-${axis.toLowerCase()}`);
            if (input) input.value = Number(fitted[axis]).toFixed(4);
        });
    }

    /** Round every candidate to a whole micron: what the control will accept. */
    roundAdjust() {
        AXES.forEach((axis) => {
            const input = this.el(`adj-${axis.toLowerCase()}`);
            if (!input) return;
            const value = Number(input.value);
            if (!Number.isFinite(value)) return;
            input.value = (Math.round(value * 1000) / 1000).toFixed(4);
        });
    }

    /** Render the toolkit once; typing updates it in place from then on. */
    renderToolkit() {
        const host = this.el('toolkit-panel');
        if (!host) return;
        host.innerHTML = toolkitPanel(this.conventions);
        refreshToolkit(this.doc, this.conventions);
    }

    /**
     * Mark the exact offending cells.
     *
     * The server reports paths like "test_cases.2.readings.B1"; the row index in
     * that path is 1-based over the rows that were actually submitted, which is
     * why collectAllRows keeps the original DOM index alongside the values.
     */
    markRowErrors(fields) {
        if (!fields) return;

        // A rejected lock is not in the table, so mark it where it was typed.
        Object.keys(fields).forEach((path) => {
            const lock = /^locks\.(\w+)$/.exec(path);
            if (lock) {
                const input = this.el(`lock-${lock[1].toLowerCase()}-value`);
                if (input) {
                    input.classList.add('border-red-500/50');
                    input.setAttribute('aria-invalid', 'true');
                }
                return;
            }
            const tool = /^tool_lock\.(\w+)$/.exec(path);
            if (tool) {
                const id =
                    tool[1] === 'tolerance' ? 'lock-tool-tolerance' : 'lock-tool-value';
                const input = this.el(id);
                if (input) {
                    input.classList.add('border-red-500/50');
                    input.setAttribute('aria-invalid', 'true');
                }
            }
        });

        const tbody = this.el('entry-tbody');
        if (!tbody) return;

        const domRows = Array.from(tbody.querySelectorAll('tr[data-row-id]'));
        const submitted = this.collectAllRows();
        const fieldForPath = {
            'machine.x': 'tz', 'machine.y': 'ay', 'machine.z': 'az',
            'master.TZ': 'tz', 'master.AY': 'ay', 'master.AZ': 'az',
            'readings.tool_output': 'r',
            'readings.A1': 'a1', 'readings.A2': 'a2',
            'readings.B1': 'b1', 'readings.B2': 'b2',
        };

        Object.keys(fields).forEach((path) => {
            const match = /^test_cases\.(\d+)\.(.+)$/.exec(path);
            if (!match) return;
            const position = Number(match[1]);
            const entry = submitted[position - 1];
            if (!entry) return;
            const domRow = domRows[entry.rowIndex];
            if (!domRow) return;
            const field = fieldForPath[match[2]];
            if (!field) return;
            const input = domRow.querySelector(`input[data-field="${field}"]`);
            if (!input) return;
            input.classList.add('border-red-500/50');
            input.setAttribute('aria-invalid', 'true');
        });
    }

    async deleteTrial(index) {
        if (!this.runId) return;
        const ok = this.doc.defaultView
            ? this.doc.defaultView.confirm(`Delete trial ${index}? This cannot be undone.`)
            : true;
        if (!ok) return;

        try {
            this.run = await this.api.deleteTrial(this.runId, index);
            this.renderRunState();
            this.toast(`Trial ${index} deleted`, 'info');
        } catch (error) {
            this.toast(error.message, 'error');
        }
    }

    exportCsv() {
        if (!this.runId) {
            this.toast('Start a run first', 'error');
            return;
        }
        const url = this.api.exportUrl(this.runId);
        if (this.doc.defaultView) this.doc.defaultView.open(url, '_blank');
    }

    // -- rendering ---------------------------------------------------------- #

    renderRunState() {
        const active = Boolean(this.runId);
        this.show('run-active', active);
        this.show('run-idle', !active);

        if (!active) return;

        const run = this.run || {};
        this.setHtml(
            'run-id-label',
            `${escapeHtml(run.run_id || '')}${run.machine_label ? ` &middot; ${escapeHtml(run.machine_label)}` : ''}`
        );

        const trials = run.trials || [];
        this.setHtml('trial-tbody', trials.map(trialRow).join(''));
        this.setHtml('run-summary', runSummary(run));

        const limit = (run.thresholds && run.thresholds.centerline_max) || 0.01;
        this.setHtml('chart-panel', deviationChart(run.trend || [], limit));

        this.show('trial-table-card', trials.length > 0);
        this.show('empty-state', trials.length === 0);
        
        const trialCountLabel = this.el('trial-count-label');
        if (trialCountLabel) trialCountLabel.textContent = String(trials.length);
    }

    toast(message, kind = 'info') {
        const stack = this.el('toast-stack');
        if (!stack) return;

        while (stack.children.length >= 3) {
            stack.children[0].remove();
        }

        const node = this.doc.createElement('div');
        node.className = `toast toast-${kind}`;
        node.setAttribute('role', kind === 'error' ? 'alert' : 'status');
        node.textContent = message;
        stack.appendChild(node);

        const view = this.doc.defaultView;
        if (view && view.setTimeout) {
            view.setTimeout(() => node.remove(), kind === 'error' ? 6000 : 2800);
        }
    }
}

/**
 * Clean up a pasted measurement, or return null if it is not a number.
 *
 * Everything handled here was measured coming out of a real clipboard and into a
 * type=number input without the browser objecting: a unicode minus from a PDF or
 * a control screen (the sign vanished entirely), and a comma decimal separator
 * from a European locale (607,681 became 607681, a factor of 1000 out on a
 * centerline).
 *
 * Only "mm" is stripped as a trailing unit. A "um"/"µm" suffix is deliberately
 * NOT stripped: that would need a 1000x conversion, and quietly dropping the
 * unit instead is exactly the class of error this function exists to stop.
 */
export function normaliseNumericPaste(text) {
    let value = String(text ?? '').trim();
    if (value === '') return null;

    // U+2212 minus, plus en and em dash, which is what a copy out of a formatted
    // document tends to carry where a hyphen was meant.
    value = value.replace(/[−–—]/g, '-');

    // A leading plus is harmless but not valid input on its own.
    value = value.replace(/^\+/, '');

    value = value.replace(/\s*mm$/i, '').trim();

    // A single comma with no dot is a decimal separator. Commas alongside a dot,
    // or several of them, are thousands grouping and simply come out.
    if (value.includes('.') || (value.match(/,/g) || []).length > 1) {
        value = value.replace(/,/g, '');
    } else {
        value = value.replace(',', '.');
    }

    // Internal spaces are grouping too ("607 681" out of some spreadsheets).
    value = value.replace(/\s+/g, '');

    // Deliberately stricter than Number(): plain decimals only. Number() would
    // also accept "0x10" as 16 and "1e3" as 1000, and a measurement that changes
    // value on the way into the box is the whole problem here.
    if (!/^-?(\d+(\.\d*)?|\.\d+)$/.test(value)) return null;
    return Number.isFinite(Number(value)) ? value : null;
}

/** localStorage is unavailable in private mode and in a DOM stub. */
function safeStorage() {
    try {
        const probe = '__calibrator__';
        window.localStorage.setItem(probe, '1');
        window.localStorage.removeItem(probe);
        return window.localStorage;
    } catch {
        const memory = new Map();
        return {
            getItem: (key) => (memory.has(key) ? memory.get(key) : null),
            setItem: (key, value) => memory.set(key, String(value)),
            removeItem: (key) => memory.delete(key),
        };
    }
}
