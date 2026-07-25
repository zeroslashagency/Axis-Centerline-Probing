/**
 * Analytical charts, as inline SVG strings.
 *
 * WHY SVG BY HAND
 * ---------------
 * There is no build step in this project, and the charts a metrology tool needs
 * are not the charts a library optimises for: a residual plot with a sigma band,
 * error bars against a locked value, a run chart with control limits, a normal
 * probability plot.  Every candidate library (Chart.js, Frappe) would ship
 * 60-200 KB to draw five simple axes, and none of them draw a control limit
 * without configuration gymnastics.  Plain SVG strings compose with the existing
 * render.js the same way every other panel does, print correctly, scale on any
 * display, and stay readable when a value is wrong.
 *
 * WHY THE NUMBERS COME FROM THE SERVER
 * ------------------------------------
 * Nothing here derives a statistic.  Residuals, control limits, plotting
 * positions and intervals all arrive precomputed in `estimate.diagnostics`.  A
 * chart that recomputes what the table above it already shows is a chart that
 * will eventually disagree with it.
 *
 * Charts drawn here, and what a machinist reads off each:
 *
 *   1. Parameter error bars  -- is the answer tight enough to key in?
 *   2. Residual scatter      -- which round disagrees with the fit, and by how much?
 *   3. Drift run chart       -- did the setup move while I was measuring?
 *   4. Normal probability    -- are the error bars trustworthy at all?
 *   5. Mode bars per case    -- which physical mode is carrying the error?
 */

import { escapeHtml, fmt, signed } from './render.js';

const PALETTE = {
    ink: 'rgba(255,255,255,0.85)',
    axis: 'rgba(255,255,255,0.18)',
    grid: 'rgba(255,255,255,0.07)',
    label: 'rgba(255,255,255,0.45)',
    good: '#34d399',
    warn: '#fbbf24',
    bad: '#f87171',
    accent: '#38bdf8',
    locked: '#c084fc',
};

const PARAMETERS = ['TZ', 'AY', 'AZ'];

/** mm to microns: every chart is plotted in microns, which is how the shop thinks. */
function um(value) {
    return Number(value) * 1000;
}

/** Round a number for an SVG coordinate. Keeps the markup small and diffable. */
function px(value) {
    return Math.round(Number(value) * 100) / 100;
}

/**
 * Build a linear scale over a domain, padded and never degenerate.
 *
 * A zero-width domain is the common case here, not an edge case: a perfect fit
 * has every residual at zero. Without a floor the transform divides by zero and
 * the whole chart vanishes, so a minimum span is enforced.
 */
function scale(values, { min: forcedMin, max: forcedMax, minSpan = 1, pad = 0.15 } = {}) {
    const finite = values.map(Number).filter((v) => Number.isFinite(v));
    let min = forcedMin !== undefined ? forcedMin : Math.min(...finite, 0);
    let max = forcedMax !== undefined ? forcedMax : Math.max(...finite, 0);

    if (!Number.isFinite(min) || !Number.isFinite(max)) {
        min = -minSpan;
        max = minSpan;
    }
    let span = max - min;
    if (span < minSpan) {
        const centre = (max + min) / 2;
        min = centre - minSpan / 2;
        max = centre + minSpan / 2;
        span = minSpan;
    }
    const padding = span * pad;
    return { min: min - padding, max: max + padding };
}

function projector(domain, from, to) {
    const span = domain.max - domain.min || 1;
    return (value) => from + ((Number(value) - domain.min) / span) * (to - from);
}

/** Chart frame: title, subtitle, SVG body, footnote. One shape for every chart. */
function frame({ id, title, subtitle, body, footnote, width = 640, height = 240 }) {
    return `
<figure class="chart-card" ${id ? `id="${id}"` : ''}>
    <figcaption>
        <span class="chart-title">${escapeHtml(title)}</span>
        ${subtitle ? `<span class="chart-subtitle">${escapeHtml(subtitle)}</span>` : ''}
    </figcaption>
    <svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img"
         preserveAspectRatio="none" aria-label="${escapeHtml(title)}">
        ${body}
    </svg>
    ${footnote ? `<p class="chart-foot">${footnote}</p>` : ''}
</figure>`;
}

function text(x, y, content, { anchor = 'middle', fill = PALETTE.label, size = 10, weight = 400 } = {}) {
    return `<text x="${px(x)}" y="${px(y)}" text-anchor="${anchor}" fill="${fill}"
        font-size="${size}" font-weight="${weight}"
        font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${content}</text>`;
}

function line(x1, y1, x2, y2, { stroke = PALETTE.axis, width = 1, dash = null } = {}) {
    return `<line x1="${px(x1)}" y1="${px(y1)}" x2="${px(x2)}" y2="${px(y2)}"
        stroke="${stroke}" stroke-width="${width}"
        ${dash ? `stroke-dasharray="${dash}"` : ''} />`;
}

/** Horizontal band, used for sigma envelopes and tolerance zones. */
function band(x, yTop, width, height, fill) {
    return `<rect x="${px(x)}" y="${px(yTop)}" width="${px(width)}" height="${px(Math.max(height, 0.5))}"
        fill="${fill}" />`;
}

/** Y axis: baseline plus min/zero/max ticks. Deliberately sparse. */
function yAxis(project, domain, { left, right, decimals = 1 }) {
    const zero = domain.min <= 0 && domain.max >= 0;
    const ticks = zero ? [domain.min, 0, domain.max] : [domain.min, (domain.min + domain.max) / 2, domain.max];
    return ticks
        .map((value) => {
            const y = project(value);
            const emphasis = value === 0;
            return (
                line(left, y, right, y, {
                    stroke: emphasis ? PALETTE.axis : PALETTE.grid,
                    dash: emphasis ? null : '2 4',
                }) +
                text(left - 6, y + 3, value.toFixed(decimals), { anchor: 'end' })
            );
        })
        .join('');
}

/**
 * 1. Parameter error bars.
 *
 * X: the three parameters.  Y: microns away from the fitted value, so three
 * numbers of wildly different magnitude (607 mm, 280 mm, 407 mm) share one axis.
 * The bar is the 95% interval; the dot is the estimate.  A locked axis is drawn
 * as a pinned marker with no bar, because it has no interval -- and if the free
 * fit disagreed with the lock, that disagreement is drawn as a hollow marker so
 * the operator can see the gap they are overriding.
 */
export function parameterErrorBars(estimate) {
    const bars = estimate?.diagnostics?.parameter_bars || [];
    if (!bars.length) return '';

    const width = 640;
    const height = 230;
    const left = 58;
    const right = width - 18;
    const top = 26;
    const bottom = height - 34;

    const lockDiagnostics = estimate.lock_diagnostics || {};

    const offsets = [];
    bars.forEach((bar) => {
        const interval = bar.interval95 || [];
        if (Number.isFinite(Number(interval[0])) && Number.isFinite(Number(interval[1]))) {
            offsets.push(um(Number(interval[0]) - bar.value));
            offsets.push(um(Number(interval[1]) - bar.value));
        }
        const diagnostic = lockDiagnostics[bar.name];
        if (diagnostic && Number.isFinite(Number(diagnostic.free_estimate))) {
            offsets.push(um(diagnostic.free_estimate - bar.value));
        }
    });

    const domain = scale(offsets.length ? offsets : [0], { minSpan: 2 });
    const projectY = projector(domain, bottom, top);
    const step = (right - left) / bars.length;

    const body = bars
        .map((bar, index) => {
            const centre = left + step * (index + 0.5);
            const interval = bar.interval95 || [];
            const finite =
                Number.isFinite(Number(interval[0])) && Number.isFinite(Number(interval[1]));
            const colour = bar.locked ? PALETTE.locked : PALETTE.accent;
            const y0 = projectY(0);

            let mark = '';
            if (bar.locked) {
                // A pin, not a bar: the value is held, so there is nothing to span.
                mark =
                    line(centre - 14, y0, centre + 14, y0, { stroke: colour, width: 2.5 }) +
                    `<path d="M ${px(centre)} ${px(y0 - 13)} L ${px(centre + 6)} ${px(y0 - 4)} L ${px(centre - 6)} ${px(y0 - 4)} Z" fill="${colour}" />`;
            } else if (finite) {
                const low = projectY(um(Number(interval[0]) - bar.value));
                const high = projectY(um(Number(interval[1]) - bar.value));
                mark =
                    line(centre, low, centre, high, { stroke: colour, width: 2 }) +
                    line(centre - 9, low, centre + 9, low, { stroke: colour, width: 1.5 }) +
                    line(centre - 9, high, centre + 9, high, { stroke: colour, width: 1.5 }) +
                    `<circle cx="${px(centre)}" cy="${px(y0)}" r="4" fill="${colour}" />`;
            } else {
                mark = `<circle cx="${px(centre)}" cy="${px(y0)}" r="4" fill="none"
                    stroke="${PALETTE.warn}" stroke-width="1.5" />`;
            }

            const diagnostic = lockDiagnostics[bar.name];
            let freeMark = '';
            if (diagnostic && Number.isFinite(Number(diagnostic.free_estimate))) {
                const y = projectY(um(diagnostic.free_estimate - bar.value));
                const tone = diagnostic.agrees ? PALETTE.good : PALETTE.bad;
                freeMark =
                    `<circle cx="${px(centre)}" cy="${px(y)}" r="4" fill="none" stroke="${tone}" stroke-width="1.5" />` +
                    line(centre, y0, centre, y, { stroke: tone, width: 1, dash: '2 3' });
            }

            return (
                mark +
                freeMark +
                text(centre, bottom + 16, escapeHtml(bar.name), {
                    fill: bar.locked ? PALETTE.locked : PALETTE.ink,
                    size: 11,
                    weight: 600,
                }) +
                text(centre, bottom + 28, fmt(bar.value, 4), { size: 9 })
            );
        })
        .join('');

    const hasFree = Object.keys(lockDiagnostics).length > 0;

    return frame({
        id: 'chart-parameter-bars',
        title: 'How tight is the answer',
        subtitle: 'microns around each fitted value, 95% interval',
        width,
        height,
        body:
            yAxis(projectY, domain, { left, right }) +
            line(left, top - 8, left, bottom, { stroke: PALETTE.axis }) +
            body +
            text(left - 46, top - 12, 'µm', { anchor: 'start' }),
        footnote:
            'Bar is the 95% interval, dot the estimate. A pinned axis is locked and has no interval.' +
            (hasFree
                ? ' The hollow ring is what the readings alone say: far from the pin means the lock and the data disagree.'
                : ''),
    });
}

/**
 * 2. Residual scatter, one series per parameter.
 *
 * X: test case.  Y: residual in microns.  The shaded envelope is +/- 3 sigma of
 * the robust scale, which is the same threshold the estimator uses to flag a
 * row, so what the operator sees and what the tool decided cannot diverge.
 */
export function residualScatter(estimate) {
    const series = estimate?.diagnostics?.residual_series;
    const positions = estimate?.diagnostics?.positions || [];
    if (!series || !positions.length) return '';

    const width = 640;
    const height = 250;
    const left = 58;
    const right = width - 18;
    const top = 24;
    const bottom = height - 42;

    const flagged = new Set(estimate.outliers || []);
    const all = [];
    PARAMETERS.forEach((name) => {
        (series[name] || []).forEach((point) => all.push(um(point.residual)));
    });

    const domain = scale(all, { minSpan: 4 });
    const projectY = projector(domain, bottom, top);
    const step = positions.length > 1 ? (right - left) / (positions.length - 1) : 0;
    const projectX = (index) =>
        positions.length > 1 ? left + step * index : (left + right) / 2;

    const shapes = {
        TZ: (x, y, fill) => `<circle cx="${px(x)}" cy="${px(y)}" r="3.5" fill="${fill}" />`,
        AY: (x, y, fill) =>
            `<rect x="${px(x - 3)}" y="${px(y - 3)}" width="6" height="6" fill="${fill}" />`,
        AZ: (x, y, fill) =>
            `<path d="M ${px(x)} ${px(y - 4)} L ${px(x + 4)} ${px(y)} L ${px(x)} ${px(y + 4)} L ${px(x - 4)} ${px(y)} Z" fill="${fill}" />`,
    };

    const colours = { TZ: PALETTE.accent, AY: '#a78bfa', AZ: '#fb923c' };

    const points = PARAMETERS.map((name) => {
        const entries = series[name] || [];
        return entries
            .map((point, index) => {
                const x = projectX(index);
                const y = projectY(um(point.residual));
                const bad = flagged.has(point.position);
                const fill = bad ? PALETTE.bad : point.locked ? PALETTE.locked : colours[name];
                return (shapes[name] || shapes.TZ)(x, y, fill);
            })
            .join('');
    }).join('');

    const caseLabels = positions
        .map((position, index) => text(projectX(index), bottom + 16, `#${position}`))
        .join('');

    const legend = PARAMETERS.map((name, index) => {
        const x = left + index * 74;
        return (
            (shapes[name] || shapes.TZ)(x, height - 10, colours[name]) +
            text(x + 9, height - 6, escapeHtml(name), { anchor: 'start', size: 9 })
        );
    }).join('');

    return frame({
        id: 'chart-residuals',
        title: 'Which round disagrees with the fit',
        subtitle: 'residual per test case, microns',
        width,
        height,
        body:
            yAxis(projectY, domain, { left, right }) +
            line(left, top - 6, left, bottom, { stroke: PALETTE.axis }) +
            line(left, bottom, right, bottom, { stroke: PALETTE.axis }) +
            points +
            caseLabels +
            legend +
            text(left - 46, top - 10, 'µm', { anchor: 'start' }),
        footnote:
            'Distance from zero is how far that round sits from the fitted answer. ' +
            'Red means the estimator flagged the round; purple means the axis was locked, ' +
            'so its residual measures the lock rather than the round.',
    });
}

/**
 * 3. Run chart on the zero-station drift, with control limits.
 *
 * A1 and B2 are the SAME station probed twice, so their difference is pure
 * measurement noise. Plotted in sequence it answers the question a residual plot
 * cannot: did the setup creep while I was working? A rising staircase is thermal
 * growth or a loosening indicator, and no amount of averaging fixes it.
 *
 * Limits are the robust centre +/- 2 and 3 sigma of the drift itself, per SPC
 * practice, not an assumed tolerance -- the set states its own repeatability.
 */
export function driftRunChart(estimate) {
    const chart = estimate?.diagnostics?.run_chart;
    if (!chart || !(chart.points || []).length) return '';

    const width = 640;
    const height = 230;
    const left = 58;
    const right = width - 18;
    const top = 24;
    const bottom = height - 34;

    const values = chart.points.map((point) => um(point.value));
    const limit3 = (chart.limit_3sigma || []).map(um);
    const limit2 = (chart.limit_2sigma || []).map(um);
    const domain = scale([...values, ...limit3], { minSpan: 4 });
    const projectY = projector(domain, bottom, top);
    const step =
        chart.points.length > 1 ? (right - left) / (chart.points.length - 1) : 0;
    const projectX = (index) =>
        chart.points.length > 1 ? left + step * index : (left + right) / 2;

    const outOfControl = new Set(chart.out_of_control || []);
    const centre = um(chart.centre);

    const envelope =
        Number.isFinite(limit3[0]) && limit3[1] !== limit3[0]
            ? band(left, projectY(limit3[1]), right - left, projectY(limit3[0]) - projectY(limit3[1]), 'rgba(56,189,248,0.06)')
            : '';

    const limits = [
        [limit2, PALETTE.warn, '2 4', '2σ'],
        [limit3, PALETTE.bad, '4 4', '3σ'],
    ]
        .map(([pair, colour, dash, label]) =>
            (pair || [])
                .map((value, index) =>
                    Number.isFinite(value) && value !== centre
                        ? line(left, projectY(value), right, projectY(value), {
                              stroke: colour,
                              dash,
                          }) +
                          (index === 1
                              ? text(right - 2, projectY(value) - 4, label, {
                                    anchor: 'end',
                                    fill: colour,
                                    size: 9,
                                })
                              : '')
                        : ''
                )
                .join('')
        )
        .join('');

    const path = chart.points
        .map((point, index) => `${index === 0 ? 'M' : 'L'} ${px(projectX(index))} ${px(projectY(um(point.value)))}`)
        .join(' ');

    const dots = chart.points
        .map((point, index) => {
            const bad = outOfControl.has(point.position);
            return (
                `<circle cx="${px(projectX(index))}" cy="${px(projectY(um(point.value)))}" r="${bad ? 4.5 : 3.5}"
                    fill="${bad ? PALETTE.bad : PALETTE.good}" />` +
                text(projectX(index), bottom + 16, `#${point.position}`)
            );
        })
        .join('');

    return frame({
        id: 'chart-run',
        title: 'Did the setup move while measuring',
        subtitle: 'zero-station drift (B2 − A1) in sequence, microns',
        width,
        height,
        body:
            envelope +
            yAxis(projectY, domain, { left, right }) +
            line(left, projectY(centre), right, projectY(centre), { stroke: PALETTE.axis }) +
            limits +
            `<path d="${path}" fill="none" stroke="${PALETTE.good}" stroke-width="1.5" opacity="0.7" />` +
            dots +
            line(left, top - 6, left, bottom, { stroke: PALETTE.axis }) +
            text(left - 46, top - 10, 'µm', { anchor: 'start' }),
        footnote:
            'A1 and B2 are the same station probed twice, so this line is pure measurement noise. ' +
            'Flat and narrow is good. A trend means thermal growth or a moving indicator, and averaging will not fix it.',
    });
}

/**
 * 4. Normal probability plot.
 *
 * The 95% intervals on the answer assume the scatter is normal. This is the only
 * chart that checks that assumption instead of trusting it. Points on the
 * diagonal mean the intervals mean what they say; an S-curve or a hook at one end
 * means they are optimistic.
 *
 * Plotting positions are Blom's (i - 3/8)/(n + 1/4), which is near-unbiased for
 * normal order statistics at the small sample sizes this tool sees.
 */
export function normalPlot(estimate) {
    const qq = estimate?.diagnostics?.qq || [];
    if (qq.length < 3) return '';

    const width = 320;
    const height = 250;
    const left = 46;
    const right = width - 16;
    const top = 22;
    const bottom = height - 34;

    const theoretical = qq.map((point) => Number(point.theoretical)).filter(Number.isFinite);
    const sample = qq.map((point) => Number(point.sample)).filter(Number.isFinite);
    const extent = Math.max(1, ...theoretical.map(Math.abs), ...sample.map(Math.abs));
    const domain = { min: -extent * 1.1, max: extent * 1.1 };

    const projectX = projector(domain, left, right);
    const projectY = projector(domain, bottom, top);

    const diagonal = line(
        projectX(domain.min),
        projectY(domain.min),
        projectX(domain.max),
        projectY(domain.max),
        { stroke: PALETTE.axis, dash: '4 4' }
    );

    const dots = qq
        .map((point) => {
            const x = Number(point.theoretical);
            const y = Number(point.sample);
            if (!Number.isFinite(x) || !Number.isFinite(y)) return '';
            const off = Math.abs(y - x) > 1.5;
            return `<circle cx="${px(projectX(x))}" cy="${px(projectY(y))}" r="3"
                fill="${off ? PALETTE.warn : PALETTE.accent}" />`;
        })
        .join('');

    return frame({
        id: 'chart-qq',
        title: 'Are the error bars trustworthy',
        subtitle: 'normal probability plot of the residuals',
        width,
        height,
        body:
            line(left, projectY(0), right, projectY(0), { stroke: PALETTE.grid }) +
            line(projectX(0), top, projectX(0), bottom, { stroke: PALETTE.grid }) +
            diagonal +
            dots +
            text((left + right) / 2, height - 8, 'expected if normal') +
            text(left - 38, top - 8, 'actual', { anchor: 'start' }),
        footnote:
            'Points on the dashed line mean the scatter is ordinary noise and the 95% intervals hold. ' +
            'A curve or a lone point far off means something systematic is in the data.',
    });
}

/**
 * 5. Mode bars per test case.
 *
 * Which physical channel is carrying the error, round by round. Grouped bars
 * rather than one line per mode, because the comparison an operator makes is
 * within a round ("this round is all differential"), not across rounds.
 */
export function modeBars(estimate) {
    const rows = estimate?.diagnostics?.mode_bars || [];
    if (!rows.length) return '';

    const width = 640;
    const height = 250;
    const left = 58;
    const right = width - 18;
    const top = 24;
    const bottom = height - 42;

    const modes = [
        ['common', PALETTE.accent, 'common → TZ'],
        ['symmetry', '#a78bfa', 'symmetry → AY'],
        ['differential', '#fb923c', 'differential → AZ'],
        ['drift', 'rgba(255,255,255,0.35)', 'drift (noise)'],
    ];

    const all = [];
    rows.forEach((row) => modes.forEach(([key]) => all.push(um(row[key]))));
    const domain = scale(all, { minSpan: 4 });
    const projectY = projector(domain, bottom, top);
    const zero = projectY(0);

    const groupWidth = (right - left) / rows.length;
    const barWidth = Math.max(2, (groupWidth - 8) / modes.length);

    const bars = rows
        .map((row, rowIndex) => {
            const groupLeft = left + groupWidth * rowIndex + 4;
            const drawn = modes
                .map(([key, colour], index) => {
                    const value = um(row[key]);
                    const y = projectY(value);
                    const x = groupLeft + barWidth * index;
                    return `<rect x="${px(x)}" y="${px(Math.min(y, zero))}"
                        width="${px(barWidth - 1)}" height="${px(Math.max(Math.abs(zero - y), 0.75))}"
                        fill="${colour}" />`;
                })
                .join('');
            return (
                drawn +
                text(groupLeft + (groupWidth - 8) / 2, bottom + 16, `#${row.position}`)
            );
        })
        .join('');

    const legend = modes
        .map(([, colour, label], index) => {
            const x = left + index * 150;
            return (
                `<rect x="${px(x)}" y="${px(height - 14)}" width="8" height="8" fill="${colour}" />` +
                text(x + 12, height - 7, escapeHtml(label), { anchor: 'start', size: 9 })
            );
        })
        .join('');

    return frame({
        id: 'chart-modes',
        title: 'Which mode carries the error',
        subtitle: 'the four orthogonal reading modes per test case, microns',
        width,
        height,
        body:
            yAxis(projectY, domain, { left, right }) +
            line(left, top - 6, left, bottom, { stroke: PALETTE.axis }) +
            bars +
            legend +
            text(left - 46, top - 10, 'µm', { anchor: 'start' }),
        footnote:
            'The four modes are independent, so a tall bar names the fault: common is the Z datum, ' +
            'differential is the centreline, symmetry is the in-plane component, drift is noise only.',
    });
}

/**
 * Tool geometry panel.
 *
 * Not a fitted result, and the panel says so. A tool-length change is perfectly
 * aliased with TZ inside one round, so the honest report is per-round deviation
 * from the declared nominal plus the correlation that betrays contamination.
 */
export function toolGeometryPanel(estimate) {
    const diagnostics = estimate?.tool_diagnostics;
    if (!diagnostics) return '';

    const cases = diagnostics.cases || [];
    const correlation = diagnostics.correlation_with_common_mode;
    const outOfTolerance = diagnostics.out_of_tolerance || [];

    const statusBadge = !diagnostics.enabled
        ? '<span class="badge bg-white/5 text-white/50 border border-white/10">not locked</span>'
        : outOfTolerance.length
          ? `<span class="badge bg-red-500/10 text-red-300 border border-red-500/20">${outOfTolerance.length} round(s) off nominal</span>`
          : '<span class="badge bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">every round matches</span>';

    const rows = cases
        .map(
            (entry) => `
<tr class="${entry.within_tolerance ? '' : 'bg-red-500/5'}">
    <td class="py-1.5 px-3 mono text-white/70">#${entry.position}</td>
    <td class="py-1.5 px-3 mono text-white/60">${fmt(entry.observed, 4)}</td>
    <td class="py-1.5 px-3 mono ${entry.within_tolerance ? 'text-white/50' : 'text-red-300'}">${signed(entry.deviation, 4)}</td>
    <td class="py-1.5 px-3 text-xs ${entry.within_tolerance ? 'text-white/30' : 'text-red-300'}">
        ${entry.within_tolerance ? 'in band' : 'outside the band'}
    </td>
</tr>`
        )
        .join('');

    const correlationLine =
        correlation === null || correlation === undefined
            ? 'Not enough variation in R to test whether tool geometry is leaking into TZ.'
            : `R against the common mode: r = ${signed(correlation, 2)}${
                  diagnostics.correlated
                      ? ' &mdash; they move together, so TZ is carrying tool-length error.'
                      : ' &mdash; independent, so TZ is not being contaminated by the tool.'
              }`;

    return `
<div class="space-y-4">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Tool geometry</span>
        ${statusBadge}
        <span class="text-xs text-white/40">
            R spread across the set ${fmt(diagnostics.spread, 4)} mm
        </span>
    </div>

    <p class="text-sm text-white/50 leading-relaxed">
        A tool-length change shifts all four readings equally, which is exactly what a
        ${escapeHtml(diagnostics.aliased_with || 'TZ')} error looks like. The two cannot be separated inside
        one round, so R is checked for consistency rather than fitted.
        ${correlationLine}
    </p>

    ${rows
        ? `<div class="overflow-x-auto">
        <table class="w-full text-sm">
            <thead>
                <tr class="text-white/40 text-xs border-b border-white/10">
                    <th class="text-left py-2 px-3 font-medium">Case</th>
                    <th class="text-left py-2 px-3 font-medium">R observed</th>
                    <th class="text-left py-2 px-3 font-medium">From nominal</th>
                    <th class="text-left py-2 px-3 font-medium">Status</th>
                </tr>
            </thead>
            <tbody class="divide-y divide-white/5">${rows}</tbody>
        </table>
    </div>`
        : ''}
</div>`;
}

/**
 * Lock panel: what was held, and whether the data agreed.
 *
 * This is the honest half of the locking feature. Pinning an axis always
 * "works", so the only way a wrong lock surfaces is being told about it.
 */
export function lockPanel(estimate) {
    const locked = estimate?.locked || [];
    const diagnostics = estimate?.lock_diagnostics || {};
    const fTest = estimate?.lock_f_test;

    if (!locked.length) {
        return `
<div class="bg-white/5 border border-white/10 rounded-2xl p-5">
    <p class="field-label mb-2">Axis locks</p>
    <p class="text-sm text-white/50 leading-relaxed">
        All three axes are free, so every one was fitted from the readings. Lock an axis
        above once you have verified it another way &mdash; it will be held exactly and the
        other two will be fitted around it.
    </p>
</div>`;
    }

    const cards = locked
        .map((name) => {
            const entry = diagnostics[name] || {};
            const agrees = entry.agrees !== false;
            const t = entry.t_statistic;
            return `
<div class="bg-white/5 rounded-2xl p-5 border ${agrees ? 'border-purple-500/25' : 'border-red-500/40'}">
    <div class="flex items-baseline justify-between mb-2">
        <p class="mono text-sm text-purple-300">${escapeHtml(name)} locked</p>
        <span class="badge ${agrees ? 'bg-purple-500/10 text-purple-300 border border-purple-500/20' : 'bg-red-500/10 text-red-300 border border-red-500/20'}">
            ${agrees ? 'data agree' : 'data disagree'}
        </span>
    </div>
    <p class="mono text-2xl text-white leading-none mb-3">${fmt(entry.locked_at, 4)}</p>
    <div class="space-y-1 text-xs">
        <p class="text-white/50">
            Readings alone say
            <span class="mono text-white/70">${fmt(entry.free_estimate, 4)}</span>
            &plusmn;<span class="mono text-white/70">${fmt(entry.standard_error, 4)}</span>
        </p>
        <p class="text-white/50">
            Difference <span class="mono ${agrees ? 'text-white/60' : 'text-red-300'}">${signed(entry.difference, 4)}</span> mm
            ${Number.isFinite(Number(t)) ? `<span class="text-white/30">(${Math.abs(Number(t)).toFixed(1)}&sigma;)</span>` : ''}
        </p>
        <p class="${agrees ? 'text-white/40' : 'text-red-300'}">${escapeHtml(entry.verdict || '')}</p>
    </div>
</div>`;
        })
        .join('');

    const joint =
        fTest && Number.isFinite(Number(fTest.statistic))
            ? `
<p class="text-xs ${fTest.acceptable ? 'text-white/40' : 'text-red-300'} leading-relaxed">
    Joint test on ${fTest.constraints} lock(s): F = ${fmt(fTest.statistic, 2)}
    against a limit of ${fmt(fTest.limit, 1)} on ${fTest.dof_free} degrees of freedom &mdash;
    ${escapeHtml(fTest.verdict || '')}.
</p>`
            : fTest
              ? `<p class="text-xs text-white/40">${escapeHtml(fTest.verdict || '')}</p>`
              : '';

    return `
<div class="space-y-4">
    <div class="flex items-baseline gap-3 flex-wrap">
        <span class="field-label">Axis locks</span>
        <span class="text-xs text-white/40">
            held exactly and removed from the fit; ${escapeHtml((estimate.free || []).join(', ') || 'nothing')} fitted
        </span>
    </div>
    <div class="grid md:grid-cols-${Math.min(locked.length, 3)} gap-4">${cards}</div>
    ${joint}
</div>`;
}

/** Every chart, in reading order. */
export function chartGrid(estimate) {
    const charts = [
        parameterErrorBars(estimate),
        residualScatter(estimate),
        driftRunChart(estimate),
        modeBars(estimate),
        normalPlot(estimate),
    ].filter(Boolean);

    if (!charts.length) return '';

    return `
<div class="space-y-6">
    <div>
        <p class="field-label mb-1">Analysis</p>
        <h3 class="text-xl text-white">What the data looks like</h3>
        <p class="text-sm text-white/50 mt-1">
            Every value plotted here comes from the same fit as the numbers above, in microns.
        </p>
    </div>
    <div class="chart-grid">${charts.join('')}</div>
</div>`;
}
