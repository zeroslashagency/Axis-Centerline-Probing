/**
 * Centerline Comparison Tool
 * Allows side-by-side comparison of multiple test scenarios
 */

// Scenario counter
let scenarioCounter = 0;
const scenarios = new Map();

// Model definitions matching centerline.py
const VMX_INPUTS = [
  { key: 'master_ref_tool_len', label: 'Master ref tool length', default: 127.00508, unit: 'mm' },
  { key: 'compression_gauge', label: 'Compression gauge height', default: 50.0, unit: 'mm' },
  { key: 'master_ref_tool_z_calc', label: 'Master ref tool Z calc', default: -322.72, unit: 'mm' },
  { key: 'ind_zcal_to_gauge', label: 'Indicator Z-cal to gauge', default: -325.012, unit: 'mm' },
  { key: 'gauge_block_under_ind', label: 'Gauge block under ind', default: 0.0, unit: 'mm' },
  { key: 'sphere_radius', label: 'Sphere radius', default: 12.7, unit: 'mm' },
  { key: 'z_at_bneg90_to_gauge', label: 'Z @ B-90 to gauge', default: -482.27, unit: 'mm' },
  { key: 'gauge_block_h_neg', label: 'Gauge block height (-90)', default: 152.4, unit: 'mm' },
  { key: 'z_at_bpos90_to_gauge', label: 'Z @ B+90 to gauge', default: -582.303, unit: 'mm' },
  { key: 'gauge_block_h_pos', label: 'Gauge block height (+90)', default: 152.4, unit: 'mm' },
  { key: 'x_at_bneg90_to_sphere', label: 'X @ B-90 to sphere', default: 188.124, unit: 'mm' },
  { key: 'x_at_bpos90_to_sphere', label: 'X @ B+90 to sphere', default: 1045.56, unit: 'mm' },
];

const BC_INPUTS = [
  { key: 'sphere_radius', label: 'Sphere radius', default: 12.7, unit: 'mm' },
  { key: 'master_ref_tool_len', label: 'Master ref tool length', default: 127.0, unit: 'mm' },
  { key: 'tool_setter_height', label: 'Tool setter height', default: 50.022, unit: 'mm' },
  { key: 'ref_tool_machine_z', label: 'Ref tool machine Z', default: -322.34, unit: 'mm' },
  { key: 'ind_abs_tool_len', label: 'Indicator absolute tool length', default: 239.71, unit: 'mm' },
  { key: 'ind_machine_z_top', label: 'Indicator machine Z top', default: -30.13, unit: 'mm' },
  { key: 'b0c0_x', label: 'B0/C0 X position', default: 574.359, unit: 'mm' },
  { key: 'b0c0_y', label: 'B0/C0 Y position', default: 328.757, unit: 'mm' },
  { key: 'b0c0_z', label: 'B0/C0 Z position', default: -120.185, unit: 'mm' },
  { key: 'ind_tool_len', label: 'Indicator tool length', default: 156.283, unit: 'mm' },
  { key: 'bneg90_x', label: 'B-90 X position', default: 120.101, unit: 'mm' },
  { key: 'bneg90_y', label: 'B-90 Y position', default: 328.785, unit: 'mm' },
  { key: 'bneg90_z', label: 'B-90 Z position', default: -474.627, unit: 'mm' },
  { key: 'c180_x', label: 'C180 X position', default: 882.503, unit: 'mm' },
  { key: 'c180_y', label: 'C180 Y position', default: 283.17, unit: 'mm' },
  { key: 'c180_z', label: 'C180 Z position', default: -120.181, unit: 'mm' },
];

// DOM elements
const modelSelect = document.getElementById('model-select');
const addScenarioBtn = document.getElementById('add-scenario');
const calculateAllBtn = document.getElementById('calculate-all');
const resetAllBtn = document.getElementById('reset-all');
const scenariosContainer = document.getElementById('scenarios-container');
const comparisonResults = document.getElementById('comparison-results');
const scenarioTemplate = document.getElementById('scenario-template');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
  addScenarioBtn.addEventListener('click', addScenario);
  calculateAllBtn.addEventListener('click', calculateAll);
  resetAllBtn.addEventListener('click', resetAll);
  modelSelect.addEventListener('change', onModelChange);
  
  // Add initial scenarios (3 by default)
  for (let i = 0; i < 3; i++) {
    addScenario();
  }
});

function getCurrentModel() {
  return modelSelect.value;
}

function getModelInputs(model) {
  return model === 'vmx' ? VMX_INPUTS : BC_INPUTS;
}

function addScenario() {
  scenarioCounter++;
  const scenarioId = `scenario-${scenarioCounter}`;
  
  // Clone template
  const clone = scenarioTemplate.content.cloneNode(true);
  const card = clone.querySelector('.scenario-card');
  card.dataset.scenarioId = scenarioId;
  card.querySelector('.scenario-num').textContent = scenarioCounter;
  
  // Populate inputs
  const inputGrid = card.querySelector('.input-grid');
  const model = getCurrentModel();
  const inputs = getModelInputs(model);
  
  inputs.forEach(input => {
    const row = document.createElement('div');
    row.className = 'input-row';
    row.innerHTML = `
      <label>${input.label}</label>
      <input type="number" 
             name="${input.key}" 
             value="${input.default}" 
             step="0.0001"
             data-unit="${input.unit}" />
    `;
    inputGrid.appendChild(row);
  });
  
  // Add event listeners
  const toggleBtn = card.querySelector('.toggle-inputs');
  const removeBtn = card.querySelector('.remove-scenario');
  const body = card.querySelector('.scenario-body');
  
  toggleBtn.addEventListener('click', () => {
    body.classList.toggle('collapsed');
    toggleBtn.textContent = body.classList.contains('collapsed') ? 'Expand' : 'Collapse';
  });
  
  removeBtn.addEventListener('click', () => {
    scenarios.delete(scenarioId);
    document.querySelector(`[data-scenario-id="${scenarioId}"]`).remove();
    updateComparisonIfNeeded();
  });
  
  scenariosContainer.appendChild(card);
  
  // Store scenario data
  scenarios.set(scenarioId, {
    id: scenarioId,
    number: scenarioCounter,
    model: model,
    inputs: {},
    results: null
  });
}

function onModelChange() {
  // Clear all scenarios and recreate
  const count = scenarios.size;
  scenarios.clear();
  scenariosContainer.innerHTML = '';
  comparisonResults.classList.add('hidden');
  scenarioCounter = 0;
  
  // Re-add scenarios with new model
  for (let i = 0; i < count; i++) {
    addScenario();
  }
}

function collectScenarioInputs(scenarioId) {
  const card = document.querySelector(`[data-scenario-id="${scenarioId}"]`);
  const inputs = card.querySelectorAll('input[type="number"]');
  const data = {};
  
  inputs.forEach(input => {
    data[input.name] = parseFloat(input.value);
  });
  
  return data;
}

function calculateScenario(scenarioId) {
  const scenario = scenarios.get(scenarioId);
  const inputs = collectScenarioInputs(scenarioId);
  scenario.inputs = inputs;
  
  const model = scenario.model;
  let results;
  
  if (model === 'vmx') {
    results = calculateVMX(inputs);
  } else {
    results = calculateBC(inputs);
  }
  
  // Calculate quality score (lower residual = better)
  const quality = calculateQualityScore(results, model);
  results.quality = quality;
  
  scenario.results = results;
  return results;
}

function calculateVMX(inputs) {
  // Intermediates
  const E4 = inputs.ind_zcal_to_gauge - inputs.gauge_block_under_ind;
  const B6 = inputs.master_ref_tool_z_calc - inputs.compression_gauge;
  const B7 = B6 - inputs.master_ref_tool_len;
  const E5 = E4 - B7;
  const B14 = inputs.z_at_bneg90_to_gauge - inputs.gauge_block_h_neg;
  const B18 = inputs.z_at_bpos90_to_gauge - inputs.gauge_block_h_pos;
  
  // Outputs
  const b_centerline_x = (B14 - B18) / 2.0;
  const b_centerline_z = (inputs.x_at_bpos90_to_sphere - inputs.x_at_bneg90_to_sphere) / 2.0 
                         - E5 - inputs.sphere_radius;
  
  return {
    B_centerline_X: b_centerline_x,
    B_centerline_Z: b_centerline_z,
    intermediates: { E4, B6, B7, E5, B14, B18 }
  };
}

function calculateBC(inputs) {
  // Intermediates
  const part_kinematics_z = inputs.ref_tool_machine_z - inputs.master_ref_tool_len - inputs.tool_setter_height;
  const sphere_centre_z = inputs.ind_machine_z_top - inputs.ind_abs_tool_len - inputs.sphere_radius;
  const height_on_sphere = inputs.b0c0_z - sphere_centre_z - inputs.ind_tool_len;
  const a_segment = 0.5 * ((inputs.b0c0_z - inputs.bneg90_z) + (inputs.b0c0_x - inputs.bneg90_x));
  const b_segment = (inputs.b0c0_x - inputs.bneg90_x) - a_segment;
  
  // Outputs
  const b_centerline_x = b_segment;
  const b_centerline_z = a_segment - inputs.ind_tool_len - height_on_sphere;
  const c_centerline_x = (inputs.b0c0_x + inputs.c180_x) / 2.0;
  const c_centerline_y = (inputs.b0c0_y + inputs.c180_y) / 2.0;
  
  return {
    B_centerline_X: b_centerline_x,
    B_centerline_Z: b_centerline_z,
    C_centerline_X: c_centerline_x,
    C_centerline_Y: c_centerline_y,
    intermediates: { 
      part_kinematics_z, 
      sphere_centre_z, 
      height_on_sphere, 
      a_segment, 
      b_segment 
    }
  };
}

function calculateQualityScore(results, model) {
  // Simple heuristic: variance from expected values
  // Lower variance = better quality
  // For demonstration, we'll use the magnitude of values as a proxy
  // In real use, this would compare against reference measurements
  
  let variance = 0;
  let count = 0;
  
  if (model === 'vmx') {
    // Expected typical ranges for VMX
    const refs = { B_centerline_X: 50, B_centerline_Z: 240 };
    variance += Math.abs(results.B_centerline_X - refs.B_centerline_X);
    variance += Math.abs(results.B_centerline_Z - refs.B_centerline_Z);
    count = 2;
  } else {
    // Expected typical ranges for BC
    const refs = { 
      B_centerline_X: 50, 
      B_centerline_Z: 240,
      C_centerline_X: 728,
      C_centerline_Y: 306
    };
    variance += Math.abs(results.B_centerline_X - refs.B_centerline_X);
    variance += Math.abs(results.B_centerline_Z - refs.B_centerline_Z);
    variance += Math.abs(results.C_centerline_X - refs.C_centerline_X);
    variance += Math.abs(results.C_centerline_Y - refs.C_centerline_Y);
    count = 4;
  }
  
  const avgVariance = variance / count;
  
  // Score from 0-100 (100 = perfect match)
  const score = Math.max(0, 100 - avgVariance);
  
  return {
    score: score,
    variance: avgVariance,
    grade: getQualityGrade(score)
  };
}

function getQualityGrade(score) {
  if (score >= 90) return 'excellent';
  if (score >= 70) return 'good';
  if (score >= 50) return 'fair';
  return 'poor';
}

function calculateAll() {
  const results = [];
  
  scenarios.forEach((scenario, scenarioId) => {
    const result = calculateScenario(scenarioId);
    results.push({ scenarioId, scenario, result });
  });
  
  // Rank scenarios
  rankScenarios(results);
  
  // Update UI
  updateScenarioCards(results);
  updateComparisonTable(results);
  updateRecommendation(results);
  
  comparisonResults.classList.remove('hidden');
}

function rankScenarios(results) {
  // Sort by quality score (descending)
  results.sort((a, b) => b.result.quality.score - a.result.quality.score);
  
  results.forEach((item, index) => {
    item.rank = index + 1;
    item.scenario.rank = index + 1;
  });
}

function updateScenarioCards(results) {
  results.forEach(({ scenarioId, scenario, result, rank }) => {
    const card = document.querySelector(`[data-scenario-id="${scenarioId}"]`);
    const resultDiv = card.querySelector('.scenario-result');
    const badge = resultDiv.querySelector('.result-badge');
    
    // Update badge
    badge.textContent = 'Calculated';
    badge.classList.add('calculated');
    
    // Create mini result display
    let miniHTML = '<div class="result-mini">';
    
    const model = scenario.model;
    if (model === 'vmx') {
      miniHTML += `
        <div class="result-mini-row">
          <span class="label">B centerline X:</span>
          <span class="value">${result.B_centerline_X.toFixed(4)} mm</span>
        </div>
        <div class="result-mini-row">
          <span class="label">B centerline Z:</span>
          <span class="value">${result.B_centerline_Z.toFixed(4)} mm</span>
        </div>
      `;
    } else {
      miniHTML += `
        <div class="result-mini-row">
          <span class="label">B centerline X:</span>
          <span class="value">${result.B_centerline_X.toFixed(4)} mm</span>
        </div>
        <div class="result-mini-row">
          <span class="label">B centerline Z:</span>
          <span class="value">${result.B_centerline_Z.toFixed(4)} mm</span>
        </div>
        <div class="result-mini-row">
          <span class="label">C centerline X:</span>
          <span class="value">${result.C_centerline_X.toFixed(4)} mm</span>
        </div>
        <div class="result-mini-row">
          <span class="label">C centerline Y:</span>
          <span class="value">${result.C_centerline_Y.toFixed(4)} mm</span>
        </div>
      `;
    }
    
    miniHTML += `
      <div class="result-mini-row" style="margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--border);">
        <span class="label">Quality:</span>
        <span class="value quality-score ${result.quality.grade}">${result.quality.score.toFixed(1)}/100</span>
      </div>
    `;
    
    miniHTML += '</div>';
    
    resultDiv.innerHTML = badge.outerHTML + miniHTML;
    resultDiv.classList.remove('hidden');
    
    // Add rank styling
    card.classList.remove('rank-1', 'rank-2', 'rank-3');
    if (rank <= 3) {
      card.classList.add(`rank-${rank}`);
    }
    
    // Add rank badge to title
    const title = card.querySelector('.scenario-title');
    const existingBadge = title.querySelector('.rank-badge');
    if (existingBadge) existingBadge.remove();
    
    if (rank <= 3) {
      const rankBadge = document.createElement('span');
      rankBadge.className = `rank-badge rank-${rank}`;
      rankBadge.textContent = rank;
      title.appendChild(rankBadge);
    }
  });
}

function updateComparisonTable(results) {
  const model = results[0].scenario.model;
  const thead = document.getElementById('table-head');
  const tbody = document.getElementById('table-body');
  
  // Build header
  let headerHTML = '<tr>';
  headerHTML += '<th>Scenario</th>';
  headerHTML += '<th>Rank</th>';
  
  if (model === 'vmx') {
    headerHTML += '<th>B centerline X (mm)</th>';
    headerHTML += '<th>B centerline Z (mm)</th>';
  } else {
    headerHTML += '<th>B centerline X (mm)</th>';
    headerHTML += '<th>B centerline Z (mm)</th>';
    headerHTML += '<th>C centerline X (mm)</th>';
    headerHTML += '<th>C centerline Y (mm)</th>';
  }
  
  headerHTML += '<th>Quality Score</th>';
  headerHTML += '</tr>';
  thead.innerHTML = headerHTML;
  
  // Build body
  let bodyHTML = '';
  results.forEach(({ scenario, result, rank }) => {
    bodyHTML += '<tr>';
    bodyHTML += `<td class="scenario-name">Scenario ${scenario.number}</td>`;
    bodyHTML += `<td class="rank-cell rank-${rank}">#${rank}</td>`;
    
    if (model === 'vmx') {
      bodyHTML += `<td>${result.B_centerline_X.toFixed(5)}</td>`;
      bodyHTML += `<td>${result.B_centerline_Z.toFixed(5)}</td>`;
    } else {
      bodyHTML += `<td>${result.B_centerline_X.toFixed(5)}</td>`;
      bodyHTML += `<td>${result.B_centerline_Z.toFixed(5)}</td>`;
      bodyHTML += `<td>${result.C_centerline_X.toFixed(5)}</td>`;
      bodyHTML += `<td>${result.C_centerline_Y.toFixed(5)}</td>`;
    }
    
    bodyHTML += `<td class="quality-cell ${result.quality.grade}">${result.quality.score.toFixed(1)}/100</td>`;
    bodyHTML += '</tr>';
  });
  tbody.innerHTML = bodyHTML;
  
  // Update summary stats
  document.getElementById('total-scenarios').textContent = results.length;
  document.getElementById('best-scenario').textContent = `#${results[0].scenario.number}`;
  
  // Calculate spread
  const values_x = results.map(r => r.result.B_centerline_X);
  const spread_x = Math.max(...values_x) - Math.min(...values_x);
  const values_z = results.map(r => r.result.B_centerline_Z);
  const spread_z = Math.max(...values_z) - Math.min(...values_z);
  
  document.getElementById('spread-value').textContent = `X: ${spread_x.toFixed(4)} mm, Z: ${spread_z.toFixed(4)} mm`;
}

function updateRecommendation(results) {
  const best = results[0];
  const model = best.scenario.model;
  const recommendationText = document.getElementById('recommendation-text');
  
  let html = `<p><strong>Use Scenario ${best.scenario.number}</strong> as your centerline offset.</p>`;
  
  html += '<p>Recommended values to enter into your machine control:</p>';
  html += '<ul>';
  
  if (model === 'vmx') {
    html += `<li><strong>B centerline X:</strong> <span class="offset-value">${best.result.B_centerline_X.toFixed(5)} mm</span></li>`;
    html += `<li><strong>B centerline Z:</strong> <span class="offset-value">${best.result.B_centerline_Z.toFixed(5)} mm</span></li>`;
  } else {
    html += `<li><strong>B centerline X:</strong> <span class="offset-value">${best.result.B_centerline_X.toFixed(5)} mm</span></li>`;
    html += `<li><strong>B centerline Z:</strong> <span class="offset-value">${best.result.B_centerline_Z.toFixed(5)} mm</span></li>`;
    html += `<li><strong>C centerline X:</strong> <span class="offset-value">${best.result.C_centerline_X.toFixed(5)} mm</span></li>`;
    html += `<li><strong>C centerline Y:</strong> <span class="offset-value">${best.result.C_centerline_Y.toFixed(5)} mm</span></li>`;
  }
  
  html += '</ul>';
  
  html += `<p>This scenario achieved a quality score of <strong>${best.result.quality.score.toFixed(1)}/100</strong> (${best.result.quality.grade}), `;
  
  if (results.length > 1) {
    const spread_x = Math.max(...results.map(r => r.result.B_centerline_X)) - 
                     Math.min(...results.map(r => r.result.B_centerline_X));
    const spread_z = Math.max(...results.map(r => r.result.B_centerline_Z)) - 
                     Math.min(...results.map(r => r.result.B_centerline_Z));
    
    html += `with a spread of ${spread_x.toFixed(4)} mm (X) and ${spread_z.toFixed(4)} mm (Z) across all scenarios.</p>`;
    
    if (spread_x > 1.0 || spread_z > 1.0) {
      html += '<div class="warning-note">⚠️ Large spread detected between scenarios. Verify input measurements and consider re-probing for consistency.</div>';
    } else if (spread_x > 0.1 || spread_z > 0.1) {
      html += '<div class="warning-note">Note: Moderate spread detected. Review measurement technique for improved repeatability.</div>';
    }
  } else {
    html += 'compared against reference values.</p>';
  }
  
  recommendationText.innerHTML = html;
}

function updateComparisonIfNeeded() {
  // If comparison was already shown, recalculate
  if (!comparisonResults.classList.contains('hidden') && scenarios.size > 0) {
    calculateAll();
  } else if (scenarios.size === 0) {
    comparisonResults.classList.add('hidden');
  }
}

function resetAll() {
  if (!confirm('Reset all scenarios to default values?')) return;
  
  scenarios.forEach((scenario, scenarioId) => {
    const card = document.querySelector(`[data-scenario-id="${scenarioId}"]`);
    const inputs = card.querySelectorAll('input[type="number"]');
    const modelInputs = getModelInputs(scenario.model);
    
    inputs.forEach(input => {
      const inputDef = modelInputs.find(def => def.key === input.name);
      if (inputDef) {
        input.value = inputDef.default;
      }
    });
    
    // Clear results
    const resultDiv = card.querySelector('.scenario-result');
    resultDiv.classList.add('hidden');
    card.classList.remove('rank-1', 'rank-2', 'rank-3');
    
    const title = card.querySelector('.scenario-title');
    const rankBadge = title.querySelector('.rank-badge');
    if (rankBadge) rankBadge.remove();
  });
  
  comparisonResults.classList.add('hidden');
}
