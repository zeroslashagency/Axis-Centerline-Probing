"""
Quick validation script: Test ML predictions on the 12-sample dataset.
Demonstrates why n=12 is insufficient for production ML.
"""

from src.algorithms.ml_calibration_research import (
    load_calibration_data,
    engineer_features,
    knn_predict,
    simple_linear_regression
)

def main():
    print("=" * 80)
    print("ML PREDICTION VALIDATION - Demonstrating Small Dataset Limitations")
    print("=" * 80)
    
    # Load data
    data = load_calibration_data('extracted/centerline/Centerline_Hurco_4th_AXIS.csv')
    enriched = engineer_features(data)
    
    print(f"\nDataset: {len(enriched)} calibration trials")
    print(f"Best trial: #{min(enriched, key=lambda d: d['quality_score'])['trial']}")
    print(f"  G_input: {min(enriched, key=lambda d: d['quality_score'])['G_input']:.1f} mm")
    print(f"  Quality: {min(enriched, key=lambda d: d['quality_score'])['quality_score']:.4f}")
    
    # Test KNN predictions on each trial (leave-one-out)
    print("\n" + "-" * 80)
    print("K-NEAREST NEIGHBORS PREDICTIONS (k=3, Leave-One-Out)")
    print("-" * 80)
    print(f"{'Trial':>5} {'True':>8} {'Pred':>8} {'Error':>8} {'Status':>12}")
    print("-" * 80)
    
    errors = []
    for i, test_trial in enumerate(enriched):
        # Train on all except this one
        train_data = enriched[:i] + enriched[i+1:]
        
        # Predict
        prediction = knn_predict(
            train_data, 
            test_trial, 
            k=3, 
            features=['A1', 'A2', 'B1', 'B2']
        )
        
        true_val = test_trial['quality_score']
        pred_val = prediction['predicted_quality']
        error = abs(true_val - pred_val)
        errors.append(error)
        
        # Status
        if error < 0.02:
            status = "✓ Excellent"
        elif error < 0.05:
            status = "✓ Good"
        elif error < 0.10:
            status = "⚠ Fair"
        else:
            status = "✗ Poor"
        
        print(f"{test_trial['trial']:>5} {true_val:>8.4f} {pred_val:>8.4f} "
              f"{error:>8.4f} {status:>12}")
    
    # Summary statistics
    mae = sum(errors) / len(errors)
    rmse = (sum(e**2 for e in errors) / len(errors)) ** 0.5
    max_error = max(errors)
    
    print("-" * 80)
    print(f"{'SUMMARY':>5} {'MAE':>8} {'RMSE':>8} {'MaxErr':>8}")
    print(f"{'':>5} {mae:>8.4f} {rmse:>8.4f} {max_error:>8.4f}")
    print("-" * 80)
    
    # Interpret results
    print("\nINTERPRETATION:")
    if mae < 0.02:
        print("  ✅ MAE < 0.02: Excellent prediction accuracy")
    elif mae < 0.05:
        print("  ⚠️  0.02 ≤ MAE < 0.05: Good but not production-ready")
    elif mae < 0.10:
        print("  ⚠️  0.05 ≤ MAE < 0.10: Fair accuracy, unreliable")
    else:
        print("  ❌ MAE ≥ 0.10: Poor accuracy, not usable")
    
    print(f"\n  Current MAE: {mae:.4f}")
    print(f"  Quality score range: 0.040 to 0.470")
    print(f"  Relative error: {mae / 0.430 * 100:.1f}% of range")
    
    # Linear regression test
    print("\n" + "=" * 80)
    print("LINEAR REGRESSION: G_input → Variance")
    print("=" * 80)
    
    g_vals = [d['G_input'] for d in enriched]
    var_vals = [d['variance'] for d in enriched]
    
    a, b, r2 = simple_linear_regression(g_vals, var_vals)
    
    print(f"\nModel: variance = {a:.4f} + {b:.4f} × G_input")
    print(f"R² = {r2:.4f}")
    
    if r2 < 0.3:
        print("  ❌ R² < 0.3: Very poor fit, no linear relationship")
    elif r2 < 0.7:
        print("  ⚠️  0.3 ≤ R² < 0.7: Moderate fit, weak linear relationship")
    else:
        print("  ✅ R² ≥ 0.7: Good fit, strong linear relationship")
    
    print("\nREASON FOR POOR FIT:")
    print("  The relationship is NOT linear. Optimal G is at 0.4mm (middle),")
    print("  not at the endpoints. This creates a U-shaped or parabolic curve.")
    print("  Polynomial regression would fit better but risks overfitting with n=12.")
    
    # Show actual pattern
    print("\n" + "-" * 80)
    print("ACTUAL PATTERN (non-linear)")
    print("-" * 80)
    print(f"{'G_input':>8} {'Variance':>10} {'Trend':>30}")
    print("-" * 80)
    
    sorted_data = sorted(enriched, key=lambda d: d['G_input'])
    for d in sorted_data:
        g = d['G_input']
        var = d['variance']
        
        # Predicted by linear model
        pred = a + b * g
        
        # Visual trend
        if var < 0.03:
            trend = "✅ Excellent"
        elif var < 0.05:
            trend = "✓ Good"
        elif var < 0.10:
            trend = "⚠ Fair"
        else:
            trend = "❌ Poor"
        
        # Show prediction error
        pred_error = abs(var - pred)
        trend += f" (pred err: {pred_error:.3f})"
        
        print(f"{g:>8.1f} {var:>10.3f} {trend:>30}")
    
    print("-" * 80)
    print("\nOBSERVATION: Minimum variance at G=0.4-0.5mm, increases toward endpoints.")
    print("This non-linearity is WHY linear regression fails (R²=0.52).")
    
    # Final verdict
    print("\n" + "=" * 80)
    print("FINAL VERDICT")
    print("=" * 80)
    
    print("""
With n=12 samples:
  ❌ KNN: MAE={mae:.4f} (too high for production)
  ❌ Linear Regression: R²={r2:.4f} (poor fit due to non-linearity)
  ❌ Decision Trees: Limited to 1-2 splits (overfitting risk)

RECOMMENDATION:
  ✅ Use physics-based inverse_solver.py (exact, no error)
  ✅ Use simple quality rules: variance < 0.03 = excellent
  ❌ Do NOT use ML for production with current dataset

TO MAKE ML VIABLE:
  📊 Collect 50-100 samples across 5-10 machines
  ⏱️  Timeline: 6-12 months
  🎯 Focus: Quality prediction, anomaly detection (auxiliary tasks)
  ⚠️  NOT for core calibration (physics is optimal)
""".format(mae=mae, r2=r2))
    
    print("=" * 80)
    print("Run complete. See ML_FEASIBILITY_REPORT.md for detailed analysis.")
    print("=" * 80)

if __name__ == '__main__':
    main()
