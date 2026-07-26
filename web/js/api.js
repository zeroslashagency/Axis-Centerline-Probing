/**
 * API client for the /api/v2 calibration service.
 *
 * The only module that knows about HTTP.  Everything else works with plain
 * objects, so the UI can be tested against a fake client with no network.
 *
 * Deliberately does no arithmetic.  The previous prototype computed a predicted
 * angle in the browser using invented weights, which meant the number on screen
 * had no relationship to the Python model.  Every derived value here comes from
 * the server.
 */

/* global window */

/**
 * Where the API lives.
 *
 * Served from a real host (Vercel or any other deployment), the API is mounted
 * on the same origin, so a relative base is correct and needs no build-time
 * configuration. Opened from a local file or a static dev server on a different
 * port, fall back to the local Flask default.
 *
 * Returning '' for same-origin matters: it keeps every request relative, so the
 * deployment works under any domain without a rebuild.
 */
function defaultBase() {
    if (typeof window === 'undefined' || !window.location) {
        return 'http://127.0.0.1:5001';
    }
    const { protocol, hostname, port } = window.location;
    if (protocol === 'file:') {
        return 'http://127.0.0.1:5001';
    }
    const isLocal = hostname === 'localhost' || hostname === '127.0.0.1';
    // A local static server (python -m http.server 8080) is not the API.
    if (isLocal && port !== '5001') {
        return 'http://127.0.0.1:5001';
    }
    return '';
}

const DEFAULT_BASE = defaultBase();

/** Error carrying the server's per-field validation map. */
export class ApiError extends Error {
    constructor(message, { status = 0, fields = {} } = {}) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.fields = fields;
    }

    /** True when the server rejected specific inputs rather than failing. */
    get isValidation() {
        return this.status === 400 && Object.keys(this.fields).length > 0;
    }
}

export class CalibrationApi {
    constructor(baseUrl = DEFAULT_BASE, fetchImpl) {
        this.baseUrl = baseUrl.replace(/\/$/, '');
        // Injectable so tests can drive the UI without a live server.
        this.fetchImpl = fetchImpl || ((...args) => window.fetch(...args));
    }

    async request(method, path, body) {
        const options = { method, headers: {} };
        if (body !== undefined) {
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(body);
        }

        let response;
        try {
            response = await this.fetchImpl(this.baseUrl + path, options);
        } catch (cause) {
            // A network failure is the single most likely problem on a shop
            // floor: the API simply is not running. Say so plainly instead of
            // surfacing "Failed to fetch". The advice differs by deployment --
            // telling someone on a hosted URL to run a Python command is noise.
            throw new ApiError(
                this.baseUrl
                    ? 'Cannot reach the calibration API. Start it with: python3 -m src.api.server'
                    : 'Cannot reach the calibration API on this server. Check the deployment logs.',
                { status: 0 }
            );
        }

        const text = await response.text();
        let payload = null;
        if (text) {
            try {
                payload = JSON.parse(text);
            } catch {
                payload = null;
            }
        }

        if (!response.ok) {
            const message = (payload && payload.error) || `HTTP ${response.status}`;
            throw new ApiError(message, {
                status: response.status,
                fields: (payload && payload.fields) || {},
            });
        }

        return payload;
    }

    health() {
        return this.request('GET', '/api/v2/health');
    }

    schema() {
        return this.request('GET', '/api/v2/schema');
    }

    createRun({ machineLabel = '', rotaryAxis = 'A' } = {}) {
        return this.request('POST', '/api/v2/runs', {
            machine_label: machineLabel,
            rotary_axis: rotaryAxis,
        });
    }

    getRun(runId) {
        return this.request('GET', `/api/v2/runs/${encodeURIComponent(runId)}`);
    }

    listRuns() {
        return this.request('GET', '/api/v2/runs');
    }

    /**
     * Fit TZ/AY/AZ jointly across a batch of test cases.
     *
     * Stateless: no run is created, so the operator can re-key a cell and
     * re-fit as often as they like without leaving records behind.
     *
     * `locks` pins axes at exact values ({TZ: 607.68, AY: null, AZ: null});
     * `toolLock` declares the nominal reference tool reading. Both are omitted
     * entirely when nothing is locked, so an unlocked request looks exactly like
     * it did before this feature existed.
     */
    estimate(testCases, locks = null, toolLock = null) {
        const body = { test_cases: testCases };

        if (locks && Object.values(locks).some((value) => value !== null && value !== undefined)) {
            body.locks = locks;
        }
        if (toolLock && toolLock.nominal !== null && toolLock.nominal !== undefined) {
            body.tool_lock = toolLock;
        }

        return this.request('POST', '/api/v2/estimate', body);
    }

    /**
     * Score hand-adjusted master data against the rounds that were measured.
     *
     * Runs the estimator's physics forwards on the server rather than duplicating
     * it here: the browser would otherwise hold a second copy of the mode basis,
     * and the two would eventually disagree.
     */
    adjust(testCases, candidate) {
        return this.request('POST', '/api/v2/adjust', {
            test_cases: testCases,
            candidate,
        });
    }

    previewTrial(runId, trial) {
        return this.request('POST', `/api/v2/runs/${encodeURIComponent(runId)}/preview`, trial);
    }

    addTrial(runId, trial) {
        return this.request('POST', `/api/v2/runs/${encodeURIComponent(runId)}/trials`, trial);
    }

    updateTrial(runId, index, trial) {
        return this.request(
            'PUT',
            `/api/v2/runs/${encodeURIComponent(runId)}/trials/${index}`,
            trial
        );
    }

    deleteTrial(runId, index) {
        return this.request(
            'DELETE',
            `/api/v2/runs/${encodeURIComponent(runId)}/trials/${index}`
        );
    }

    exportUrl(runId) {
        return `${this.baseUrl}/api/v2/runs/${encodeURIComponent(runId)}/export.csv`;
    }
}

/**
 * Build a trial payload from raw form strings.
 *
 * No validation and no coercion beyond trimming: the server owns validation, and
 * duplicating those rules here is how the two drift apart. Empty strings are
 * passed through so the server can name the missing field.
 */
export function buildTrialPayload({ machine, master, readings, angles, gValue, label }) {
    const body = {
        machine: { x: machine.x, y: machine.y, z: machine.z },
        master: { TZ: master.TZ, AY: master.AY, AZ: master.AZ },
        readings: {
            tool_output: readings.tool_output,
            A1: readings.A1,
            A2: readings.A2,
            B1: readings.B1,
            B2: readings.B2,
        },
        g_value: gValue === '' || gValue === undefined ? null : gValue,
        label: (label || '').trim(),
    };

    // Omit the key entirely when no angle was entered, so the server applies its
    // nominal defaults rather than receiving an empty object to interpret.
    if (angles && Object.keys(angles).length > 0) {
        body.readings.angles = angles;
    }

    return body;
}
