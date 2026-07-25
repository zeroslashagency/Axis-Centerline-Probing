/**
 * Phase API Client — JavaScript API wrapper for Flask backend
 * 
 * Provides clean interface to Phase 1 and Phase 2 REST endpoints.
 */

const PhaseAPI = (function() {
  'use strict';
  
  // Configuration
  const API_BASE_URL = 'http://localhost:5001';  // Avoid port 5000 (AirPlay)
  
  // Helper: Make HTTP request
  async function request(method, endpoint, data = null) {
    const options = {
      method: method,
      headers: {
        'Content-Type': 'application/json'
      }
    };
    
    if (data) {
      options.body = JSON.stringify(data);
    }
    
    try {
      const response = await fetch(API_BASE_URL + endpoint, options);
      const result = await response.json();
      
      if (!response.ok) {
        throw new Error(result.error || `HTTP ${response.status}`);
      }
      
      return result;
    } catch (err) {
      console.error('API request failed:', method, endpoint, err);
      throw err;
    }
  }
  
  // ========================================================================
  // PHASE 1: G-SWEEP API
  // ========================================================================
  
  const Phase1 = {
    /**
     * Configure a new G-sweep session.
     * 
     * @param {number} baselineTZ - Fixed TZ value (mm)
     * @param {number} baselineAY - Fixed AY value (mm)
     * @param {number} baselineAZ - Fixed AZ value (mm)
     * @param {number} gStart - Starting G value (mm, default 0.0)
     * @param {number} gEnd - Ending G value (mm, default 1.0)
     * @param {number} gStep - Step size (mm, default 0.1)
     * @returns {Promise} {sweep_id, trial_count, g_values, config}
     */
    configureSweep: function(baselineTZ, baselineAY, baselineAZ, gStart = 0.0, gEnd = 1.0, gStep = 0.1) {
      return request('POST', '/api/phase1/g-sweep/configure', {
        baseline_tz: baselineTZ,
        baseline_ay: baselineAY,
        baseline_az: baselineAZ,
        g_start: gStart,
        g_end: gEnd,
        g_step: gStep
      });
    },
    
    /**
     * Record a single G-sweep trial.
     * 
     * @param {string} sweepId - G-sweep session ID
     * @param {number} gValue - G offset value for this trial (mm)
     * @param {number} A1 - Measurement at 0° (mm)
     * @param {number} A2 - Measurement at -90° (mm)
     * @param {number} B1 - Measurement at +90° (mm)
     * @param {number} B2 - Measurement at 0° final (mm)
     * @returns {Promise} {trial_number, g_value, centerline, variance, quality}
     */
    recordTrial: function(sweepId, gValue, A1, A2, B1, B2) {
      return request('POST', '/api/phase1/g-sweep/record-trial', {
        sweep_id: sweepId,
        g_value: gValue,
        measurement: { A1, A2, B1, B2 }
      });
    },
    
    /**
     * Get G-sweep analysis results.
     * 
     * @param {string} sweepId - G-sweep session ID
     * @returns {Promise} {trials, optimal_g, reasoning, charts_data}
     */
    getResults: function(sweepId) {
      return request('GET', `/api/phase1/g-sweep/results/${sweepId}`);
    },
    
    /**
     * Select optimal G value for the sweep.
     * 
     * @param {string} sweepId - G-sweep session ID
     * @param {number|null} gValue - G value to select (null = auto-select)
     * @returns {Promise} {optimal_g, phase1_complete}
     */
    selectOptimal: function(sweepId, gValue = null) {
      const body = { sweep_id: sweepId };
      if (gValue !== null) {
        body.g_value = gValue;
      }
      return request('POST', '/api/phase1/g-sweep/select-optimal', body);
    }
  };
  
  // ========================================================================
  // PHASE 2: TZ/AY/AZ REFINEMENT API
  // ========================================================================
  
  const Phase2 = {
    /**
     * Configure Phase 2 refinement session.
     * 
     * @param {number} optimalG - Optimal G from Phase 1 (mm)
     * @param {number} initialTZ - Initial TZ value (mm)
     * @param {number} initialAY - Initial AY value (mm)
     * @param {number} initialAZ - Initial AZ value (mm)
     * @param {number} maxIterations - Max iterations (default 10)
     * @param {number} convergenceThreshold - Convergence threshold (mm, default 0.01)
     * @returns {Promise} {refinement_id, optimal_g, max_iterations}
     */
    configureRefinement: function(optimalG, initialTZ, initialAY, initialAZ, maxIterations = 10, convergenceThreshold = 0.01) {
      return request('POST', '/api/phase2/configure', {
        optimal_g: optimalG,
        initial_tz: initialTZ,
        initial_ay: initialAY,
        initial_az: initialAZ,
        max_iterations: maxIterations,
        convergence_threshold: convergenceThreshold
      });
    },
    
    /**
     * Analyze current measurement and suggest adjustments.
     * 
     * @param {string} refinementId - Refinement session ID
     * @param {number} tz - Current TZ value (mm)
     * @param {number} ay - Current AY value (mm)
     * @param {number} az - Current AZ value (mm)
     * @param {number} A1 - Measurement at 0° (mm)
     * @param {number} A2 - Measurement at -90° (mm)
     * @param {number} B1 - Measurement at +90° (mm)
     * @param {number} B2 - Measurement at 0° final (mm)
     * @returns {Promise} {centerline, quality, converged, suggested_adjustment}
     */
    analyze: function(refinementId, tz, ay, az, A1, A2, B1, B2) {
      return request('POST', '/api/phase2/analyze', {
        refinement_id: refinementId,
        tz, ay, az,
        measurement: { A1, A2, B1, B2 }
      });
    },
    
    /**
     * Record a refinement iteration.
     * 
     * @param {string} refinementId - Refinement session ID
     * @param {number} tz - Current TZ value (mm)
     * @param {number} ay - Current AY value (mm)
     * @param {number} az - Current AZ value (mm)
     * @param {number} A1 - Measurement at 0° (mm)
     * @param {number} A2 - Measurement at -90° (mm)
     * @param {number} B1 - Measurement at +90° (mm)
     * @param {number} B2 - Measurement at 0° final (mm)
     * @returns {Promise} {iteration, converged, next_tz, next_ay, next_az}
     */
    iterate: function(refinementId, tz, ay, az, A1, A2, B1, B2) {
      return request('POST', '/api/phase2/refine/iterate', {
        refinement_id: refinementId,
        tz, ay, az,
        measurement: { A1, A2, B1, B2 }
      });
    },
    
    /**
     * Get refinement session status.
     * 
     * @param {string} refinementId - Refinement session ID
     * @returns {Promise} {iterations, converged, completion_status, latest_iteration, final_parameters}
     */
    getStatus: function(refinementId) {
      return request('GET', `/api/phase2/refine/status/${refinementId}`);
    }
  };
  
  // ========================================================================
  // SHARED API
  // ========================================================================
  
  const Shared = {
    /**
     * Get historical trial database.
     * 
     * @returns {Promise} {trials, count}
     */
    getHistoricalTrials: function() {
      return request('GET', '/api/historical-trials');
    },
    
    /**
     * Export calibration data.
     * 
     * @param {string} format - 'json' or 'csv'
     * @param {string|null} sweepId - Optional sweep ID
     * @param {string|null} refinementId - Optional refinement ID
     * @returns {Promise} Export data
     */
    export: function(format = 'json', sweepId = null, refinementId = null) {
      const body = { format };
      if (sweepId) body.sweep_id = sweepId;
      if (refinementId) body.refinement_id = refinementId;
      return request('POST', '/api/export', body);
    },
    
    /**
     * Health check.
     * 
     * @returns {Promise} {status, service, version}
     */
    health: function() {
      return request('GET', '/api/health');
    }
  };
  
  // ========================================================================
  // PUBLIC API
  // ========================================================================
  
  return {
    phase1: Phase1,
    phase2: Phase2,
    shared: Shared,
    
    // Expose base URL for debugging
    getBaseURL: function() {
      return API_BASE_URL;
    },
    
    // Test connection
    testConnection: async function() {
      try {
        const result = await Shared.health();
        console.log('✓ API connection successful:', result);
        return true;
      } catch (err) {
        console.error('✗ API connection failed:', err);
        return false;
      }
    }
  };
})();

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
  module.exports = PhaseAPI;
}
