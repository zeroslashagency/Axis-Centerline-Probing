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

const STORAGE_KEY = 'calibrator.runId';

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
    }

    // -- element helpers ---------------------------------------------------- #

    el(id) {
        return this.doc.getElementById(id);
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

        // Delegated row delete
        const tbody = this.el('entry-tbody');
        if (tbody) {
            tbody.addEventListener('click', (event) => {
                const button = event.target.closest('button[data-action="delete-row"]');
                if (!button) return;
                const rowId = button.getAttribute('data-row-id');
                this.deleteRow(rowId);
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
        const inputClass = 'bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white w-full focus:border-white/30 focus:outline-none transition-colors';
        
        return `
<tr data-row-id="${rowId}">
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="607.681" class="${inputClass}" data-field="tz"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="280.405" class="${inputClass}" data-field="ay"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="407.518" class="${inputClass}" data-field="az"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="127.005" class="${inputClass}" data-field="r"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" class="${inputClass}" data-field="a1"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" class="${inputClass}" data-field="a2"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" class="${inputClass}" data-field="b1"></td>
    <td class="py-2 px-2"><input type="number" step="0.0001" placeholder="0.000" class="${inputClass}" data-field="b2"></td>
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

        return trials;
    }

    clearFieldErrors() {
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

    /**
     * Fit the master data from every filled row.
     *
     * No run is required and nothing is recorded: the table is the input, so a
     * mis-keyed cell can be corrected and re-fitted immediately. Empty rows are
     * ignored rather than treated as errors, because the table always carries a
     * few spares.
     */
    async calculateBatch() {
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

        try {
            const result = await this.api.estimate(payload);
            this.estimateResult = result;
            this.setHtml('estimate-panel', estimatePanel(result));
            this.show('estimate-section', true);

            const used = result.estimate?.test_cases_used ?? rows.length;
            const flagged = (result.estimate?.outliers || []).length;
            this.toast(
                flagged
                    ? `Fitted from ${used} test cases; ${flagged} row(s) look off.`
                    : `Master data fitted from ${used} test cases.`,
                flagged ? 'info' : 'success'
            );
        } catch (error) {
            this.markRowErrors(error.fields);
            this.showBatchErrors(error.message);
            this.toast(error.message, 'error');
        }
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
