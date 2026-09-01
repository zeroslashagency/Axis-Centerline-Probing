/**
 * Validation: the panel that answers "how do I know this number is right?"
 *
 * WHY THIS EXISTS
 * ---------------
 * The tool used to report a fitted value with a tight error bar and nothing else.
 * On a real five-round data set it claimed +/-3.3 microns of confidence about
 * rounds that disagreed with each other by 250 microns. The number was not a lie
 * in the arithmetic sense -- it was the correct standard error of a fit that had
 * collapsed onto one round -- but it was useless, and worse, it was persuasive.
 *
 * Everything here exists to make a fit argue for itself, or admit it cannot:
 *
 *   Verdict          six named checks, each pass/fail with the statistic behind it
 *   Two error bars   internal, and inflated when the rounds disagree (Birge)
 *   Variance split   repeatability (within a round) vs reproducibility (between)
 *   Cross-validation hold each round back, predict it from the others, compare
 *   Prediction band  what the NEXT round should read, which is checkable tomorrow
 *
 * The rule the panel follows: never show a conclusion without the number it rests
 * on, and never show a number the operator cannot act on.
 */

import { escapeHtml, fmt, microns, signed } from './render.js';

const GRADE_STYLE = {
    trustworthy: {
        badge: 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20',
        panel: 'from-emerald-500/10 to-emerald-600/5 border-emerald-500/25',
        text: 'text-emerald-400',
    },
    provisional: {
        badge: 'bg-yellow-500/10 text-yellow-400 border border-yellow-500/20',
        panel: 'from-yellow-500/10 to-yellow-600/5 border-yellow-500/25',
        text: 'text-yellow-400',
    },
    'not trustworthy': {
        badge: 'bg-red-500/10 text-red-300 border border-red-500/20',
        panel: 'from-red-500/10 to-red-600/5 border-red-500/30',
        text: 'text-red-300',
    },
};

function gradeStyle(grade) {
    return GRADE_STYLE[grade] || GRADE_STYLE.provisional;
}

/** µm with a sign, for a value in mm. Absent values read as an em dash. */
function um(value, decimals = 1) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
        return '&mdash;';
    }
    return `${(Number(value) * 1000).toFixed(decimals)} &micro;m`;
}

function ratio(value, decimals = 2) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
        return '&mdash;';
    }
    return Number(value).toFixed(decimals);
}

/**
 * The verdict: one answer, six reasons.
 *
 * Leads with the plain-language call because that is what an operator needs
 * first, then every check with its own statistic so the call can be audited
 * rather than taken on faith.
 */
export function verdictPanel(estimate) {
    const validation = estimate?.validation;
    if (!validation?.verdict) return '';

    const { verdict } = validation;
    const style = gradeStyle(verdict.grade);

    const checkList = verdict.checks || [];

    // A check the backend could not form comes back as `pass: true, assessed:
    // false`, and the backend EXCLUDES it from checks_passed. Drawing it as a
    // green tick was the most misleading thing in this UI: nine ticks above a
    // count of seven, with nothing saying which two never ran. So there are
    // three states here, not two. A MISSING `assessed` property means an older
    // payload, where every check reported was genuinely assessed.
    const unassessedCount = Number.isFinite(Number(verdict.checks_unassessed))
        ? Number(verdict.checks_unassessed)
        : checkList.filter((check) => check.assessed === false).length;

    const checks = checkList
        .map((check) => {
            const assessed = check.assessed !== false;
            const state = !assessed ? 'unassessed' : check.pass ? 'pass' : 'fail';

            // Glyphs are decoration: every state carries a text equivalent right
            // after it, because a colour and a tick are not readable aloud.
            const GLYPH = { pass: '&check;', fail: '&times;', unassessed: '&ndash;' };
            const GLYPH_TONE = {
                pass: 'text-emerald-400',
                fail: 'text-red-400',
                unassessed: 'text-white/30',
            };
            const SR_TEXT = { pass: 'passed', fail: 'failed', unassessed: 'not assessed' };
            const STAT_TONE = {
                pass: 'text-white/40',
                fail: 'text-red-300',
                unassessed: 'text-white/30',
            };

            // The backend puts its reason in `statistic` ("not assessed: ...") and
            // in `detail`; both are shown rather than summarised, so the operator
            // learns what would make the check assessable.
            const reason = check.statistic || '';

            return `
<div class="flex items-start gap-3 py-2.5 border-b border-white/5 last:border-0">
    <span class="mt-0.5 shrink-0 ${GLYPH_TONE[state]}" aria-hidden="true">${GLYPH[state]}</span>
    <span class="sr-only">${SR_TEXT[state]}:</span>
    <div class="min-w-0 flex-1">
        <p class="text-sm ${assessed ? 'text-white/80' : 'text-white/50'}">${escapeHtml(check.name)}</p>
        <p class="text-xs text-white/40 leading-relaxed">${escapeHtml(check.detail || '')}</p>
        ${
            assessed
                ? ''
                : `<p class="text-[10px] text-yellow-400/70 leading-relaxed">
            not assessed &mdash; this check could not be formed from this data, so it
            counts as neither a pass nor a failure${reason ? `: ${escapeHtml(reason)}` : ''}
        </p>`
        }
    </div>
    <span class="mono text-xs shrink-0 ${STAT_TONE[state]}">
        ${escapeHtml(reason)}
    </span>
</div>`;
        })
        .join('');

    return `
<div class="space-y-6">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Validation</span>
        <span class="badge ${style.badge}">${escapeHtml(verdict.grade)}</span>
        <span class="text-xs text-white/40">
            ${verdict.checks_passed} of ${verdict.checks_total} checks passed
        </span>
        ${
            // Without this the arithmetic reads as an unexplained shortfall: the
            // unassessed checks are neither passes nor failures, so they have to
            // be named for "7 of 9" to add up in the operator's head.
            unassessedCount > 0
                ? `<span class="text-xs text-yellow-400/80" role="status"
              aria-label="${unassessedCount} check(s) could not be assessed, and are counted as neither passed nor failed">
            ${unassessedCount} not assessed
        </span>`
                : ''
        }
    </div>

    <div class="bg-gradient-to-br ${style.panel} border rounded-3xl p-6 md:p-8 space-y-2">
        <p class="field-label">Can this answer be trusted</p>
        <p class="text-xl md:text-2xl font-semibold tracking-tight ${style.text}">
            ${escapeHtml(verdict.headline || '')}
        </p>
        <p class="text-white/60 leading-relaxed text-sm">${escapeHtml(verdict.detail || '')}</p>
    </div>

    <div class="bg-white/5 rounded-2xl p-5 border border-white/10">
        <p class="field-label mb-2">Every check, and the number behind it</p>
        ${checks}
    </div>
</div>`;
}

/**
 * The statistics, four cards.
 *
 * Each one names what it measures, what value would be good, and what this fit
 * actually got -- in that order, because a statistic with no reference point is
 * decoration.
 */
export function statisticsPanel(estimate) {
    const validation = estimate?.validation;
    if (!validation) return '';

    const consistency = validation.consistency || {};
    const components = validation.variance_components || {};
    const cv = validation.cross_validation || {};
    const prediction = validation.prediction || {};

    const card = (title, value, tone, lines, footnote) => `
<div class="bg-white/5 rounded-2xl p-5 border ${tone}">
    <p class="field-label mb-2">${title}</p>
    <p class="mono text-2xl ${tone.includes('red') ? 'text-red-300' : tone.includes('yellow') ? 'text-yellow-400' : 'text-white'} leading-none mb-3">
        ${value}
    </p>
    <div class="space-y-1 text-xs">${lines}</div>
    ${footnote ? `<p class="text-[10px] text-white/25 mt-3 leading-relaxed">${footnote}</p>` : ''}
</div>`;

    const line = (label, value, tone = 'text-white/70') =>
        `<p class="text-white/50">${label} <span class="mono ${tone}">${value}</span></p>`;

    const consistencyTone = consistency.consistent
        ? 'border-white/10'
        : 'border-red-500/30';
    const componentsTone = components.stable ? 'border-white/10' : 'border-yellow-500/30';
    const cvTone = cv.trustworthy === false ? 'border-red-500/30' : 'border-white/10';

    return `
<div class="space-y-4">
    <div>
        <p class="field-label mb-1">Statistics</p>
        <h3 class="text-xl text-white">What the numbers say about the numbers</h3>
    </div>

    <div class="grid md:grid-cols-2 xl:grid-cols-4 gap-4">

        ${card(
            'Scatter vs repeatability',
            ratio(consistency.reduced_chi_square),
            consistencyTone,
            line('should be near', '1.00') +
                line(
                    'acceptable band',
                    `${ratio((consistency.acceptable_range || [])[0], 1)} &ndash; ${ratio((consistency.acceptable_range || [])[1], 1)}`
                ) +
                line('Birge ratio', ratio(consistency.birge_ratio)),
            'Reduced chi-square: the spread between rounds divided by the spread each round ' +
                'predicts from its own repeat reading. Above the band, the rounds disagree by more ' +
                'than measurement noise explains.'
        )}

        ${card(
            'Repeatability vs reproducibility',
            ratio(components.ratio),
            componentsTone,
            line('within a round', um(components.repeatability)) +
                line('between rounds', um(components.reproducibility)) +
                line(
                    'F test',
                    `${ratio(components.f_statistic, 1)} vs ${ratio(components.f_critical, 1)} limit`
                ),
            'Two different kinds of precision. The first is how well one round repeats itself; ' +
                'the second is how well two rounds agree. If the second is much larger, something ' +
                'changes between rounds.'
        )}

        ${card(
            'Predicts a held-out round',
            cv.available ? `${ratio(cv.ratio, 1)}&times;` : '&mdash;',
            cvTone,
            cv.available
                ? line('actual miss', um(cv.rms_error)) +
                      line('noise allows', um(cv.expected_error)) +
                      line(
                          'worst round',
                          cv.worst ? `#${cv.worst.position} at ${um(cv.worst.error)}` : '&mdash;'
                      )
                : line('needs', 'three or more rounds'),
            'Each round is dropped, the answer is refitted from the rest, and the dropped round ' +
                'is predicted. 1x means the rounds predict each other as well as the indicator allows.'
        )}

        ${card(
            'Next round should read',
            um(prediction.half_width?.TZ),
            'border-white/10',
            line('process scatter', um(prediction.reading_sigma)) +
                line('TZ band', `&plusmn;${um(prediction.half_width?.TZ)}`) +
                line('AZ band', `&plusmn;${um(prediction.half_width?.AZ)}`),
            'A prediction interval, not a confidence interval. The confidence interval says how ' +
                'well the parameter is known; this says what the machine will actually do next time. ' +
                'Check a verification round against this.'
        )}

    </div>

    ${
        consistency.inflated
            ? `
    <div class="bg-yellow-500/5 border border-yellow-500/25 rounded-2xl p-6 space-y-3">
        <p class="badge bg-yellow-500/10 text-yellow-400 border border-yellow-500/20">
            Error bars widened ${ratio(consistency.inflation, 2)}&times;
        </p>
        <p class="text-sm text-white/60 leading-relaxed">
            The rounds disagree with each other by more than their own repeatability explains, so the
            internal error bar understates the real uncertainty. Every interval has been inflated by
            the Birge ratio &mdash; the same correction national metrology institutes apply to
            disagreeing measurements of a physical constant. Decide on the wider figure.
        </p>
        <div class="grid sm:grid-cols-3 gap-3">
            ${['TZ', 'AY', 'AZ']
                .map(
                    (name) => `
            <div class="bg-white/5 rounded-xl p-4 border border-white/10">
                <p class="mono text-xs text-sky-400 mb-1">${name}</p>
                <p class="text-xs text-white/40">
                    internal <span class="mono text-white/60">&plusmn;${um(estimate.standard_error?.[name])}</span>
                </p>
                <p class="text-xs text-white/40">
                    use this <span class="mono text-yellow-300">&plusmn;${um(estimate.standard_error_external?.[name])}</span>
                </p>
            </div>`
                )
                .join('')}
        </div>
    </div>`
            : ''
    }
</div>`;
}

/**
 * Agreement chart: every round's own opinion against the fitted answer.
 *
 * This is the chart that answers "approximately we achieved this". Each round
 * independently implies a value for the parameter; this plots all of them in
 * microns from the consensus, with the repeatability envelope shaded. Rounds
 * inside the band agree to within measurement noise. Rounds outside it do not,
 * and the operator can see which.
 */
export function agreementChart(estimate) {
    const agreement = estimate?.diagnostics?.agreement;
    if (!agreement?.series) return '';

    const names = ['TZ', 'AY', 'AZ'];
    const colours = { TZ: '#38bdf8', AY: '#a78bfa', AZ: '#fb923c' };

    const all = [];
    names.forEach((name) => {
        (agreement.series[name] || []).forEach((entry) =>
            all.push(Number(entry.deviation) * 1000)
        );
    });
    if (!all.length) return '';

    // Floor the envelope at the backend's own noise floor (SIGMA_FLOOR = 0.001 mm),
    // expressed here in microns because this whole chart works in microns. The
    // reported repeatability is 0 whenever the zero station repeats exactly --
    // B2 == A1, which happens on a good setup and on any reading keyed to three
    // decimals. Without the floor the band collapses to zero width and the
    // "outside" test below degenerates to |deviation| > 0, painting every point
    // red on the best data the tool can receive. At the floor the +/-2 sigma band
    // is 2 microns wide, which is one division on the indicator: the smallest
    // disagreement the instrument can honestly resolve.
    const ENVELOPE_FLOOR_UM = 1;
    const reported = Number(agreement.envelope || 0) * 1000;
    const envelope = Math.max(Number.isFinite(reported) ? reported : 0, ENVELOPE_FLOOR_UM);
    const extent = Math.max(Math.max(...all.map(Math.abs)), envelope * 2, 2) * 1.2;

    const width = 640;
    const height = 250;
    const left = 58;
    const right = width - 18;
    const top = 24;
    const bottom = height - 44;

    const project = (value) =>
        bottom - ((Number(value) + extent) / (2 * extent)) * (bottom - top);
    const zero = project(0);

    const positions = (agreement.series.TZ || []).map((entry) => entry.position);
    const step = positions.length > 1 ? (right - left) / (positions.length - 1) : 0;
    const projectX = (index) =>
        positions.length > 1 ? left + step * index : (left + right) / 2;

    // Shaded 2-sigma repeatability band: the honest "same within noise" zone.
    const bandTop = project(2 * envelope);
    const bandBottom = project(-2 * envelope);
    const envelopeBand =
        envelope > 0
            ? `<rect x="${left}" y="${bandTop.toFixed(1)}" width="${right - left}"
                 height="${Math.max(bandBottom - bandTop, 1).toFixed(1)}"
                 fill="rgba(52,211,153,0.08)" />`
            : '';

    const shapes = names
        .map((name) =>
            (agreement.series[name] || [])
                .map((entry, index) => {
                    const y = project(Number(entry.deviation) * 1000);
                    const x = projectX(index) + (names.indexOf(name) - 1) * 6;
                    const outside = Math.abs(Number(entry.deviation) * 1000) > 2 * envelope;
                    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5"
                        fill="${outside ? '#f87171' : colours[name]}"
                        ${outside ? '' : 'opacity="0.9"'} />`;
                })
                .join('')
        )
        .join('');

    const axis =
        `<line x1="${left}" y1="${zero.toFixed(1)}" x2="${right}" y2="${zero.toFixed(1)}"
            stroke="rgba(255,255,255,0.25)" stroke-width="1" />` +
        `<line x1="${left}" y1="${top}" x2="${left}" y2="${bottom}"
            stroke="rgba(255,255,255,0.18)" />`;

    const label = (x, y, content, anchor = 'middle', fill = 'rgba(255,255,255,0.45)') =>
        `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="${fill}" font-size="10"
            font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${content}</text>`;

    const caseLabels = positions
        .map((position, index) => label(projectX(index), bottom + 16, `#${position}`))
        .join('');

    const legend = names
        .map((name, index) => {
            const x = left + index * 70;
            return (
                `<circle cx="${x}" cy="${height - 10}" r="3.5" fill="${colours[name]}" />` +
                label(x + 8, height - 6, name, 'start')
            );
        })
        .join('');

    return `
<figure class="chart-card" id="chart-agreement">
    <figcaption>
        <span class="chart-title">Do the rounds agree with the answer</span>
        <span class="chart-subtitle">
            each round's own value, microns from the fit &middot; green band is measurement noise,
            never narrower than the indicator can read
        </span>
    </figcaption>
    <svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img"
         preserveAspectRatio="none" aria-label="Agreement between rounds and the fitted answer">
        ${envelopeBand}
        ${axis}
        ${label(left - 6, top + 4, `+${extent.toFixed(0)}`, 'end')}
        ${label(left - 6, zero + 3, '0', 'end')}
        ${label(left - 6, bottom, `-${extent.toFixed(0)}`, 'end')}
        ${label(left - 46, top - 10, '&#181;m', 'start')}
        ${shapes}
        ${caseLabels}
        ${legend}
    </svg>
    <p class="chart-foot">
        Every point is one round's independent opinion of that parameter. Inside the green band the
        rounds agree to within their own repeatability, or to within one division of the indicator
        when they repeat better than it can read (&plusmn;2&sigma; = ${um((2 * envelope) / 1000)}).
        Red points sit outside it, which means the disagreement is real and not noise.
    </p>
</figure>`;
}

/**
 * Predicted-vs-measured, straight from cross-validation.
 *
 * The most honest chart in the tool: each point is a round that was HELD BACK,
 * predicted from the others. Points on the diagonal mean the set is genuinely
 * reproducible; scatter off it means the fit only agrees with itself because it
 * saw the data.
 */
export function predictedVsMeasuredChart(estimate) {
    const points = estimate?.diagnostics?.predicted_vs_measured || [];
    if (points.length < 3) return '';

    const colours = { TZ: '#38bdf8', AY: '#a78bfa', AZ: '#fb923c' };

    // Plot in microns relative to each parameter's own mean, so three values
    // hundreds of millimetres apart share one axis without collapsing to a dot.
    const byParameter = {};
    points.forEach((point) => {
        (byParameter[point.parameter] = byParameter[point.parameter] || []).push(point);
    });

    const scaled = [];
    Object.entries(byParameter).forEach(([name, entries]) => {
        const mean =
            entries.reduce((sum, entry) => sum + Number(entry.measured), 0) / entries.length;
        entries.forEach((entry) => {
            scaled.push({
                parameter: name,
                position: entry.position,
                measured: (Number(entry.measured) - mean) * 1000,
                predicted: (Number(entry.predicted) - mean) * 1000,
                error: Number(entry.error) * 1000,
            });
        });
    });

    const values = scaled.flatMap((point) => [point.measured, point.predicted]);
    const extent = Math.max(Math.max(...values.map(Math.abs)), 2) * 1.15;

    const size = 320;
    const left = 46;
    const right = size - 16;
    const top = 22;
    const bottom = size - 40;

    const projectX = (value) => left + ((value + extent) / (2 * extent)) * (right - left);
    const projectY = (value) => bottom - ((value + extent) / (2 * extent)) * (bottom - top);

    const diagonal = `<line x1="${projectX(-extent).toFixed(1)}" y1="${projectY(-extent).toFixed(1)}"
        x2="${projectX(extent).toFixed(1)}" y2="${projectY(extent).toFixed(1)}"
        stroke="rgba(255,255,255,0.2)" stroke-dasharray="4 4" />`;

    const dots = scaled
        .map(
            (point) => `<circle cx="${projectX(point.measured).toFixed(1)}"
            cy="${projectY(point.predicted).toFixed(1)}" r="3"
            fill="${colours[point.parameter] || '#38bdf8'}" opacity="0.9" />`
        )
        .join('');

    const label = (x, y, content, anchor = 'middle') =>
        `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="rgba(255,255,255,0.45)"
            font-size="10" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${content}</text>`;

    const cv = estimate?.validation?.cross_validation || {};

    return `
<figure class="chart-card" id="chart-predicted">
    <figcaption>
        <span class="chart-title">Held-out round: predicted vs measured</span>
        <span class="chart-subtitle">each round predicted from the others, microns</span>
    </figcaption>
    <svg viewBox="0 0 ${size} ${size}" class="chart-svg" role="img"
         preserveAspectRatio="none" aria-label="Predicted versus measured for held-out rounds">
        ${diagonal}
        <line x1="${left}" y1="${bottom}" x2="${right}" y2="${bottom}" stroke="rgba(255,255,255,0.18)" />
        <line x1="${left}" y1="${top}" x2="${left}" y2="${bottom}" stroke="rgba(255,255,255,0.18)" />
        ${dots}
        ${label((left + right) / 2, size - 8, 'measured')}
        ${label(left - 36, top - 6, 'predicted', 'start')}
    </svg>
    <p class="chart-foot">
        Points on the dashed line mean the other rounds predicted this one correctly. The scatter is
        ${um(cv.rms_error)} against ${um(cv.expected_error)} that measurement noise alone would give
        &mdash; ${ratio(cv.ratio, 1)}&times;.
    </p>
</figure>`;
}

/** Both validation charts, side by side with the rest of the analysis. */
export function validationCharts(estimate) {
    const charts = [agreementChart(estimate), predictedVsMeasuredChart(estimate)].filter(
        Boolean
    );
    if (!charts.length) return '';
    return charts.join('');
}

/**
 * Setup convention card — Risk 1.
 *
 * When every round uses the same loaded master data, a completely reversed
 * station order (A2 and B1 swapped) produces an answer that is wrong by exactly
 * 2 × (loaded − truth) while every statistical check still passes with grade
 * "trustworthy".  The only way the fit can detect the swap is when the loaded
 * values vary between rounds, because then the two setups imply different slopes
 * and only one of them fits.
 *
 * This card tells the operator plainly whether their current data set can catch
 * a reversed setup, or whether they need to run extra rounds at a different
 * loaded value to make the swap detectable.
 */
/**
 * The signs the tool read back, per axis, and whether they agree across the set.
 *
 * A Hurco control holds TZ and AZ negative on plenty of machines -- the shop
 * notebook this was checked against reads TZ -607.681, AZ -407.518 -- so the
 * point of this card is not to warn about negatives.  It is to show the operator
 * the sign the tool actually took from each cell, because that is the one thing
 * they cannot verify by looking at the fitted answer, and a single dropped minus
 * turns the whole fit to noise while blaming their indicator.
 */
export function signCard(estimate) {
    const signs = estimate?.validation?.signs;
    if (!signs) return '';

    const { consistent, suspect_axes, by_axis, note } = signs;
    const suspect = new Set(suspect_axes || []);

    const SIGN_LABEL = {
        negative: '&minus; negative',
        positive: '+ positive',
        mixed: '&plusmn; mixed',
        zero: 'at zero',
    };

    const tiles = ['TZ', 'AY', 'AZ'].map((name) => {
        const axis = by_axis?.[name];
        const sign = axis?.sign ?? null;
        const bad = suspect.has(name);
        const rows = axis?.rounds_to_check || [];

        const frame = bad
            ? 'bg-red-500/10 border-red-500/40'
            : 'bg-white/[0.03] border-white/10';
        const signColour = bad ? 'text-red-300' : 'text-white/70';

        return `
<div class="flex flex-col gap-1 rounded-xl p-3 border ${frame}">
    <div class="flex items-center gap-1.5">
        <span class="mono text-xs text-white/50 font-medium">${name}</span>
        ${bad ? '<span class="text-[10px] text-red-300" role="alert">check sign</span>' : ''}
    </div>
    <span class="mono text-sm ${signColour} leading-tight">
        ${sign ? SIGN_LABEL[sign] || escapeHtml(sign) : '&mdash;'}
    </span>
    ${
        bad && rows.length
            ? `<span class="text-[10px] text-red-300/70">test case ${rows.join(', ')}</span>`
            : ''
    }
</div>`;
    }).join('');

    if (consistent) {
        return `
<div class="space-y-4" id="sign-card">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Signs read back</span>
        <span class="badge bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
              role="status" aria-label="Signs: consistent across every round">&plusmn; consistent</span>
    </div>
    <div class="bg-white/5 border border-white/10 rounded-2xl p-5">
        <p class="text-sm text-white/60 leading-relaxed">
            Master data is read signed, exactly as keyed. A negative &Delta;TZ or
            &Delta;AZ is a normal control value on this machine, not an error, and
            the fitted answer carries the same sign back.
        </p>
        ${note ? `<p class="text-xs text-white/40 leading-relaxed mt-2">${escapeHtml(note)}</p>` : ''}
    </div>
    <div class="grid grid-cols-3 gap-2" aria-label="Sign per axis">${tiles}</div>
</div>`;
    }

    return `
<div class="space-y-4" id="sign-card">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Signs read back</span>
        <span class="badge bg-red-500/10 text-red-300 border border-red-500/20"
              role="alert" aria-label="Sign disagreement between rounds">
            <span aria-hidden="true">&#9888;&#xFE0E;</span> sign disagreement
        </span>
    </div>
    <div class="bg-red-500/5 border border-red-500/30 rounded-2xl p-5 space-y-3"
         role="region" aria-label="Sign disagreement warning">
        <p class="text-sm font-medium text-red-200 leading-snug">
            One axis carries opposite signs at the same magnitude, so this is a
            typing mistake rather than anything the machine did.
        </p>
        <p class="text-sm text-white/60 leading-relaxed">${escapeHtml(note || '')}</p>
    </div>
    <div class="grid grid-cols-3 gap-2" aria-label="Sign per axis">${tiles}</div>
</div>`;
}

export function conventionCard(estimate) {
    const convention = estimate?.validation?.convention;

    // The server has not shipped the field yet — render nothing so the page
    // never throws or shows an empty husk.
    if (!convention) return '';

    const {
        self_verifying,
        leverage_ratio,
        leverage_by_axis,
        detectable,
        note,
        blocked_by_signs,
    } = convention;

    // A flipped sign inflates the apparent spread of the loaded values, so the
    // leverage number is meaningless until it is fixed. Saying so beats printing a
    // confident 815076x on a data set that cannot be used.
    if (blocked_by_signs) {
        return `
<div class="space-y-4" id="convention-card">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Setup convention</span>
        <span class="badge bg-white/5 text-white/50 border border-white/10"
              role="status" aria-label="Setup convention: not assessed until the signs are fixed">
            not assessed yet
        </span>
    </div>
    <div class="bg-white/5 border border-white/10 rounded-2xl p-5">
        <p class="text-sm text-white/60 leading-relaxed">${escapeHtml(note || '')}</p>
    </div>
</div>`;
    }

    // ---- per-axis detectability indicators --------------------------------- //
    const AXIS_COLOUR = {
        TZ: { dot: 'bg-sky-400', label: 'text-sky-400' },
        AY: { dot: 'bg-violet-400', label: 'text-violet-400' },
        AZ: { dot: 'bg-orange-400', label: 'text-orange-400' },
    };

    const axisIndicators = ['TZ', 'AY', 'AZ'].map((name) => {
        const detects = detectable?.[name] ?? null;
        const lev = leverage_by_axis?.[name];
        const colours = AXIS_COLOUR[name];

        // detects === null means field absent — degrade gracefully
        const indicatorColour =
            detects === true
                ? 'bg-emerald-500/15 border-emerald-500/30'
                : detects === false
                ? 'bg-yellow-500/10 border-yellow-500/30'
                : 'bg-white/5 border-white/10';

        const dotColour =
            detects === true
                ? 'bg-emerald-400'
                : detects === false
                ? 'bg-yellow-400'
                : 'bg-white/30';

        const detectText =
            detects === true
                ? 'detectable'
                : detects === false
                ? 'not detectable'
                : '—';

        const detectTextColour =
            detects === true
                ? 'text-emerald-400'
                : detects === false
                ? 'text-yellow-400'
                : 'text-white/40';

        return `
<div class="flex flex-col gap-1 bg-white/[0.03] rounded-xl p-3 border ${indicatorColour}">
    <div class="flex items-center gap-1.5">
        <span class="w-2 h-2 rounded-full shrink-0 ${dotColour}" aria-hidden="true"></span>
        <span class="mono text-xs ${colours.label} font-medium">${name}</span>
    </div>
    <span class="text-[11px] ${detectTextColour} leading-tight">${detectText}</span>
    ${lev != null ? `<span class="text-[10px] text-white/30 mono">${Number(lev).toFixed(1)}&times;</span>` : ''}
</div>`;
    }).join('');

    // ---- main panel body --------------------------------------------------- //
    if (self_verifying === true) {
        // Calm confirmation: the loaded values vary enough to catch a swap.
        const levDisplay = leverage_ratio != null
            ? `<span class="mono text-emerald-300">${Number(leverage_ratio).toFixed(1)}&times;</span>`
            : '';

        return `
<div class="space-y-4" id="convention-card">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Setup convention</span>
        <span class="badge bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
              role="status" aria-label="Setup convention: self-verifying">self-verifying</span>
        ${levDisplay ? `<span class="text-xs text-white/40">leverage ${levDisplay}</span>` : ''}
    </div>

    <div class="bg-emerald-500/5 border border-emerald-500/25 rounded-2xl p-5 space-y-3">
        <p class="text-sm text-white/70 leading-relaxed">
            The loaded master data varies enough between rounds for the fit to
            distinguish a correctly-oriented setup from a reversed one.  If the
            stations were swapped, the slope of the response would flip and the
            residuals would blow up — so the data itself acts as a cross-check on
            the convention.
        </p>
        ${note ? `<p class="text-xs text-white/40 leading-relaxed">${escapeHtml(note)}</p>` : ''}
    </div>

    <div class="grid grid-cols-3 gap-2" aria-label="Per-axis detectability">${axisIndicators}</div>
</div>`;
    }

    // Warning: self_verifying === false or undefined/null.
    // Must not rely on colour alone: includes text label, icon, and role="alert".
    return `
<div class="space-y-4" id="convention-card">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Setup convention</span>
        <span class="badge bg-yellow-500/10 text-yellow-400 border border-yellow-500/20"
              role="alert" aria-label="Setup convention warning: cannot self-verify">
            <span aria-hidden="true">&#9888;&#xFE0E;</span> cannot self-verify
        </span>
    </div>

    <div class="bg-yellow-500/5 border border-yellow-500/30 rounded-2xl p-5 space-y-3"
         role="region" aria-label="Station-order warning">
        <p class="text-sm font-medium text-yellow-200 leading-snug">
            Every round carries the same loaded master data, so the fit cannot tell a
            correctly-ordered setup from a reversed one.
        </p>
        <p class="text-sm text-white/60 leading-relaxed">
            If the indicator stations were entered in the wrong order — A2 and B1
            swapped — the tool would return an answer that is wrong by exactly twice the current offset, and every statistical check would still pass with
            grade "trustworthy".  The error is invisible because all the checks are
            computed on residuals about a fitted constant, and a consistent
            reorientation of the whole set leaves no trace there.
        </p>
        <p class="text-sm text-white/60 leading-relaxed">
            To make the swap detectable, run at least one round after changing the
            loaded &Delta;AZ by approximately 50&nbsp;&micro;m (load a slightly
            different value into the control before probing).  With spread in the
            loaded values the fit has two distinct slopes to compare, and only the
            correctly-oriented convention fits both.
        </p>
        ${note ? `<p class="text-xs text-white/40 leading-relaxed">${escapeHtml(note)}</p>` : ''}
    </div>

    <div class="grid grid-cols-3 gap-2" aria-label="Per-axis detectability">${axisIndicators}</div>
</div>`;
}
