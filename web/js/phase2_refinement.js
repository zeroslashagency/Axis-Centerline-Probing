/**
 * Phase 2: TZ/AY/AZ Refinement Controller
 * 
 * Manages Phase 2 refinement workflow UI and logic.
 */

(function() {
  'use strict';
  
  // Module state
  let currentRefinementId = null;
  let refinementConfig = null;
  let iterations = [];
  
  // ========================================================================
  // INITIALIZATION
  // ========================================================================
  
  function init() {
    console.log('Phase 2 Refinement module initialized');
    
    // Bind event handlers
    document.getElementById('phase2-configure-btn')?.addEventListener('click', handleConfigureRefinement);
    document.getElementById('phase2-analyze-btn')?.addEventListener('click', handleAnalyze);
    document.getElementById('phase2-iterate-btn')?.addEventListener('click', handleIterate);
    document.getElementById('phase2-auto-loop-btn')?.addEventListener('click', handleAutoLoop);
    document.getElementById('phase2-finalize-btn')?.addEventListener('click', handleFinalize);
    
    // Load saved state
    loadSavedState();
    
    // Check if Phase 1 complete
    checkPhase1Status();
  }
  
  // ========================================================================
  // PHASE 1 INTEGRATION
  // ========================================================================
  
  function checkPhase1Status() {
    const optimalG = sessionStorage.getItem('phase1_optimal_g');
    const phase1Complete = sessionStorage.getItem('phase1_complete');
    
    if (phase1Complete === 'true' && optimalG) {
      // Pre-fill optimal G from Phase 1
      const gInput = document.getElementById('phase2-optimal-g');
      if (gInput) {
        gInput.value = parseFloat(optimalG).toFixed(3);
        gInput.disabled = true;
      }
      
      showStatus(`Phase 1 complete! Optimal G = ${optimalG} mm loaded`, 'success');
    } else {
      showStatus('Phase 1 not complete. Please complete Phase 1 G-sweep first.', 'warning');
    }
  }
  
  // ========================================================================
  // CONFIGURE REFINEMENT
  // ========================================================================
  
  async function handleConfigureRefinement() {
    try {
      // Get optimal G (from Phase 1 or manual input)
      const optimalGInput = document.getElementById('phase2-optimal-g');
      const optimalG = parseFloat(optimalGInput.value);
      
      // Get initial TZ/AY/AZ
      const initialTZ = parseFloat(document.getElementById('phase2-initial-tz').value);
      const initialAY = parseFloat(document.getElementById('phase2-initial-ay').value);
      const initialAZ = parseFloat(document.getElementById('phase2-initial-az').value);
      
      // Get configuration
      const maxIterations = parseInt(document.getElementById('phase2-max-iterations')?.value || 10);
      const convergenceThreshold = parseFloat(document.getElementById('phase2-threshold')?.value || 0.01);
      
      // Validate
      if (isNaN(optimalG) || isNaN(initialTZ) || isNaN(initialAY) || isNaN(initialAZ)) {
        alert('Please enter valid parameters (G, TZ, AY, AZ)');
        return;
      }
      
      showStatus('Configuring refinement...', 'info');
      
      // Call API
      const result = await PhaseAPI.phase2.configureRefinement(
        optimalG, initialTZ, initialAY, initialAZ,
        maxIterations, convergenceThreshold
      );
      
      // Store config
      currentRefinementId = result.refinement_id;
      refinementConfig = result;
      iterations = [];
      
      // Save state
      saveState();
      
      // Update UI
      showStatus(`Refinement configured! ID: ${currentRefinementId}`, 'success');
      document.getElementById('phase2-refinement-info').textContent = 
        `Refinement ID: ${currentRefinementId} | Max iterations: ${maxIterations}`;
      
      // Enable measurement section
      document.getElementById('phase2-measurement-section').style.display = 'block';
      
      // Set current TZ/AY/AZ to initial values
      updateCurrentParameters(initialTZ, initialAY, initialAZ);
      
    } catch (err) {
      showStatus('Failed to configure refinement: ' + err.message, 'error');
    }
  }
  
  function updateCurrentParameters(tz, ay, az) {
    document.getElementById('phase2-current-tz').value = tz.toFixed(3);
    document.getElementById('phase2-current-ay').value = ay.toFixed(3);
    document.getElementById('phase2-current-az').value = az.toFixed(3);
  }
  
  // ========================================================================
  // ANALYZE MEASUREMENT
  // ========================================================================
  
  async function handleAnalyze() {
    try {
      if (!currentRefinementId) {
        alert('Please configure refinement first');
        return;
      }
      
      // Get current parameters
      const tz = parseFloat(document.getElementById('phase2-current-tz').value);
      const ay = parseFloat(document.getElementById('phase2-current-ay').value);
      const az = parseFloat(document.getElementById('phase2-current-az').value);
      
      // Get measurements
      const A1 = parseFloat(document.getElementById('phase2-A1').value);
      const A2 = parseFloat(document.getElementById('phase2-A2').value);
      const B1 = parseFloat(document.getElementById('phase2-B1').value);
      const B2 = parseFloat(document.getElementById('phase2-B2').value);
      
      // Validate
      if ([tz, ay, az, A1, A2, B1, B2].some(v => isNaN(v))) {
        alert('Please enter all values (TZ, AY, AZ, A1, A2, B1, B2)');
        return;
      }
      
      showStatus('Analyzing measurement...', 'info');
      
      // Call API
      const result = await PhaseAPI.phase2.analyze(
        currentRefinementId, tz, ay, az, A1, A2, B1, B2
      );
      
      // Display results
      displayAnalysisResults(result);
      
      showStatus('Analysis complete', 'success');
      
    } catch (err) {
      showStatus('Failed to analyze: ' + err.message, 'error');
    }
  }
  
  function displayAnalysisResults(result) {
    const resultsDiv = document.getElementById('phase2-analysis-results');
    
    let html = '<div class="analysis-results">';
    
    // Centerline
    html += `<div class="result-row">`;
    html += `<label>Centerline:</label>`;
    html += `<span class="${Math.abs(result.centerline) < 0.01 ? 'good' : 'needs-work'}">${result.centerline.toFixed(6)} mm</span>`;
    html += `</div>`;
    
    // Variance
    html += `<div class="result-row">`;
    html += `<label>Variance:</label>`;
    html += `<span class="${result.variance < 0.05 ? 'good' : 'needs-work'}">${result.variance.toFixed(3)} mm</span>`;
    html += `</div>`;
    
    // Rotation match
    html += `<div class="result-row">`;
    html += `<label>Rotation Match |A2-B1|:</label>`;
    html += `<span class="${result.rotation_match < 0.02 ? 'good' : 'needs-work'}">${result.rotation_match.toFixed(3)} mm</span>`;
    html += `</div>`;
    
    // Quality
    html += `<div class="result-row">`;
    html += `<label>Quality:</label>`;
    html += `<span class="quality-${result.quality}">${result.quality}</span>`;
    html += `</div>`;
    
    // Convergence status
    if (result.converged) {
      html += `<div class="convergence-status converged">`;
      html += `<strong>✓ CONVERGED!</strong><br>${result.convergence_reason}`;
      html += `</div>`;
      
      // Show finalize button
      document.getElementById('phase2-finalize-section').style.display = 'block';
    } else {
      html += `<div class="convergence-status not-converged">`;
      html += `<strong>Not Converged</strong><br>`;
      if (result.convergence_reason) {
        html += result.convergence_reason;
      }
      html += `</div>`;
      
      // Show suggested adjustments
      if (result.suggested_adjustment) {
        html += displaySuggestedAdjustments(result.suggested_adjustment);
      }
    }
    
    html += '</div>';
    
    resultsDiv.innerHTML = html;
    resultsDiv.style.display = 'block';
  }
  
  function displaySuggestedAdjustments(adjustment) {
    let html = '<div class="suggested-adjustments">';
    html += '<h4>Suggested Adjustments</h4>';
    
    if (adjustment.delta_tz !== null) {
      html += `<div class="adjustment-row">`;
      html += `<label>ΔTZ:</label>`;
      html += `<span>${adjustment.delta_tz > 0 ? '+' : ''}${adjustment.delta_tz.toFixed(3)} mm → ${adjustment.next_tz.toFixed(3)} mm</span>`;
      html += `</div>`;
    }
    
    if (adjustment.delta_ay !== null) {
      html += `<div class="adjustment-row">`;
      html += `<label>ΔAY:</label>`;
      html += `<span>${adjustment.delta_ay > 0 ? '+' : ''}${adjustment.delta_ay.toFixed(3)} mm → ${adjustment.next_ay.toFixed(3)} mm</span>`;
      html += `</div>`;
    }
    
    if (adjustment.delta_az !== null) {
      html += `<div class="adjustment-row">`;
      html += `<label>ΔAZ:</label>`;
      html += `<span>${adjustment.delta_az > 0 ? '+' : ''}${adjustment.delta_az.toFixed(3)} mm → ${adjustment.next_az.toFixed(3)} mm</span>`;
      html += `</div>`;
    }
    
    html += `<button id="apply-adjustments-btn" class="btn-primary">Apply Suggested Adjustments</button>`;
    html += '</div>';
    
    // Bind apply button
    setTimeout(() => {
      document.getElementById('apply-adjustments-btn')?.addEventListener('click', () => {
        applyAdjustments(adjustment.next_tz, adjustment.next_ay, adjustment.next_az);
      });
    }, 100);
    
    return html;
  }
  
  function applyAdjustments(nextTZ, nextAY, nextAZ) {
    updateCurrentParameters(nextTZ, nextAY, nextAZ);
    showStatus('Adjustments applied. Please re-measure and analyze.', 'info');
  }
  
  // ========================================================================
  // ITERATE REFINEMENT
  // ========================================================================
  
  async function handleIterate() {
    try {
      if (!currentRefinementId) {
        alert('Please configure refinement first');
        return;
      }
      
      // Get current parameters
      const tz = parseFloat(document.getElementById('phase2-current-tz').value);
      const ay = parseFloat(document.getElementById('phase2-current-ay').value);
      const az = parseFloat(document.getElementById('phase2-current-az').value);
      
      // Get measurements
      const A1 = parseFloat(document.getElementById('phase2-A1').value);
      const A2 = parseFloat(document.getElementById('phase2-A2').value);
      const B1 = parseFloat(document.getElementById('phase2-B1').value);
      const B2 = parseFloat(document.getElementById('phase2-B2').value);
      
      // Validate
      if ([tz, ay, az, A1, A2, B1, B2].some(v => isNaN(v))) {
        alert('Please enter all values');
        return;
      }
      
      showStatus('Recording iteration...', 'info');
      
      // Call API
      const result = await PhaseAPI.phase2.iterate(
        currentRefinementId, tz, ay, az, A1, A2, B1, B2
      );
      
      // Store iteration
      iterations.push(result);
      saveState();
      
      // Update iteration table
      updateIterationTable();
      
      // Check convergence
      if (result.converged) {
        showStatus(`✓ Converged at iteration ${result.iteration}!`, 'success');
        document.getElementById('phase2-finalize-section').style.display = 'block';
      } else {
        showStatus(`Iteration ${result.iteration} recorded`, 'success');
        
        // Apply suggested adjustments
        if (result.next_tz !== null) {
          updateCurrentParameters(result.next_tz, result.next_ay, result.next_az);
          showStatus('Next parameters suggested. Please re-measure.', 'info');
        }
      }
      
      // Clear measurement inputs for next iteration
      clearMeasurementInputs();
      
    } catch (err) {
      showStatus('Failed to record iteration: ' + err.message, 'error');
    }
  }
  
  function updateIterationTable() {
    const tbody = document.getElementById('phase2-iteration-table-body');
    tbody.innerHTML = '';
    
    iterations.forEach(iter => {
      const row = document.createElement('tr');
      row.className = iter.converged ? 'converged-row' : '';
      
      row.innerHTML = `
        <td>${iter.iteration}</td>
        <td>${iter.quality_metrics ? 
          `${iter.quality_metrics.centerline.toFixed(6)} mm<br>
           <span class="quality-${iter.quality}">${iter.quality}</span>` : 
          'N/A'}</td>
        <td>${(iter.quality_metrics && iter.quality_metrics.variance) ? iter.quality_metrics.variance.toFixed(3) + ' mm' : 'N/A'}</td>
        <td>${iter.converged ? '✓ Yes' : '✗ No'}</td>
        <td>${iter.convergence_reason || '—'}</td>
      `;
      
      tbody.appendChild(row);
    });
    
    // Show iteration section
    document.getElementById('phase2-iteration-section').style.display = 'block';
  }
  
  function clearMeasurementInputs() {
    document.getElementById('phase2-A1').value = '';
    document.getElementById('phase2-A2').value = '';
    document.getElementById('phase2-B1').value = '';
    document.getElementById('phase2-B2').value = '';
  }
  
  // ========================================================================
  // AUTONOMOUS LOOP (PLACEHOLDER)
  // ========================================================================
  
  async function handleAutoLoop() {
    alert('Autonomous loop requires physical measurement callback. Use manual iterate for now.');
    // In production, this would prompt for measurement at each step
  }
  
  // ========================================================================
  // FINALIZE CALIBRATION
  // ========================================================================
  
  async function handleFinalize() {
    try {
      if (!currentRefinementId) {
        alert('No refinement session active');
        return;
      }
      
      // Get final status
      const status = await PhaseAPI.phase2.getStatus(currentRefinementId);
      
      if (!status.converged) {
        if (!confirm('Refinement has not converged. Finalize anyway?')) {
          return;
        }
      }
      
      // Display final results
      displayFinalResults(status);
      
      showStatus('Calibration finalized!', 'success');
      
      // Save final state
      sessionStorage.setItem('phase2_complete', 'true');
      sessionStorage.setItem('phase2_final_parameters', JSON.stringify(status.final_parameters));
      
    } catch (err) {
      showStatus('Failed to finalize: ' + err.message, 'error');
    }
  }
  
  function displayFinalResults(status) {
    const resultsDiv = document.getElementById('phase2-final-results');
    
    let html = '<div class="final-results">';
    html += '<h3>✓ Calibration Complete</h3>';
    
    if (status.converged && status.final_parameters) {
      html += '<h4>Final Parameters</h4>';
      html += `<div class="parameter-row"><label>G (optimal):</label><span>${refinementConfig.optimal_g.toFixed(3)} mm</span></div>`;
      html += `<div class="parameter-row"><label>TZ:</label><span>${status.final_parameters.tz.toFixed(3)} mm</span></div>`;
      html += `<div class="parameter-row"><label>AY:</label><span>${status.final_parameters.ay.toFixed(3)} mm</span></div>`;
      html += `<div class="parameter-row"><label>AZ:</label><span>${status.final_parameters.az.toFixed(3)} mm</span></div>`;
      html += `<div class="parameter-row"><label>Iterations:</label><span>${status.convergence_iteration || status.iterations}</span></div>`;
    }
    
    html += '<button id="export-results-btn" class="btn-primary">Export Results</button>';
    html += '</div>';
    
    resultsDiv.innerHTML = html;
    resultsDiv.style.display = 'block';
    
    // Bind export button
    setTimeout(() => {
      document.getElementById('export-results-btn')?.addEventListener('click', handleExport);
    }, 100);
  }
  
  async function handleExport() {
    try {
      const sweepId = sessionStorage.getItem('phase1_sweep_id');
      const result = await PhaseAPI.shared.export('json', sweepId, currentRefinementId);
      
      // Download JSON
      const blob = new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `calibration_${currentRefinementId}.json`;
      a.click();
      URL.revokeObjectURL(url);
      
      showStatus('Results exported', 'success');
    } catch (err) {
      showStatus('Export failed: ' + err.message, 'error');
    }
  }
  
  // ========================================================================
  // STATE MANAGEMENT
  // ========================================================================
  
  function saveState() {
    const state = {
      currentRefinementId,
      refinementConfig,
      iterations
    };
    sessionStorage.setItem('phase2_state', JSON.stringify(state));
  }
  
  function loadSavedState() {
    const saved = sessionStorage.getItem('phase2_state');
    if (saved) {
      const state = JSON.parse(saved);
      currentRefinementId = state.currentRefinementId;
      refinementConfig = state.refinementConfig;
      iterations = state.iterations || [];
      
      // Restore UI
      if (refinementConfig) {
        document.getElementById('phase2-refinement-info').textContent = 
          `Refinement ID: ${currentRefinementId}`;
        document.getElementById('phase2-measurement-section').style.display = 'block';
        
        if (iterations.length > 0) {
          updateIterationTable();
        }
      }
    }
  }
  
  // ========================================================================
  // UI HELPERS
  // ========================================================================
  
  function showStatus(message, type = 'info') {
    const statusEl = document.getElementById('phase2-status');
    if (statusEl) {
      statusEl.textContent = message;
      statusEl.className = 'status status-' + type;
      statusEl.style.display = 'block';
    }
    console.log(`[Phase2] ${type.toUpperCase()}: ${message}`);
  }
  
  // ========================================================================
  // PUBLIC API
  // ========================================================================
  
  window.Phase2Controller = {
    init: init,
    getCurrentRefinementId: () => currentRefinementId,
    getIterations: () => iterations
  };
  
  // Auto-initialize when DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
  
})();
