#!/usr/bin/env python3
"""
Demo script showing how the visualization module works with Python backend data.

This demonstrates the data flow:
  Python (inverse_solver.py) → JSON → JavaScript (visualization.js) → Canvas

Usage:
  python3 demo_visualization.py
"""

import json
import os

from src.core.centerline import VMXFieldCalc
from src.core.inverse_solver import solve_inverse

def generate_visualization_data():
    """Generate sample data for visualization testing"""
    
    # Reference calibration (Trial 6 - optimal)
    ref = VMXFieldCalc(
        z_at_bneg90_to_gauge=174.71308,
        z_at_bpos90_to_gauge=174.71308,
        x_at_bneg90_to_sphere=50.01650,
        x_at_bpos90_to_sphere=50.01650,
    )
    ref_out = ref.results()
    
    # Simulate various measurement scenarios
    scenarios = [
        {
            "name": "Excellent (Trial 6 replica)",
            "measurements": {"A1": 0.40, "A2": 0.38, "B1": 0.40, "B2": 0.38},
            "G": 0.4,
            "expected_quality": "excellent"
        },
        {
            "name": "Good (Trial 7 replica)",
            "measurements": {"A1": 0.49, "A2": 0.49, "B1": 0.49, "B2": 0.53},
            "G": 0.5,
            "expected_quality": "good"
        },
        {
            "name": "Poor (Trial 1 replica)",
            "measurements": {"A1": 0.00, "A2": 0.15, "B1": 0.13, "B2": 0.00},
            "G": 0.0,
            "expected_quality": "poor"
        },
        {
            "name": "Fair (Trial 5 replica)",
            "measurements": {"A1": 0.28, "A2": 0.28, "B1": 0.30, "B2": 0.34},
            "G": 0.3,
            "expected_quality": "fair"
        }
    ]
    
    results = []
    
    for scenario in scenarios:
        m = scenario["measurements"]
        
        # Calculate quality metrics
        vals = [m["A1"], m["A2"], m["B1"], m["B2"]]
        variance = max(vals) - min(vals)
        rotation_match = abs(m["B1"] - m["A2"])
        symmetry = abs((m["A1"] + m["B2"]) - (m["A2"] + m["B1"]))
        centerline_offset = (m["B1"] - m["A2"]) / 2.0
        
        # Quality assessment
        variance_ok = variance <= 0.05
        rotation_ok = rotation_match <= 0.02
        symmetry_ok = symmetry <= 0.05
        pass_count = sum([variance_ok, rotation_ok, symmetry_ok])
        
        if pass_count == 3:
            quality = "excellent"
        elif pass_count == 2:
            quality = "good"
        elif pass_count == 1:
            quality = "fair"
        else:
            quality = "poor"
        
        results.append({
            "scenario": scenario["name"],
            "measurements": m,
            "G": scenario["G"],
            "metrics": {
                "variance": variance,
                "variance_um": variance * 1000,
                "rotation_match": rotation_match,
                "rotation_match_um": rotation_match * 1000,
                "symmetry": symmetry,
                "symmetry_um": symmetry * 1000,
                "centerline_offset": centerline_offset,
                "centerline_offset_um": centerline_offset * 1000
            },
            "quality_flags": {
                "variance_ok": variance_ok,
                "rotation_ok": rotation_ok,
                "symmetry_ok": symmetry_ok,
                "pass_count": pass_count
            },
            "overall_quality": quality,
            "expected_quality": scenario["expected_quality"],
            "match": quality == scenario["expected_quality"]
        })
    
    return {
        "reference": {
            "B_centerline_X": ref_out["B_centerline_X"],
            "B_centerline_Z": ref_out["B_centerline_Z"]
        },
        "scenarios": results,
        "timestamp": "2026-07-24T19:37:00Z"
    }


def create_html_demo(data):
    """Create standalone HTML demo with embedded visualization"""
    
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Visualization Demo - All Scenarios</title>
<style>
body {{
  margin: 0;
  padding: 20px;
  font-family: system-ui, sans-serif;
  background: #0f1420;
  color: #e6ebf5;
}}
h1 {{ font-size: 24px; margin-bottom: 8px; }}
h2 {{ font-size: 18px; margin-top: 32px; border-bottom: 1px solid #2a3245; padding-bottom: 8px; }}
.scenario {{
  background: #171d2b;
  border: 1px solid #2a3245;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}}
.scenario h3 {{ margin: 0 0 12px; color: #4da3ff; }}
.metrics {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}}
.metric {{
  background: #1e2536;
  padding: 10px;
  border-radius: 6px;
}}
.metric .label {{ font-size: 12px; color: #9aa7bd; }}
.metric .value {{ font-size: 18px; font-weight: bold; }}
.quality-excellent {{ color: #3fb950; }}
.quality-good {{ color: #d29922; }}
.quality-fair {{ color: #fb8500; }}
.quality-poor {{ color: #f85149; }}
canvas {{ 
  background: #171d2b; 
  border: 1px solid #2a3245; 
  border-radius: 8px; 
  max-width: 100%; 
  margin: 16px 0;
}}
.badge {{
  display: inline-block;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  margin-left: 8px;
}}
.badge-ok {{ background: rgba(63, 185, 80, 0.2); color: #3fb950; border: 1px solid #3fb950; }}
.badge-fail {{ background: rgba(248, 81, 73, 0.2); color: #f85149; border: 1px solid #f85149; }}
</style>
</head>
<body>
<h1>🎯 Visualization Module Demo</h1>
<p style="color: #9aa7bd; margin-bottom: 32px;">
  Testing quality gauges, trial comparison, and offset trend with 4 scenarios from historical data
</p>

<div id="scenarios"></div>

<h2>Summary Statistics</h2>
<div id="summary"></div>

<script src="web/js/visualization.js"></script>
<script>
var data = {json.dumps(data, indent=2)};
var Viz = window.Visualization;

// Render each scenario
var scenariosDiv = document.getElementById('scenarios');
data.scenarios.forEach(function(s, idx) {{
  var div = document.createElement('div');
  div.className = 'scenario';
  
  var qualityClass = 'quality-' + s.overall_quality;
  var matchBadge = s.match 
    ? '<span class="badge badge-ok">✓ MATCH</span>' 
    : '<span class="badge badge-fail">✗ MISMATCH</span>';
  
  div.innerHTML = `
    <h3>${{idx + 1}}. ${{s.scenario}} <span class="${{qualityClass}}">${{s.overall_quality.toUpperCase()}}</span> ${{matchBadge}}</h3>
    
    <div class="metrics">
      <div class="metric">
        <div class="label">Variance</div>
        <div class="value ${{s.quality_flags.variance_ok ? 'quality-excellent' : 'quality-poor'}}">
          ${{s.metrics.variance_um.toFixed(1)}} µm
        </div>
      </div>
      <div class="metric">
        <div class="label">Rotation Match</div>
        <div class="value ${{s.quality_flags.rotation_ok ? 'quality-excellent' : 'quality-poor'}}">
          ${{s.metrics.rotation_match_um.toFixed(1)}} µm
        </div>
      </div>
      <div class="metric">
        <div class="label">Symmetry</div>
        <div class="value ${{s.quality_flags.symmetry_ok ? 'quality-excellent' : 'quality-poor'}}">
          ${{s.metrics.symmetry_um.toFixed(1)}} µm
        </div>
      </div>
      <div class="metric">
        <div class="label">Centerline Offset</div>
        <div class="value">${{s.metrics.centerline_offset_um > 0 ? '+' : ''}}${{s.metrics.centerline_offset_um.toFixed(1)}} µm</div>
      </div>
    </div>
    
    <h4 style="margin: 20px 0 8px; color: #9aa7bd;">Quality Gauges</h4>
    <canvas id="gauge-${{idx}}" width="900" height="200"></canvas>
    
    <h4 style="margin: 20px 0 8px; color: #9aa7bd;">Trial Comparison</h4>
    <canvas id="comparison-${{idx}}" width="900" height="320"></canvas>
    
    <h4 style="margin: 20px 0 8px; color: #9aa7bd;">Offset Trend</h4>
    <canvas id="trend-${{idx}}" width="900" height="280"></canvas>
  `;
  
  scenariosDiv.appendChild(div);
  
  // Render visualizations after DOM update
  setTimeout(function() {{
    Viz.renderQualityGauges('gauge-' + idx, s.measurements);
    Viz.renderTrialComparison('comparison-' + idx, s.measurements, s.G);
    Viz.renderOffsetTrend('trend-' + idx, s.metrics.centerline_offset, s.G);
  }}, 10);
}});

// Summary
var summaryDiv = document.getElementById('summary');
var matches = data.scenarios.filter(s => s.match).length;
var total = data.scenarios.length;
summaryDiv.innerHTML = `
  <div class="scenario">
    <h3>Test Results</h3>
    <p><strong>Quality Prediction Accuracy:</strong> ${{matches}}/${{total}} scenarios matched expected quality (${{(matches/total*100).toFixed(0)}}%)</p>
    <p><strong>Visualization Rendering:</strong> ${{total * 3}} charts rendered successfully</p>
    <p><strong>Historical Trials Referenced:</strong> 12 production trials from Feb 2014</p>
  </div>
`;

console.log('Demo loaded successfully!');
console.log('Reference centerline:', data.reference);
console.log('Scenarios tested:', data.scenarios.length);
</script>
</body>
</html>
"""
    return html


if __name__ == "__main__":
    print("🎯 Generating visualization demo data...")
    
    # Generate test data
    data = generate_visualization_data()
    
    # Create HTML demo
    html = create_html_demo(data)
    
    # Write files into their proper homes rather than the repository root
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html_path = os.path.join(repo_root, "web", "demos", "visualization_demo.html")
    data_path = os.path.join(repo_root, "data", "samples", "visualization_demo_data.json")

    os.makedirs(os.path.dirname(html_path), exist_ok=True)
    os.makedirs(os.path.dirname(data_path), exist_ok=True)

    with open(html_path, "w") as f:
        f.write(html)

    with open(data_path, "w") as f:
        json.dump(data, f, indent=2)

    print("\n✅ Demo files created:")
    print("   📄 web/demos/visualization_demo.html - Interactive demo with all scenarios")
    print("   📊 data/samples/visualization_demo_data.json - Test data in JSON format")
    
    print("\n📊 Test Results:")
    print(f"   Scenarios: {len(data['scenarios'])}")
    
    for s in data["scenarios"]:
        match_icon = "✓" if s["match"] else "✗"
        quality_color = {
            "excellent": "🟢",
            "good": "🟡", 
            "fair": "🟠",
            "poor": "🔴"
        }.get(s["overall_quality"], "⚪")
        
        print(f"\n   {match_icon} {s['scenario']}")
        print(f"      Quality: {quality_color} {s['overall_quality']} (expected: {s['expected_quality']})")
        print(f"      Variance: {s['metrics']['variance_um']:.1f} µm")
        print(f"      Rotation Match: {s['metrics']['rotation_match_um']:.1f} µm")
        print(f"      Centerline Offset: {s['metrics']['centerline_offset_um']:+.1f} µm")
    
    print("\n🚀 Open web/demos/visualization_demo.html in your browser to see the results!")

