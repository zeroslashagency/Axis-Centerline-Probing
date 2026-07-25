/**
 * Phase 1: G-Sweep Controller
 * 
 * Manages Phase 1 G-Offset Sweep workflow UI and logic.
 */

(function() {
  'use strict';
  
  // Module state
  let currentSweepId = null;
  let sweepConfig = null;
  let recordedTrials = [];
  
  // ========================================================================
  // INITIALIZATION
  // ========================================================================
  
  function init() {
    console.log('Phase 1 G-Sweep module initialized');
    
    // Bind event handlers
    document.getElementById('phase1-configure-btn')?.addEventListener('click', handleConfigureSweep);
    document.getElementById('phase1-analyze-btn')?.addEventListener('click', handleAnalyzeSweep);
    document.getElementById('phase1-select-optimal-btn')?.addEventListener('click', handleSelectOptimal);
    document.getElementById('phase1-proceed-phase2-btn')?.addEventListener('click', handleProceedToPhase2);
    
    // Load saved state from sessionStorage if exists
    loadSavedState();
  }
  
  // ========================================================================
  // CONFIGURE SWEEP
  // ========================================================================
  
  async function handleConfigureSweep() {
    try {
      // Get baseline parameters
      const baselineTZ = parseFloat(document.getElementById('phase1-baseline-tz').value);
      const baselineAY = parseFloat(document.getElementById('phase1-baseline-ay').value);
      const baselineAZ = parseFloat(document.getElementById('phase1-baseline-az').value);
      
      // Get G-sweep range
      const gStart = parseFloat(document.getElementById('phase1-g-start').value);
      const gEnd = parseFloat(document.getElementById('phase1-g-end').value);
      const gStep = parseFloat(document.getElementById('phase1-g-step').value);
      
      // Validate
      if (isNaN(baselineTZ) || isNaN(baselineAY) || isNaN(baselineAZ)) {
        alert('Please enter valid baseline parameters (TZ, AY, AZ)');
        return;
      }
      
      if (isNaN(gStart) || isNaN(gEnd) || isNaN(gStep) || gStep <= 0) {
        alert('Please enter valid G-sweep parameters');
        return;
      }
      
      // Show loading
      showStatus('Configuring G-sweep...', 'info');
      
      // Call API
      const result = await PhaseAPI.phase1.configureSweep(
        baselineTZ, baselineAY, baselineAZ,
        gStart, gEnd, gStep
      );
      
      // Store sweep config
      currentSweepId = result.sweep_id;
      sweepConfig = result;
      recordedTrials = [];
      
      // Save to session storage
      saveState();
      
      // Update UI
      showStatus(`G-sweep configured! Sweep ID: ${currentSweepId}`, 'success');
      document.getElementById('phase1-sweep-info').textContent = 
        `Sweep ID: ${currentSweepId} | Trials expected: ${result.trial_count}`;
      
      // Build trial input table
      buildTrialInputTable(result.g_values);
      
      // Enable trial recording
      document.getElementById('phase1-trial-section').style.display = 'block';
      
    } catch (err) {
      showStatus('Failed to configure sweep: ' + err.message, 'error');
    }
  }
  
  function buildTrialInputTable(gValues) {
    const tableBody = document.getElementById('phase1-trial-table-body');
    tableBody.innerHTML = '';
    
    gValues.forEach((g, index) => {
      const row = document.createElement('tr');
      row.setAttribute('data-trial-number', index + 1);
      row.setAttribute('data-g-value', g);
      
      row.innerHTML = `
        <td>${index + 1}</td>
        <td>${g.toFixed(3)}</td>
        <td><input type="number" step="0.001" class="trial-input" data-field="A1" placeholder="A1"></td>
        <td><input type="number" step="0.001" class="trial-input" data-field="A2" placeholder="A2"></td>
        <td><input type="number" step="0.001" class="trial-input" data-field="B1" placeholder="B1"></td>
        <td><input type="number" step="0.001" class="trial-input" data-field="B2" placeholder="B2"></td>
        <td class="trial-centerline">—</td>
        <td class="trial-variance">—</td>
        <td class="trial-quality">—</td>
        <td><button class="trial-record-btn" data-trial="${index + 1}">Record</button></td>
      `;
      
      tableBody.appendChild(row);
      
      // Bind record button
      row.querySelector('.trial-record-btn').addEventListener('click', () => {
        recordTrialRow(index + 1, g);
      });
    });
  }
  
  // ========================================================================
  // RECORD TRIAL
  // ========================================================================
  
  async function recordTrialRow(trialNumber, gValue) {
    try {
      if (!currentSweepId) {
        alert('Please configure G-sweep first');
        return;
      }
      
      // Get input row
      const row = document.querySelector(`tr[data-trial-number="${trialNumber}"]`);
      const inputs = row.querySelectorAll('.trial-input');
      
      const A1 = parseFloat(inputs[0].value);
      const A2 = parseFloat(inputs[1].value);
      const B1 = parseFloat(inputs[2].value);
      const B2 = parseFloat(inputs[3].value);
      
      // Validate
      if ([A1, A2, B1, B2].some(v => isNaN(v))) {
        alert('Please enter all measurement values (A1, A2, B1, B2)');
        return;
      }
      
      // Show loading
      showStatus(`Recording trial ${trialNumber} (G=${gValue})...`, 'info');
      
      // Call API
      const result = await PhaseAPI.phase1.recordTrial(
        currentSweepId, gValue, A1, A2, B1, B2
      );
      
      // Update row with results
      row.querySelector('.trial-centerline').textContent = result.centerline.toFixed(6);
      row.querySelector('.trial-variance').textContent = result.variance.toFixed(3);
      row.querySelector('.trial-quality').textContent = result.quality;
      row.querySelector('.trial-quality').className = 'trial-quality quality-' + result.quality;
      
      // Mark as recorded
      row.classList.add('recorded');
      row.querySelector('.trial-record-btn').disabled = true;
      row.querySelector('.trial-record-btn').textContent = '✓';
      
      // Store trial
      recordedTrials.push(result);
      saveState();
      
      showStatus(`Trial ${trialNumber} recorded successfully`, 'success');
      
      // Check if all trials recorded
      if (recordedTrials.length >= sweepConfig.trial_count) {
        document.getElementById('phase1-analyze-section').style.display = 'block';
        showStatus('All trials recorded! Ready to analyze.', 'success');
      }
      
    } catch (err) {
      showStatus('Failed to record trial: ' + err.message, 'error');
    }
  }
  
  // ========================================================================
  // ANALYZE SWEEP
  // ========================================================================
  
  async function handleAnalyzeSweep() {
    try {
      if (!currentSweepId) {
        alert('No sweep configured');
        return;
      }
      
      if (recordedTrials.length === 0) {
        alert('No trials recorded yet');
        return;
      }
      
      showStatus('Analyzing G-sweep...', 'info');
      
      // Call API
      const result = await PhaseAPI.phase1.getResults(currentSweepId);
      
      // Display results
      displayAnalysisResults(result);
      
      // Show optimal selection section
      document.getElementById('phase1-optimal-section').style.display = 'block';
      
      showStatus('Analysis complete!', 'success');
      
    } catch (err) {
      showStatus('Failed to analyze sweep: ' + err.message, 'error');
    }
  }
  
  function displayAnalysisResults(result) {
    const resultsDiv = document.getElementById('phase1-analysis-results');
    
    // Summary
    let html = `
      <h3>G-Sweep Analysis Results</h3>
      <div class="analysis-summary">
        <p><strong>Trials analyzed:</strong> ${result.trial_count}</p>
        <p><strong>Optimal G:</strong> ${result.optimal_g.toFixed(3)} mm</p>
        <p><strong>Reasoning:</strong> ${result.reasoning}</p>
      </div>
    `;
    
    // Chart
    if (result.charts_data && result.charts_data.g_vs_centerline) {
      html += '<div class="chart-container">';
      html += renderSimpleChart(result.charts_data.g_vs_centerline);
      html += '</div>';
    }
    
    resultsDiv.innerHTML = html;
    
    // Store optimal G for selection
    document.getElementById('phase1-optimal-g-display').textContent = result.optimal_g.toFixed(3);
    document.getElementById('phase1-optimal-g-input').value = result.optimal_g;
  }
  
  function renderSimpleChart(data) {
    // Simple ASCII-style chart (can be replaced with real charting library)
    let chart = '<div class="simple-chart">';
    chart += `<h4>${data.title}</h4>`;
    chart += '<table class="chart-table">';
    chart += `<tr><th>${data.xlabel}</th><th>${data.ylabel}</th></tr>`;
    
    for (let i = 0; i < data.x.length; i++) {
      const isOptimal = Math.abs(data.y[i]) === Math.min(...data.y.map(Math.abs));
      const rowClass = isOptimal ? 'optimal-row' : '';
      chart += `<tr class="${rowClass}"><td>${data.x[i].toFixed(3)}</td><td>${data.y[i].toFixed(6)}</td></tr>`;
    }
    
    chart += '</table>';
    chart += '</div>';
    return chart;
  }
  
  // ========================================================================
  // SELECT OPTIMAL G
  // ========================================================================
  
  async function handleSelectOptimal() {
    try {
      if (!currentSweepId) {
        alert('No sweep configured');
        return;
      }
      
      const optimalG = parseFloat(document.getElementById('phase1-optimal-g-input').value);
      
      if (isNaN(optimalG)) {
        alert('Please enter a valid G value');
        return;
      }
      
      showStatus('Selecting optimal G...', 'info');
      
      // Call API
      const result = await PhaseAPI.phase1.selectOptimal(currentSweepId, optimalG);
      
      // Update UI
      showStatus(`Phase 1 complete! Optimal G = ${result.optimal_g.toFixed(3)} mm`, 'success');
      
      // Show proceed to Phase 2 button
      document.getElementById('phase1-complete-section').style.display = 'block';
      document.getElementById('phase1-final-optimal-g').textContent = result.optimal_g.toFixed(3);
      
      // Save optimal G for Phase 2
      sessionStorage.setItem('phase1_optimal_g', result.optimal_g);
      sessionStorage.setItem('phase1_complete', 'true');
      
    } catch (err) {
      showStatus('Failed to select optimal G: ' + err.message, 'error');
    }
  }
  
  async function handleProceedToPhase2() {
    const optimalG = parseFloat(sessionStorage.getItem('phase1_optimal_g'));
    
    if (!optimalG) {
      alert('No optimal G selected. Please complete Phase 1 first.');
      return;
    }
    
    // Switch to Phase 2 tab
    const phase2Tab = document.querySelector('[data-tab="phase2"]');
    if (phase2Tab) {
      phase2Tab.click();
      
      // Pre-fill optimal G in Phase 2
      setTimeout(() => {
        const phase2GInput = document.getElementById('phase2-optimal-g');
        if (phase2GInput) {
          phase2GInput.value = optimalG.toFixed(3);
          phase2GInput.disabled = true;
        }
      }, 100);
    }
  }
  
  // ========================================================================
  // STATE MANAGEMENT
  // ========================================================================
  
  function saveState() {
    const state = {
      currentSweepId,
      sweepConfig,
      recordedTrials
    };
    sessionStorage.setItem('phase1_state', JSON.stringify(state));
  }
  
  function loadSavedState() {
    const saved = sessionStorage.getItem('phase1_state');
    if (saved) {
      const state = JSON.parse(saved);
      currentSweepId = state.currentSweepId;
      sweepConfig = state.sweepConfig;
      recordedTrials = state.recordedTrials || [];
      
      // Restore UI if sweep was configured
      if (sweepConfig) {
        document.getElementById('phase1-sweep-info').textContent = 
          `Sweep ID: ${currentSweepId} | Trials expected: ${sweepConfig.trial_count}`;
        document.getElementById('phase1-trial-section').style.display = 'block';
        buildTrialInputTable(sweepConfig.g_values);
        
        // Mark recorded trials
        recordedTrials.forEach(trial => {
          const row = document.querySelector(`tr[data-g-value="${trial.g_value}"]`);
          if (row) {
            row.querySelector('.trial-centerline').textContent = trial.centerline.toFixed(6);
            row.querySelector('.trial-variance').textContent = trial.variance.toFixed(3);
            row.querySelector('.trial-quality').textContent = trial.quality;
            row.classList.add('recorded');
            row.querySelector('.trial-record-btn').disabled = true;
            row.querySelector('.trial-record-btn').textContent = '✓';
          }
        });
      }
    }
  }
  
  // ========================================================================
  // UI HELPERS
  // ========================================================================
  
  function showStatus(message, type = 'info') {
    const statusEl = document.getElementById('phase1-status');
    if (statusEl) {
      statusEl.textContent = message;
      statusEl.className = 'status status-' + type;
      statusEl.style.display = 'block';
    }
    console.log(`[Phase1] ${type.toUpperCase()}: ${message}`);
  }
  
  // ========================================================================
  // PUBLIC API
  // ========================================================================
  
  window.Phase1Controller = {
    init: init,
    getCurrentSweepId: () => currentSweepId,
    getRecordedTrials: () => recordedTrials
  };
  
  // Auto-initialize when DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
  
})();
