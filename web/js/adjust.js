/**
 * Adjust module: nudge the three outputs and watch everything re-sync.
 *
 * WHAT IT IS FOR
 * --------------
 * The fit produces three numbers. An experienced machinist will often want to move
 * one of them -- to a round figure, to something a previous calibration established,
 * to whatever the control will actually accept -- and the question that immediately
 * follows is "does that still fit my measurements?"
 *
 * This module answers it by running the estimator's physics FORWARDS. Given
 * candidate values, each round's four readings are predicted and compared against
 * what was actually measured. Nudge TZ by 20 microns and every round's predicted
 * reading moves, the misses update, and the verdict flips when the candidate stops
 * being defensible.
 *
 * WHY IT CANNOT DRIFT OUT OF SYNC
 * -------------------------------
 * The prediction is not a second model. `POST /api/v2/adjust` calls
 * `estimator.predict_readings`, which is the exact inverse of the
 * `decompose_readings` the fit is built on -- there is a test asserting the round
 * trip. So the adjust module and the fit are the same physics run in opposite
 * directions, and the acceptance bar is the set's own measured repeatability rather
 * than a number chosen here.
 *
 * The one thing this module deliberately does NOT do is refit. It scores what the
 * operator typed. A module that quietly re-optimised would defeat the point of
 * letting them choose the value.
 */

import { escapeHtml, fmt, signed } from './render.js';

const AXES = ['TZ', 'AY', 'AZ'];

const AXIS_LABELS = {
    TZ: 'Part kinematics Z reference',
    AY: 'Rotary centerline Y',
    AZ: 'Rotary centerline Z',
};

/** Step buttons, in microns. The sizes a machinist actually adjusts by. */
const STEPS = [-50, -10, -1, 1, 10, 50];

function um(value, decimals = 1) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
        return '&mdash;';
    }
    return `${(Number(value) * 1000).toFixed(decimals)}`;
}

/**
 * The adjust panel shell.
 *
 * Rendered once when a fit lands, then updated in place, so stepping a value never
 * rebuilds the inputs and never steals focus mid-adjustment.
 */
export function adjustPanel(estimate) {
    if (!estimate?.master) return '';

    const cards = AXES.map((name) => {
        const fitted = estimate.master[name];
        const locked = (estimate.locked || []).includes(name);

        const steps = STEPS.map(
            (step) => `
<button type="button" data-adjust-step="${name}" data-step="${step}"
    class="mono text-[11px] px-2 py-1 rounded-lg bg-white/5 border border-white/10
           text-white/60 hover:text-white hover:border-white/25 transition-colors"
    ${locked ? 'disabled' : ''}
    aria-label="${step > 0 ? 'Increase' : 'Decrease'} ${name} by ${Math.abs(step)} microns">
    ${step > 0 ? '+' : '&minus;'}${Math.abs(step)}
</button>`
        ).join('');

        return `
<div class="bg-white/5 rounded-2xl p-5 border ${locked ? 'border-purple-500/25' : 'border-white/10'} space-y-3">
    <div class="flex items-baseline justify-between gap-2">
        <p class="mono text-sm text-sky-400">${name}</p>
        ${locked ? '<span class="badge bg-purple-500/10 text-purple-300 border border-purple-500/20">locked</span>' : ''}
    </div>

    <input type="number" step="0.0001" id="adj-${name.toLowerCase()}"
        data-adjust-value="${name}" value="${Number(fitted).toFixed(4)}"
        class="bg-white/5 border border-white/10 rounded-lg px-3 py-2.5 text-lg text-white w-full mono
               focus:border-sky-400/40 focus:outline-none transition-colors"
        aria-label="${name} candidate value in millimetres">

    <div class="flex flex-wrap gap-1.5">${steps}</div>

    <div class="space-y-1 text-xs">
        <p class="text-white/40">${escapeHtml(AXIS_LABELS[name])}</p>
        <p class="text-white/50">
            fitted <span class="mono text-white/70">${fmt(fitted, 4)}</span>
        </p>
        <p class="text-white/50">
            moved <span class="mono" data-adjust-delta="${name}">+0.0 &micro;m</span>
        </p>
    </div>
</div>`;
    }).join('');

    return `
<div class="space-y-6" data-adjust-module>
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Adjust</span>
        <span class="badge bg-sky-500/10 text-sky-400 border border-sky-500/20">live</span>
        <span class="text-xs text-white/40">
            move a value and every round is re-checked against it
        </span>
    </div>

    <p class="text-sm text-white/50 leading-relaxed max-w-3xl">
        Change any of the three and the tool predicts what each round&rsquo;s four readings would have
        been with those values loaded, then compares against what you actually measured. This is the
        same physics as the fit, run forwards, so the check here can never disagree with the answer
        above. Nothing is refitted &mdash; it scores exactly the numbers you type.
    </p>

    <div class="grid md:grid-cols-3 gap-4">${cards}</div>

    <div class="flex flex-wrap gap-3 items-center">
        <button type="button" id="btn-adjust-reset"
            class="bg-white/5 border border-white/10 rounded-full px-5 py-2.5 text-sm
                   button-magnetic text-white/70 hover:text-white">
            Back to fitted values
        </button>
        <button type="button" id="btn-adjust-round"
            class="bg-white/5 border border-white/10 rounded-full px-5 py-2.5 text-sm
                   button-magnetic text-white/70 hover:text-white">
            Round to microns
        </button>
        <p class="text-xs text-white/30">
            The control may not accept more decimals than it displays.
        </p>
    </div>

    <div id="adjust-result"></div>
</div>`;
}

/**
 * The scored result: verdict, misses, and the per-round prediction table.
 *
 * The table is the point. "Your candidate is 20 microns out" is a claim; a row per
 * round showing predicted against measured for all four stations is evidence.
 */
export function adjustResult(payload, estimate) {
    const adjust = payload?.adjust;
    if (!adjust) return '';
    if (!adjust.available) {
        return `<p class="text-sm text-white/40">${escapeHtml(adjust.reading || '')}</p>`;
    }

    const tone = adjust.acceptable
        ? 'from-emerald-500/10 to-emerald-600/5 border-emerald-500/25'
        : 'from-yellow-500/10 to-yellow-600/5 border-yellow-500/25';
    const textTone = adjust.acceptable ? 'text-emerald-400' : 'text-yellow-400';

    // How this candidate compares with the fitted answer. The fit minimises this
    // by construction, so a hand-adjusted value can match it but not beat it --
    // and saying so out loud stops the module looking broken when it does not.
    const fittedRms = estimate?.rmse;
    const comparison =
        Number.isFinite(Number(fittedRms)) && Number(fittedRms) > 0
            ? `<p class="text-xs text-white/40">
                   The fitted answer misses by ${um(fittedRms)} &micro;m RMS. The fit minimises this,
                   so a hand-set value can equal it but not improve on it.
               </p>`
            : '';

    const rows = (adjust.per_case || [])
        .map((entry) => {
            const stations = ['A1', 'A2', 'B1', 'B2'];
            const cells = stations
                .map((station) => {
                    const error = Number(entry.error?.[station]);
                    const bad = Math.abs(error) > adjust.envelope_2sigma;
                    return `
    <td class="py-1.5 px-2 mono text-[11px] ${bad ? 'text-yellow-300' : 'text-white/50'}">
        ${signed(error * 1000, 1)}
    </td>`;
                })
                .join('');

            return `
<tr class="${entry.within_noise ? '' : 'bg-yellow-500/5'}">
    <td class="py-1.5 px-3 mono text-white/70">#${entry.position}</td>
    ${cells}
    <td class="py-1.5 px-3 mono text-xs ${entry.within_noise ? 'text-white/50' : 'text-yellow-300'}">
        ${um(entry.worst_error)}
    </td>
    <td class="py-1.5 px-3 text-xs ${entry.within_noise ? 'text-white/30' : 'text-yellow-300'}">
        ${entry.within_noise ? 'within noise' : 'cannot reproduce'}
    </td>
</tr>`;
        })
        .join('');

    return `
<div class="space-y-5">
    <div class="bg-gradient-to-br ${tone} border rounded-3xl p-6 space-y-2">
        <p class="field-label">Do these values fit the measurements</p>
        <p class="text-lg font-semibold ${textTone}">
            ${adjust.acceptable ? 'Yes, every round is reproduced' : 'Not every round can be reproduced'}
        </p>
        <p class="text-sm text-white/60 leading-relaxed">${escapeHtml(adjust.reading || '')}</p>
    </div>

    <div class="grid sm:grid-cols-3 gap-4">
        <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
            <p class="field-label">Average miss</p>
            <p class="mono text-2xl text-white">${um(adjust.rms_error)}</p>
            <p class="text-xs text-white/30 mt-1">&micro;m RMS across every reading</p>
        </div>
        <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
            <p class="field-label">Worst miss</p>
            <p class="mono text-2xl ${adjust.acceptable ? 'text-white' : 'text-yellow-400'}">
                ${um(adjust.worst_error)}
            </p>
            <p class="text-xs text-white/30 mt-1">&micro;m &middot; test case ${adjust.worst_position}</p>
        </div>
        <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
            <p class="field-label">Noise allowance</p>
            <p class="mono text-2xl text-white">${um(adjust.envelope_2sigma)}</p>
            <p class="text-xs text-white/30 mt-1">
                &micro;m &middot; 2&sigma; from your own repeat readings
            </p>
        </div>
    </div>

    ${comparison}

    <div>
        <p class="field-label mb-3">
            Measured minus predicted, per station, microns
        </p>
        <div class="overflow-x-auto">
            <table class="w-full text-sm">
                <thead>
                    <tr class="text-white/40 text-xs border-b border-white/10">
                        <th class="text-left py-2 px-3 font-medium">Case</th>
                        <th class="text-left py-2 px-2 font-medium">A1</th>
                        <th class="text-left py-2 px-2 font-medium">A2</th>
                        <th class="text-left py-2 px-2 font-medium">B1</th>
                        <th class="text-left py-2 px-2 font-medium">B2</th>
                        <th class="text-left py-2 px-3 font-medium">Worst</th>
                        <th class="text-left py-2 px-3 font-medium">Verdict</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5">${rows}</tbody>
            </table>
        </div>
        <p class="text-[10px] text-white/25 mt-3 leading-relaxed">
            Each number is what you measured minus what these candidate values predict. A round is
            reproduced when its worst station sits inside its own measurement noise &mdash; the set&rsquo;s
            2&sigma; repeatability plus that round&rsquo;s own zero-station drift, since a prediction
            assumes the zero repeated perfectly and a round that drifted cannot do better than it drifted.
        </p>
    </div>
</div>`;
}
