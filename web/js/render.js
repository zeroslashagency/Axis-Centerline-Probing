/**
 * Pure rendering helpers.
 *
 * Every function here takes data and returns a string or a DOM node.  None of
 * them touch the network or module state, which is what makes them testable in
 * a DOM stub.
 *
 * Text is escaped on the way in.  Operator-entered labels end up inside
 * innerHTML, and a label containing "<" would otherwise break the row or worse.
 */

const GRADE_CLASS = {
    excellent: 'text-emerald-400',
    good: 'text-emerald-300',
    fair: 'text-yellow-400',
    poor: 'text-red-400',
};

const GRADE_BADGE = {
    excellent: 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20',
    good: 'bg-emerald-500/10 text-emerald-300 border border-emerald-500/20',
    fair: 'bg-yellow-500/10 text-yellow-400 border border-yellow-500/20',
    poor: 'bg-red-500/10 text-red-400 border border-red-500/20',
};

/** Escape text for safe interpolation into HTML. */
export function escapeHtml(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

/** Fixed-decimal number, or an em dash when the value is absent. */
export function fmt(value, decimals = 4) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '&mdash;';
    }
    return Number(value).toFixed(decimals);
}

/** Signed number: the sign of a centerline error tells the operator which way to go. */
export function signed(value, decimals = 4) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '&mdash;';
    }
    const number = Number(value);
    return (number >= 0 ? '+' : '') + number.toFixed(decimals);
}

/** Millimetres rendered as microns, for values a machinist thinks of in um. */
export function microns(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '&mdash;';
    }
    return `${(Number(value) * 1000).toFixed(1)} &micro;m`;
}

export function gradeClass(grade) {
    return GRADE_CLASS[grade] || 'text-white/40';
}

export function gradeBadge(grade) {
    return GRADE_BADGE[grade] || 'bg-white/5 text-white/40 border border-white/10';
}

/**
 * One table row per trial.
 *
 * Column groups, left to right: identity, machine base, master data, the five
 * readings, then derived values.  The base and tool output sit next to the
 * readings on purpose -- they are what make those readings interpretable, and
 * hiding them in a separate panel is what made the old flow confusing.
 */
export function trialRow(record) {
    const machine = record.machine || {};
    const master = record.master || {};
    const readings = record.readings || {};
    const derived = record.derived || {};
    const quality = record.quality || {};
    const passed = quality.acceptable === true;

    const failedGates = (quality.gates || [])
        .filter((gate) => !gate.pass)
        .map((gate) => gate.name.replace(/_/g, ' '));

    const title = failedGates.length
        ? `Failed: ${failedGates.join(', ')}`
        : 'All quality gates passed';
    
    // Only show TZ/AY/AZ if they were provided
    const hasMaster = master.TZ !== null && master.TZ !== undefined;
    const masterCells = hasMaster ? `
    <td class="group-edge text-white/60">${fmt(master.TZ, 3)}</td>
    <td class="text-white/60">${fmt(master.AY, 3)}</td>
    <td class="text-white/60">${fmt(master.AZ, 3)}</td>` : '';

    return `
<tr id="trial-row-${record.index}" data-index="${record.index}"
    class="${passed ? 'row-pass' : 'row-fail'}">
    <td class="text-white/40">${record.index}</td>
    <td class="text-white/50 text-left" style="text-align:left">${escapeHtml(record.label || '')}</td>
    <td class="text-white/60">${record.g_value === null || record.g_value === undefined ? '&mdash;' : fmt(record.g_value, 3)}</td>

    <td class="group-edge text-white/60">${fmt(machine.x, 3)}</td>
    <td class="text-white/60">${fmt(machine.y, 3)}</td>
    <td class="text-white/60">${fmt(machine.z, 3)}</td>

    ${masterCells}

    <td class="group-edge text-white/70">${fmt(readings.tool_output, 3)}</td>
    <td class="text-white/70">${fmt(readings.A1, 3)}</td>
    <td class="text-white/70">${fmt(readings.A2, 3)}</td>
    <td class="text-white/70">${fmt(readings.B1, 3)}</td>
    <td class="text-white/70">${fmt(readings.B2, 3)}</td>

    <td class="group-edge font-medium ${passed ? 'text-emerald-400' : 'text-white/80'}">${signed(derived.centerline)}</td>
    <td class="text-white/60">${fmt(derived.variance, 3)}</td>
    <td title="${escapeHtml(title)}">
        <span class="badge ${gradeBadge(quality.grade)}">${escapeHtml(quality.grade || '?')}</span>
    </td>
    <td>
        <div class="flex justify-end gap-2">
            <button type="button" data-action="edit" data-index="${record.index}"
                class="text-xs bg-white/10 hover:bg-white/20 border border-white/10 rounded-full px-3 py-1 transition-all"
                aria-label="Edit trial ${record.index}">Edit</button>
            <button type="button" data-action="delete" data-index="${record.index}"
                class="text-xs bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 text-red-300 rounded-full px-3 py-1 transition-all"
                aria-label="Delete trial ${record.index}">Delete</button>
        </div>
    </td>
</tr>`;
}

/**
 * Deviation chart.
 *
 * Bars are scaled against a fixed reference that includes the tolerance limit,
 * not against the worst trial. The old chart normalised to the largest value, so
 * a run where everything was within 2 um looked identical to one spanning half a
 * millimetre. A visible tolerance line makes the scale meaningful.
 */
export function deviationChart(trend, limit) {
    if (!trend.length) {
        return '<p class="text-white/40 text-sm">No trials yet.</p>';
    }

    const deviations = trend.map((t) => Math.abs(Number(t.centerline) || 0));
    const scale = Math.max(...deviations, limit * 2, 1e-6);
    const best = trend.reduce(
        (winner, candidate) =>
            Math.abs(Number(candidate.centerline) || Infinity) <
            Math.abs(Number(winner.centerline) || Infinity)
                ? candidate
                : winner,
        trend[0]
    );
    const limitPct = Math.min(100, (limit / scale) * 100);

    const rows = trend
        .map((trial) => {
            const deviation = Math.abs(Number(trial.centerline) || 0);
            const pct = Math.min(100, (deviation / scale) * 100);
            const isBest = trial.index === best.index;
            const within = deviation <= limit;
            return `
<div class="flex items-center gap-4">
    <span class="w-10 text-right mono text-xs ${isBest ? 'text-emerald-400' : 'text-white/40'}">#${trial.index}</span>
    <span class="w-14 text-right mono text-xs text-white/40">${trial.g_value === null || trial.g_value === undefined ? '&mdash;' : fmt(trial.g_value, 2)}</span>
    <div class="bar-track">
        <div class="bar-fill ${isBest ? 'is-best' : ''}" style="width:${Math.max(pct, 1.5)}%"></div>
        <div class="bar-limit" style="left:${limitPct}%" title="Tolerance ${limit} mm"></div>
    </div>
    <span class="w-24 text-right mono text-xs ${within ? 'text-emerald-400' : 'text-white/50'}">${signed(trial.centerline)}</span>
    <span class="w-20 text-right text-[10px] uppercase tracking-wider ${gradeClass(trial.grade)}">${escapeHtml(trial.grade || '')}</span>
</div>`;
        })
        .join('');

    return `
<div class="space-y-3">
    ${rows}
    <p class="text-xs text-white/30 pt-2">
        Bar length is distance from a centred axis; shorter is better.
        The amber line marks the ${limit} mm tolerance.
    </p>
</div>`;
}

/** Per-gate pass/fail table. Every gate that affects the grade is shown. */
export function gatesPanel(quality) {
    const gates = quality.gates || [];
    if (!gates.length) return '';

    const rows = gates
        .map(
            (gate) => `
<div class="flex items-center justify-between gap-4 py-2 border-b border-white/5">
    <span class="text-sm text-white/60 capitalize">${escapeHtml(gate.name.replace(/_/g, ' '))}</span>
    <div class="flex items-center gap-4">
        <span class="mono text-sm ${gate.pass ? 'text-emerald-400' : 'text-red-400'}">${fmt(gate.value)}</span>
        <span class="text-xs text-white/30">limit ${fmt(gate.limit, 3)}</span>
        <span class="badge ${gate.pass ? 'bg-emerald-500/10 text-emerald-400' : 'bg-red-500/10 text-red-400'}">
            ${gate.pass ? 'pass' : 'fail'}
        </span>
    </div>
</div>`
        )
        .join('');

    return `
<div>
    <p class="field-label mb-2">Quality gates &mdash; ${quality.gates_passed}/${quality.gates_total} passed</p>
    ${rows}
</div>`;
}

/**
 * Result card for one evaluated trial.
 *
 * Leads with the instruction, not the numbers. An operator needs to know what
 * to do at the machine; the metrics are supporting evidence underneath.
 */
export function resultCard(payload) {
    const derived = payload.derived || {};
    const quality = payload.quality || {};
    const correction = payload.correction || {};
    const guidance = payload.guidance || {};
    const stored = payload.stored;

    const accent = guidance.converged
        ? 'from-emerald-500/10 to-emerald-600/5 border-emerald-500/20'
        : guidance.action === 're-probe'
          ? 'from-yellow-500/10 to-yellow-600/5 border-yellow-500/20'
          : 'from-sky-500/10 to-sky-600/5 border-sky-500/20';

    const delta = correction.delta || {};
    const next = correction.next_master || {};
    const changed = Object.keys(delta).filter((key) => Math.abs(delta[key]) > 1e-9);

    const correctionBlock = `
<div class="space-y-4">
    <div class="flex items-baseline gap-3">
        <span class="badge bg-sky-500/10 text-sky-400 border border-sky-500/20">Calculated Correction</span>
        <p class="text-xs text-white/40">Apply these adjustments to machine parameters</p>
    </div>
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        ${['TZ', 'AY', 'AZ']
            .map((key) => {
                const value = delta[key] || 0;
                const active = Math.abs(value) > 1e-9;
                return `
<div class="bg-white/5 rounded-2xl p-5 border ${active ? 'border-sky-500/25' : 'border-white/5'}">
    <p class="field-label mb-2">${key} ${active ? '→ ' + fmt(next[key], 4) : ''}</p>
    <p class="mono text-3xl font-bold ${active ? 'text-sky-400' : 'text-white/30'}">
        ${active ? signed(value) : '—'}
    </p>
    <p class="text-xs mt-1 ${active ? 'text-sky-300' : 'text-white/25'}">
        ${active ? 'mm adjustment needed' : 'no change required'}
    </p>
</div>`;
            })
            .join('')}
    </div>
</div>`;

    const rationale = (correction.rationale || [])
        .map((line) => `<li class="text-sm text-white/50 leading-relaxed">${escapeHtml(line)}</li>`)
        .join('');

    const notes = (payload.notes || [])
        .map(
            (note) => `
<li class="text-sm text-yellow-200/70 leading-relaxed">${escapeHtml(note)}</li>`
        )
        .join('');

    return `
<div class="bezel animate-fade-in-up">
  <div class="bezel-inner p-8 md:p-10 space-y-8">

    <div class="flex items-start justify-between gap-4 flex-wrap">
        <div>
            <span class="badge ${stored ? 'bg-emerald-500/10 text-emerald-400' : 'bg-white/5 text-white/50'}">
                ${stored ? `Recorded as trial ${payload.trial_count}` : 'Preview only, not recorded'}
            </span>
        </div>
        <span class="badge ${gradeBadge(quality.grade)}">${escapeHtml(quality.grade || '')}</span>
    </div>

    <div class="bg-gradient-to-br ${accent} border rounded-3xl p-6 md:p-8 space-y-2">
        <p class="field-label">Next step</p>
        <p class="text-2xl md:text-3xl font-semibold tracking-tight">${escapeHtml(guidance.headline || '')}</p>
        <p class="text-white/60 leading-relaxed">${escapeHtml(guidance.detail || '')}</p>
    </div>

    ${correctionBlock}

    <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div>
            <p class="field-label">Centerline error</p>
            <p class="mono text-3xl ${quality.centerline_within_target ? 'text-emerald-400' : 'text-white'}">${signed(derived.centerline)}</p>
            <p class="text-xs text-white/40 mt-1">${microns(derived.centerline)} &middot; (B1 &minus; A2) / 2</p>
        </div>
        <div>
            <p class="field-label">Reading spread</p>
            <p class="mono text-3xl text-white/80">${fmt(derived.variance, 3)}</p>
            <p class="text-xs text-white/40 mt-1">max &minus; min of A1, A2, B1, B2</p>
        </div>
        <div>
            <p class="field-label">Zero drift</p>
            <p class="mono text-3xl text-white/80">${fmt(derived.drift, 3)}</p>
            <p class="text-xs text-white/40 mt-1">|B2 &minus; A1|, same station</p>
        </div>
    </div>

    ${gatesPanel(quality)}

    ${rationale ? `<div><p class="field-label mb-3">Why these numbers</p><ul class="space-y-2">${rationale}</ul></div>` : ''}
    ${notes ? `<div><p class="field-label mb-3">Worth checking</p><ul class="space-y-2">${notes}</ul></div>` : ''}

  </div>
</div>`;
}

/** Whole-run summary: convergence state, best round, base stability. */
export function runSummary(run) {
    if (!run || !run.trial_count) return '';

    const best = run.best || {};
    const stability = run.base_stability || {};

    return `
<div class="grid grid-cols-1 md:grid-cols-4 gap-4">
    <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
        <p class="field-label">Trials recorded</p>
        <p class="mono text-2xl text-white">${run.trial_count}</p>
        <p class="text-xs text-white/30 mt-1">no limit</p>
    </div>
    <div class="bg-white/5 rounded-2xl p-5 border ${run.converged ? 'border-emerald-500/25' : 'border-white/10'}">
        <p class="field-label">State</p>
        <p class="text-lg ${run.converged ? 'text-emerald-400' : 'text-yellow-400'}">
            ${run.converged ? 'Within tolerance' : 'Not converged'}
        </p>
    </div>
    <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
        <p class="field-label">Best trial</p>
        <p class="mono text-2xl text-white">${best.index ? `#${best.index}` : '&mdash;'}</p>
        <p class="text-xs text-white/30 mt-1">${signed(best.centerline)} mm</p>
    </div>
    <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
        <p class="field-label">Base spread</p>
        <p class="mono text-2xl text-white">${fmt(stability.max_spread, 3)}</p>
        <p class="text-xs text-white/30 mt-1">across all trials</p>
    </div>
</div>
<p class="text-white/50 text-sm leading-relaxed">${escapeHtml(run.summary || '')}</p>`;
}

/**
 * The answer panel: the fitted master data, with honest error bars.
 *
 * Deliberately leads with the value the operator has to key into the control,
 * then the uncertainty, then the diagnostics. A bare number with no interval is
 * what let the old flow look confident on three sloppy rounds.
 */
export function estimatePanel(payload) {
    const estimate = payload?.estimate;
    if (!estimate) return '';

    const order = ['TZ', 'AY', 'AZ'];
    const labels = {
        TZ: 'Part kinematics Z reference',
        AY: 'Rotary centerline Y',
        AZ: 'Rotary centerline Z',
    };

    const inflated = estimate.validation?.consistency?.inflated === true;

    // Risk 2: uncertainty floor annotation.
    // When residuals are all zero (e.g. duplicate rounds), the computed SE
    // collapses to 0.0 and the server raises it to the instrument floor.
    // Showing "+/-0.000" would present a 300 µm error as exact, so we replace
    // it with a "< floor" label that matches the page typography.
    const floorData = estimate.validation?.uncertainty_floor;
    const flooredAxes = new Set(floorData?.floored ? (floorData.axes || []) : []);
    const floorUm = floorData?.floor_um;

    const cards = order.map((name) => {
        const value = estimate.master?.[name];
        const err = estimate.standard_error?.[name];
        const externalErr = estimate.standard_error_external?.[name];
        const interval = estimate.interval95?.[name] || [];
        const delta = estimate.delta?.[name];
        const observable = estimate.observable?.[name] !== false;
        const finite = Number.isFinite(Number(interval[0])) && Number.isFinite(Number(interval[1]));

        // Determine whether to render this axis's SE as a floor annotation.
        const axisFloored = flooredAxes.has(name);

        // A value that would print as all-zeros at 4 dp (i.e. |v| < 5e-5) and
        // is NOT genuinely zero should also be flagged if the axis is floored.
        const errNum = Number(err);
        const errIsZeroDisplay = Number.isFinite(errNum) && Number(errNum.toFixed(4)) === 0;
        const showFloor = axisFloored || errIsZeroDisplay;

        // Render the SE cell: either the floor annotation or the normal number.
        const seDisplay = showFloor
            ? `<span class="mono text-yellow-300 text-[11px]"
                   title="${floorUm != null ? `instrument floor: ${floorUm} µm` : 'at instrument floor'}"
                   aria-label="uncertainty at instrument floor${floorUm != null ? ', ' + floorUm + ' µm' : ''}">
                   &lt; floor${floorUm != null ? ` <span class="text-white/40">(${Number(floorUm).toFixed(1)}&nbsp;&micro;m)</span>` : ''}
               </span>`
            : `<span class="mono text-white/70">&plusmn;${fmt(err)}</span>
               ${Number.isFinite(errNum) ? `<span class="text-white/30">(${microns(err)})</span>` : ''}`;

        return `
<div class="bg-white/5 rounded-2xl p-6 border ${observable ? 'border-sky-500/25' : 'border-yellow-500/30'}">
    <div class="flex items-baseline justify-between mb-2">
        <p class="mono text-sm text-sky-400">${name}</p>
        ${observable ? '' : '<span class="badge bg-yellow-500/10 text-yellow-400 border border-yellow-500/20">not observable</span>'}
    </div>
    <!-- fmt, not signed: the minus sign is carried through (that is the whole
         point of accepting signed master data) but no "+" is prepended, because a
         number input silently rejects a leading plus and this value gets copied
         straight into the adjust boxes and the control. -->
    <p class="mono text-3xl text-white leading-none mb-2">${fmt(value)}</p>
    <p class="text-xs text-white/40 mb-3">${escapeHtml(labels[name])}</p>
    <div class="space-y-1 text-xs">
        <p class="text-white/50">
            Standard error ${seDisplay}
        </p>
        ${
            // When the rounds disagree with each other, the internal error bar
            // understates the real uncertainty. Showing only the tight number is
            // what made this tool claim 3 micron confidence on rounds that
            // differed by 250 microns, so the widened figure is shown right here
            // rather than being left to the validation section further down.
            inflated
                ? `<p class="text-white/50">
            Widened for disagreement
            <span class="mono text-yellow-300">&plusmn;${fmt(externalErr)}</span>
            ${Number.isFinite(Number(externalErr)) ? `<span class="text-white/30">(${microns(externalErr)})</span>` : ''}
        </p>`
                : ''
        }
        <p class="text-white/50">
            95% interval
            <span class="mono text-white/70">${finite ? `${fmt(interval[0])} &hellip; ${fmt(interval[1])}` : 'needs a 4th test case'}</span>
        </p>
        <p class="text-white/50">
            Change from loaded <span class="mono ${Math.abs(Number(delta) || 0) > 1e-9 ? 'text-amber-300' : 'text-white/40'}">${signed(delta)}</span> mm
        </p>
    </div>
</div>`;
    }).join('');

    const notes = (estimate.notes || []).map(
        (note) => `<li class="text-sm text-white/50 leading-relaxed">${escapeHtml(note)}</li>`
    ).join('');

    const caseRows = (estimate.per_case || []).map((entry) => {
        const weight = Number(entry.weight);
        const trusted = !(weight < 0.999);
        return `
<tr class="${entry.outlier ? 'bg-red-500/5' : ''}">
    <td class="py-2 px-3 mono text-white/70">#${entry.position}</td>
    <td class="py-2 px-3 mono text-white/50">${fmt(entry.modes?.common)}</td>
    <td class="py-2 px-3 mono text-white/50">${signed(entry.modes?.differential)}</td>
    <td class="py-2 px-3 mono text-white/50">${signed(entry.modes?.symmetry)}</td>
    <td class="py-2 px-3 mono text-white/50">${fmt(entry.modes?.drift)}</td>
    <td class="py-2 px-3 mono ${trusted ? 'text-emerald-400/70' : 'text-yellow-400'}">${fmt(weight, 2)}</td>
    <td class="py-2 px-3">
        ${entry.outlier
            ? '<span class="badge bg-red-500/10 text-red-300 border border-red-500/20">check this row</span>'
            : '<span class="text-white/30 text-xs">ok</span>'}
    </td>
</tr>`;
    }).join('');

    return `
<div class="space-y-8">
    <div>
        <p class="field-label mb-1">The answer</p>
        <h3 class="text-2xl text-white mb-1">Estimated master data</h3>
        <p class="text-sm text-white/50">
            Fitted from ${estimate.test_cases_used} test case(s) &middot;
            ${estimate.observations} observation equations &middot;
            ${estimate.degrees_of_freedom} degree(s) of freedom.
            Key these values into the control.
        </p>
    </div>

    <div class="grid md:grid-cols-3 gap-4">${cards}</div>

    <div class="grid sm:grid-cols-3 gap-4">
        <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
            <p class="field-label">Fit residual (RMSE)</p>
            <p class="mono text-2xl text-white">${fmt(estimate.rmse)}</p>
            <p class="text-xs text-white/30 mt-1">mm &middot; lower is a tighter fit</p>
        </div>
        <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
            <p class="field-label">Worst single residual</p>
            <p class="mono text-2xl text-white">${fmt(estimate.max_abs_residual)}</p>
            <p class="text-xs text-white/30 mt-1">mm &middot; across all rows</p>
        </div>
        <div class="bg-white/5 rounded-2xl p-5 border ${estimate.inconsistent ? 'border-yellow-500/30' : 'border-white/10'}">
            <p class="field-label">Flagged rows</p>
            <p class="mono text-2xl ${estimate.inconsistent || (estimate.outliers || []).length ? 'text-yellow-400' : 'text-white'}">
                ${estimate.inconsistent ? 'set' : (estimate.outliers || []).length}
            </p>
            <p class="text-xs text-white/30 mt-1">
                ${estimate.inconsistent
                    ? 'rounds disagree with each other'
                    : 'robust Huber reweighting'}
            </p>
        </div>
    </div>

    ${estimate.inconsistent ? `
    <div class="bg-yellow-500/5 border border-yellow-500/25 rounded-2xl p-6">
        <p class="badge bg-yellow-500/10 text-yellow-400 border border-yellow-500/20 mb-3">
            Check the data set, not one row
        </p>
        <p class="text-sm text-white/60 leading-relaxed">
            Most of these rounds disagree with each other by more than their own
            repeatability, so no single row can be singled out. The usual cause is
            the loaded master data moving between rounds by more than the readings
            moved &mdash; which means the readings are not responding to the
            parameter being adjusted. The fitted values below are still the best
            estimate from what was entered, but treat them as provisional.
        </p>
    </div>` : ''}

    ${caseRows ? `
    <div>
        <p class="field-label mb-3">Per test case &mdash; how each row was decomposed and weighted</p>
        <div class="overflow-x-auto">
            <table class="w-full text-sm">
                <thead>
                    <tr class="text-white/40 text-xs border-b border-white/10">
                        <th class="text-left py-2 px-3 font-medium">Case</th>
                        <th class="text-left py-2 px-3 font-medium">Common &rarr; TZ</th>
                        <th class="text-left py-2 px-3 font-medium">Differential &rarr; AZ</th>
                        <th class="text-left py-2 px-3 font-medium">Symmetry &rarr; AY</th>
                        <th class="text-left py-2 px-3 font-medium">Drift (noise)</th>
                        <th class="text-left py-2 px-3 font-medium">Weight</th>
                        <th class="text-left py-2 px-3 font-medium">Status</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5">${caseRows}</tbody>
            </table>
        </div>
    </div>` : ''}

    ${notes ? `
    <div class="bg-white/5 rounded-2xl p-6 border border-white/10">
        <p class="field-label mb-3">Worth knowing</p>
        <ul class="space-y-2 list-disc list-inside">${notes}</ul>
    </div>` : ''}

    <p class="text-xs text-white/30 leading-relaxed">
        Method: ${escapeHtml(estimate.method || '')}.
        Each test case contributes three observation equations, one per orthogonal reading mode.
        Rounds whose zero station (A1 vs B2) repeats poorly are weighted down automatically.
    </p>
</div>`;
}
