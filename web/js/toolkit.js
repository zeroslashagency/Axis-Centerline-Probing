/**
 * Measurement toolkit: the four conversions a machinist does on paper.
 *
 * WHY IT LIVES IN THE BROWSER
 * ---------------------------
 * These are one-line conversions. A round trip to the server for "how many thou
 * is 0.012 mm" would be slower than the operator's own mental arithmetic, and the
 * toolkit has to work while the API is down. What it does NOT own is the
 * conventions: the divisors and coverage factors arrive from the server in
 * `payload.toolkit` so the toolkit and the fit cannot disagree about what
 * repeatability means. The defaults below are only a fallback for a cold page.
 *
 * WHAT IS IN HERE, AND WHY EACH ONE
 * ---------------------------------
 *   Units        mm / µm / inch / thou. The control speaks mm, the print may
 *                speak thou, the indicator face speaks µm. Getting this wrong by
 *                a factor of 25.4 is the single most common shop-floor slip.
 *
 *   TIR ↔ radial A dial sweep reads TOTAL indicator reading, which is a
 *                diameter. A centreline offset is a radius. Half of TIR, always
 *                — and the panel says so out loud, because reporting TIR as a
 *                centreline error doubles the correction.
 *
 *   Repeatability From two readings at the same station: sigma = |B2 − A1| / √2,
 *                because the difference of two draws of the same noise process
 *                has √2 times its spread. Then 2σ (95% containment) and 6σ
 *                (capability spread).
 *
 *   Tolerance    Deviation, remaining margin, pass/fail. Trivial arithmetic that
 *                is nonetheless worth a box, because the margin is what decides
 *                whether to touch the machine again.
 *
 *   Uncertainty  Root-sum-square of independent components, with the
 *                Welch–Satterthwaite effective degrees of freedom. This is the
 *                GUM combination rule; it is here so an operator can ask "if the
 *                indicator is 2 µm and the setup is 4 µm, what do I actually
 *                have" without opening a spreadsheet.
 *
 * Conventions follow ISO 230-1/230-7 practice and the GUM (JCGM 100:2008) for
 * the combined uncertainty.
 */

import { escapeHtml } from './render.js';

/** Server-supplied conventions, with a cold-start fallback. */
export const DEFAULT_CONVENTIONS = {
    units: { mm: 1, um: 1000, inch: 1 / 25.4, thou: 1000 / 25.4 },
    tir_to_radial: 0.5,
    repeatability_divisor: Math.SQRT2,
    coverage_k95: 2,
    capability_sigma: 6,
    sigma_floor_mm: 0.001,
};

const UNIT_LABELS = { mm: 'mm', um: 'µm', inch: 'in', thou: 'thou' };

/**
 * Display order, fixed here rather than taken from the conventions object.
 *
 * Flask serialises dictionaries with sorted keys, so reading the order off the
 * server's JSON put the list in alphabetical order -- "in, mm, thou, µm" -- which
 * is not how anyone reads a conversion table. Metric first, then imperial.
 */
const UNIT_ORDER = ['mm', 'um', 'inch', 'thou'];

/** The units to show, in reading order, limited to what the conventions define. */
function unitList(conventions) {
    const units = conventions.units || DEFAULT_CONVENTIONS.units;
    const ordered = UNIT_ORDER.filter((unit) => unit in units);
    const extra = Object.keys(units).filter((unit) => !UNIT_ORDER.includes(unit));
    return [...ordered, ...extra];
}

/** Parse a user-typed number without treating an empty box as zero. */
function parse(value) {
    if (value === null || value === undefined) return null;
    const text = String(value).trim();
    if (!text) return null;
    const number = Number(text);
    return Number.isFinite(number) ? number : null;
}

/**
 * Convert between mm, microns, inches and thou.
 *
 * Everything routes through mm rather than converting pairwise: with four units
 * that is 4 factors instead of 12, and a wrong pairwise factor is invisible until
 * someone scraps a part.
 */
export function convert(value, from, to, conventions = DEFAULT_CONVENTIONS) {
    const units = conventions.units || DEFAULT_CONVENTIONS.units;
    if (!(from in units) || !(to in units)) return null;
    const number = parse(value);
    if (number === null) return null;
    const millimetres = number / units[from];
    return millimetres * units[to];
}

/** All four units for one input, so the operator reads instead of converting. */
export function convertAll(value, from, conventions = DEFAULT_CONVENTIONS) {
    const result = {};
    unitList(conventions).forEach((unit) => {
        result[unit] = convert(value, from, unit, conventions);
    });
    return result;
}

/** TIR is a diameter, a centreline offset is a radius. */
export function tirToRadial(tir, conventions = DEFAULT_CONVENTIONS) {
    const number = parse(tir);
    if (number === null) return null;
    return number * (conventions.tir_to_radial ?? 0.5);
}

export function radialToTir(radial, conventions = DEFAULT_CONVENTIONS) {
    const number = parse(radial);
    if (number === null) return null;
    const factor = conventions.tir_to_radial ?? 0.5;
    return factor === 0 ? null : number / factor;
}

/**
 * Repeatability from a repeated station.
 *
 * The two readings are the same station probed twice, so their difference carries
 * √2 times the single-reading noise. Dividing by √2 recovers the sigma of one
 * reading, which is the number that belongs in an uncertainty budget.
 */
export function repeatability(first, second, conventions = DEFAULT_CONVENTIONS) {
    const a = parse(first);
    const b = parse(second);
    if (a === null || b === null) return null;

    const divisor = conventions.repeatability_divisor || Math.SQRT2;
    const difference = b - a;
    const sigma = Math.abs(difference) / divisor;
    const floor = conventions.sigma_floor_mm ?? 0.001;

    return {
        difference,
        sigma,
        // An indicator cannot resolve below its own division, so a sigma under the
        // floor is a reporting artefact rather than a measurement.
        sigma_effective: Math.max(sigma, floor),
        below_resolution: sigma < floor,
        band95: (conventions.coverage_k95 ?? 2) * sigma,
        capability: (conventions.capability_sigma ?? 6) * sigma,
    };
}

/** Deviation from nominal against a tolerance, with the margin that is left. */
export function toleranceCheck(measured, nominal, tolerance) {
    const m = parse(measured);
    const n = parse(nominal);
    const t = parse(tolerance);
    if (m === null || n === null || t === null || t <= 0) return null;

    const deviation = m - n;
    const margin = t - Math.abs(deviation);
    return {
        deviation,
        margin,
        used: Math.abs(deviation) / t,
        pass: Math.abs(deviation) <= t,
    };
}

/**
 * Combined standard uncertainty of independent components (GUM, JCGM 100:2008).
 *
 *     u_c = sqrt(sum u_i^2)
 *
 * with Welch–Satterthwaite effective degrees of freedom
 *
 *     nu_eff = u_c^4 / sum(u_i^4 / nu_i)
 *
 * so the expanded uncertainty uses an honest coverage factor rather than
 * assuming an infinite sample.
 */
export function combineUncertainty(components, conventions = DEFAULT_CONVENTIONS) {
    const usable = (components || [])
        .map((entry) => ({
            label: entry.label || '',
            value: parse(entry.value),
            dof: parse(entry.dof),
        }))
        .filter((entry) => entry.value !== null && entry.value > 0);

    if (!usable.length) return null;

    const combined = Math.sqrt(usable.reduce((sum, entry) => sum + entry.value ** 2, 0));

    const withDof = usable.filter((entry) => entry.dof !== null && entry.dof > 0);
    let dofEffective = null;
    if (withDof.length === usable.length) {
        const denominator = usable.reduce(
            (sum, entry) => sum + entry.value ** 4 / entry.dof,
            0
        );
        if (denominator > 0) dofEffective = combined ** 4 / denominator;
    }

    const k = conventions.coverage_k95 ?? 2;
    return {
        components: usable,
        combined,
        expanded: k * combined,
        coverage: k,
        dof_effective: dofEffective,
        // Which component dominates: the useful answer, because it says what to
        // improve. Halving the largest term beats halving the other three.
        dominant: usable.reduce((worst, entry) => (entry.value > worst.value ? entry : worst)),
    };
}

/** Format a millimetre value for display in the toolkit. */
function show(value, decimals = 4) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
        return '&mdash;';
    }
    return Number(value).toFixed(decimals);
}

const inputClass =
    'bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white w-full ' +
    'mono focus:border-white/30 focus:outline-none transition-colors';

function field(label, id, { placeholder = '', hint = '', step = '0.0001' } = {}) {
    return `
<label class="block space-y-1">
    <span class="field-label">${escapeHtml(label)}</span>
    <input id="${id}" type="number" step="${step}" placeholder="${escapeHtml(placeholder)}"
           class="${inputClass}" data-toolkit-input>
    ${hint ? `<span class="block text-[10px] text-white/25">${escapeHtml(hint)}</span>` : ''}
</label>`;
}

/**
 * The toolkit markup.
 *
 * Rendered once and then updated in place by `refreshToolkit`, so typing never
 * rebuilds the DOM and never loses focus mid-keystroke.
 */
export function toolkitPanel(conventions = DEFAULT_CONVENTIONS) {
    const unitOptions = unitList(conventions)
        .map(
            (unit) =>
                `<option value="${unit}">${escapeHtml(UNIT_LABELS[unit] || unit)}</option>`
        )
        .join('');

    return `
<div class="space-y-6" data-toolkit>
    <div>
        <p class="field-label mb-1">Toolkit</p>
        <h3 class="text-xl text-white">Measurement helpers</h3>
        <p class="text-sm text-white/50 mt-1">
            Local arithmetic, no round trip. The conventions come from the same source as the fit.
        </p>
    </div>

    <div class="grid md:grid-cols-2 gap-4">

        <div class="bg-white/5 rounded-2xl p-5 border border-white/10 space-y-3">
            <p class="text-sm text-white/70">Units</p>
            <div class="grid grid-cols-[1fr_auto] gap-3 items-end">
                ${field('Value', 'tk-unit-value', { placeholder: '0.0120' })}
                <label class="block space-y-1">
                    <span class="field-label">From</span>
                    <select id="tk-unit-from" class="${inputClass}" data-toolkit-input>${unitOptions}</select>
                </label>
            </div>
            <dl id="tk-unit-out" class="grid grid-cols-2 gap-2 text-xs"></dl>
        </div>

        <div class="bg-white/5 rounded-2xl p-5 border border-white/10 space-y-3">
            <p class="text-sm text-white/70">TIR and radial</p>
            ${field('Total indicator reading (mm)', 'tk-tir', { placeholder: '0.0240' })}
            <p id="tk-tir-out" class="text-sm text-white/60 mono"></p>
            <p class="text-[10px] text-white/25 leading-relaxed">
                A sweep reads across the diameter. A centreline offset is the radius, so it is
                always half. Reporting TIR as the centreline error doubles the correction.
            </p>
        </div>

        <div class="bg-white/5 rounded-2xl p-5 border border-white/10 space-y-3">
            <p class="text-sm text-white/70">Repeatability from a repeated station</p>
            <div class="grid grid-cols-2 gap-3">
                ${field('A1 (first, mm)', 'tk-rep-a', { placeholder: '0.0000' })}
                ${field('B2 (repeat, mm)', 'tk-rep-b', { placeholder: '0.0020' })}
            </div>
            <dl id="tk-rep-out" class="space-y-1 text-xs"></dl>
        </div>

        <div class="bg-white/5 rounded-2xl p-5 border border-white/10 space-y-3">
            <p class="text-sm text-white/70">Tolerance check</p>
            <div class="grid grid-cols-3 gap-3">
                ${field('Measured', 'tk-tol-measured', { placeholder: '407.5120' })}
                ${field('Nominal', 'tk-tol-nominal', { placeholder: '407.5000' })}
                ${field('Tolerance ±', 'tk-tol-limit', { placeholder: '0.0100' })}
            </div>
            <p id="tk-tol-out" class="text-sm mono"></p>
        </div>

        <div class="bg-white/5 rounded-2xl p-5 border border-white/10 space-y-3 md:col-span-2">
            <p class="text-sm text-white/70">Uncertainty budget</p>
            <p class="text-[10px] text-white/25 leading-relaxed">
                Independent components combine as a root sum of squares, not by adding.
                Degrees of freedom are optional; supply all of them to get the
                Welch&ndash;Satterthwaite effective value.
            </p>
            <div class="grid sm:grid-cols-3 gap-3">
                <div class="space-y-3">
                    ${field('Indicator (mm)', 'tk-unc-1', { placeholder: '0.0020' })}
                    ${field('dof', 'tk-unc-1-dof', { placeholder: '9', step: '1' })}
                </div>
                <div class="space-y-3">
                    ${field('Setup (mm)', 'tk-unc-2', { placeholder: '0.0040' })}
                    ${field('dof', 'tk-unc-2-dof', { placeholder: '4', step: '1' })}
                </div>
                <div class="space-y-3">
                    ${field('Thermal (mm)', 'tk-unc-3', { placeholder: '0.0030' })}
                    ${field('dof', 'tk-unc-3-dof', { placeholder: '4', step: '1' })}
                </div>
            </div>
            <dl id="tk-unc-out" class="grid sm:grid-cols-2 gap-2 text-xs"></dl>
        </div>

    </div>
</div>`;
}

function definition(term, value, tone = 'text-white/70') {
    return `<div class="flex items-baseline justify-between gap-3">
        <dt class="text-white/40">${term}</dt>
        <dd class="mono ${tone}">${value}</dd>
    </div>`;
}

/**
 * Recompute every toolkit output from whatever is currently typed.
 *
 * One function for all five boxes: they are cheap, and a single entry point means
 * an input can never be wired to the wrong recalculation.
 */
export function refreshToolkit(doc, conventions = DEFAULT_CONVENTIONS) {
    const read = (id) => {
        const node = doc.getElementById(id);
        return node ? node.value : '';
    };
    const write = (id, html) => {
        const node = doc.getElementById(id);
        if (node) node.innerHTML = html;
    };

    // -- units ------------------------------------------------------------- #
    const from = read('tk-unit-from') || 'mm';
    const converted = convertAll(read('tk-unit-value'), from, conventions);
    write(
        'tk-unit-out',
        unitList(conventions)
            .map((unit) =>
                definition(
                    escapeHtml(UNIT_LABELS[unit] || unit),
                    // Microns and thou are read as whole-ish numbers; mm and
                    // inches need the decimals a machinist actually keys in.
                    show(converted[unit], unit === 'um' || unit === 'thou' ? 2 : 5)
                )
            )
            .join('')
    );

    // -- TIR --------------------------------------------------------------- #
    const radial = tirToRadial(read('tk-tir'), conventions);
    write(
        'tk-tir-out',
        radial === null
            ? '<span class="text-white/30">Enter a sweep reading.</span>'
            : `radial offset <span class="text-white">${show(radial)}</span> mm
               <span class="text-white/40">(${show(radial * 1000, 1)} µm)</span>`
    );

    // -- repeatability ----------------------------------------------------- #
    const rep = repeatability(read('tk-rep-a'), read('tk-rep-b'), conventions);
    write(
        'tk-rep-out',
        rep === null
            ? '<div class="text-white/30">Enter both readings.</div>'
            : definition('difference', `${show(rep.difference)} mm`) +
                  definition(
                      'sigma (÷√2)',
                      `${show(rep.sigma)} mm`,
                      rep.below_resolution ? 'text-white/40' : 'text-white/70'
                  ) +
                  definition('95% band (2σ)', `${show(rep.band95)} mm`) +
                  definition('capability (6σ)', `${show(rep.capability)} mm`) +
                  (rep.below_resolution
                      ? `<p class="text-[10px] text-white/30 pt-1">
                            Below the indicator resolution, so treat
                            ${show(conventions.sigma_floor_mm ?? 0.001)} mm as the floor.
                         </p>`
                      : '')
    );

    // -- tolerance --------------------------------------------------------- #
    const tolerance = toleranceCheck(
        read('tk-tol-measured'),
        read('tk-tol-nominal'),
        read('tk-tol-limit')
    );
    write(
        'tk-tol-out',
        tolerance === null
            ? '<span class="text-white/30">Enter measured, nominal and tolerance.</span>'
            : `<span class="${tolerance.pass ? 'text-emerald-400' : 'text-red-400'}">
                   ${tolerance.pass ? 'PASS' : 'FAIL'}
               </span>
               <span class="text-white/50">deviation</span>
               <span class="text-white">${show(tolerance.deviation)}</span>
               <span class="text-white/50">mm, margin</span>
               <span class="${tolerance.margin >= 0 ? 'text-white' : 'text-red-400'}">${show(tolerance.margin)}</span>
               <span class="text-white/50">mm, ${(tolerance.used * 100).toFixed(0)}% of band used</span>`
    );

    // -- uncertainty ------------------------------------------------------- #
    const budget = combineUncertainty(
        [
            { label: 'indicator', value: read('tk-unc-1'), dof: read('tk-unc-1-dof') },
            { label: 'setup', value: read('tk-unc-2'), dof: read('tk-unc-2-dof') },
            { label: 'thermal', value: read('tk-unc-3'), dof: read('tk-unc-3-dof') },
        ],
        conventions
    );
    write(
        'tk-unc-out',
        budget === null
            ? '<div class="text-white/30">Enter at least one component.</div>'
            : definition('combined u<sub>c</sub>', `${show(budget.combined)} mm`, 'text-white') +
                  definition(
                      `expanded (k = ${budget.coverage})`,
                      `${show(budget.expanded)} mm`,
                      'text-white'
                  ) +
                  definition(
                      'effective dof',
                      budget.dof_effective === null
                          ? '&mdash;'
                          : budget.dof_effective.toFixed(1)
                  ) +
                  definition(
                      'dominant term',
                      `${escapeHtml(budget.dominant.label)} ${show(budget.dominant.value)} mm`
                  )
    );
}
