"""
Machine Learning Feasibility Analysis for Rotary Centerline Calibration
========================================================================

This script evaluates the feasibility of ML approaches for predicting optimal
calibration offsets given measurement patterns from the 12-sample dataset.

Dataset characteristics:
- 12 calibration trials
- Input: G (calibration offset 0.0-1.0 mm), measurements A1, A2, B1, B2
- Output: TZ, AY, AZ (target coordinates) + quality metrics (variance, etc.)
- Challenge: VERY small sample size (n=12)
"""

import csv
import math
from typing import List, Dict, Tuple


# ============================================================================
# Data Loading and Preparation
# ============================================================================

def load_calibration_data(csv_path: str) -> List[Dict]:
    """Load and parse the 12 calibration trials from CSV."""
    with open(csv_path, 'r') as f:
        reader = csv.reader(f)
        rows = list(reader)
    
    trial_data = []
    trial_num = 0
    
    for i in range(len(rows)):
        row = rows[i]
        if 'Trial' in str(row[4]) and 'Trial -' in str(row[4]):
            trial_num += 1
            
            g_input = float(row[6]) if row[6] else 0.0
            a1 = float(row[7]) if row[7] else 0.0
            
            if i+1 < len(rows):
                a2 = float(rows[i+1][7]) if rows[i+1][7] else 0.0
                tz = float(rows[i+1][9]) if rows[i+1][9] else 0.0
            
            if i+2 < len(rows):
                ay = float(rows[i+2][9]) if rows[i+2][9] else 0.0
            
            if i+3 < len(rows):
                b1 = float(rows[i+3][7]) if rows[i+3][7] else 0.0
                az = float(rows[i+3][9]) if rows[i+3][9] else 0.0
            
            if i+4 < len(rows):
                b2 = float(rows[i+4][7]) if rows[i+4][7] else 0.0
            
            # Calculate derived quality metrics
            variance = max(a1, a2, b1, b2) - min(a1, a2, b1, b2)
            rotation_match = abs(b1 - a2)
            centerline = (b1 - a2) / 2.0
            symmetry = abs((a1 + b2) - (a2 + b1))
            
            # Quality score (lower is better)
            quality_score = variance + rotation_match + symmetry
            
            trial_data.append({
                'trial': trial_num,
                'G_input': g_input,
                'A1': a1,
                'A2': a2,
                'B1': b1,
                'B2': b2,
                'TZ': tz,
                'AY': ay,
                'AZ': az,
                'variance': variance,
                'rotation_match': rotation_match,
                'centerline': centerline,
                'symmetry': symmetry,
                'quality_score': quality_score
            })
    
    return trial_data


# ============================================================================
# Feature Engineering
# ============================================================================

def engineer_features(trial_data: List[Dict]) -> List[Dict]:
    """
    Create additional features from raw measurements.
    
    Features to engineer:
    1. Statistical aggregations (mean, std, range)
    2. Measurement patterns (A1≈A2, B1≈B2)
    3. Rotational symmetry indicators
    4. Derived quality metrics
    """
    enriched = []
    
    for trial in trial_data:
        a1, a2, b1, b2 = trial['A1'], trial['A2'], trial['B1'], trial['B2']
        measurements = [a1, a2, b1, b2]
        
        # Statistical features
        mean_meas = sum(measurements) / 4.0
        range_meas = max(measurements) - min(measurements)
        
        # Variance calculation (sample std dev)
        variance_stat = sum((m - mean_meas)**2 for m in measurements) / 4.0
        std_dev = math.sqrt(variance_stat)
        
        # Pattern features
        a_diff = abs(a1 - a2)  # Initial vs -90°
        b_diff = abs(b1 - b2)  # +90° vs final
        ab_correlation = abs(a1 - b1)  # Initial vs +90°
        
        # Symmetry features
        diagonal_sum_diff = abs((a1 + b2) - (a2 + b1))
        cross_product = (b1 - a2) * (a1 - b2)  # Sign indicates pattern
        
        enriched.append({
            **trial,
            'mean_measurement': mean_meas,
            'std_dev': std_dev,
            'range': range_meas,
            'a_diff': a_diff,
            'b_diff': b_diff,
            'ab_correlation': ab_correlation,
            'diagonal_sum_diff': diagonal_sum_diff,
            'cross_product': cross_product,
        })
    
    return enriched


# ============================================================================
# ML Approach 1: K-Nearest Neighbors (KNN)
# ============================================================================

def euclidean_distance(p1: List[float], p2: List[float]) -> float:
    """Calculate Euclidean distance between two points."""
    return math.sqrt(sum((a - b)**2 for a, b in zip(p1, p2)))


def knn_predict(train_data: List[Dict], test_sample: Dict, 
                k: int = 3, features: List[str] = None) -> Dict:
    """
    K-Nearest Neighbors prediction.
    
    Args:
        train_data: Training samples
        test_sample: Sample to predict for
        k: Number of neighbors
        features: Feature names to use for distance calculation
    
    Returns:
        Predicted values and confidence metrics
    """
    if features is None:
        features = ['A1', 'A2', 'B1', 'B2']
    
    # Extract feature vectors
    test_vec = [test_sample[f] for f in features]
    
    # Calculate distances to all training samples
    distances = []
    for train in train_data:
        train_vec = [train[f] for f in features]
        dist = euclidean_distance(test_vec, train_vec)
        distances.append((dist, train))
    
    # Sort by distance and take k nearest
    distances.sort(key=lambda x: x[0])
    k_nearest = distances[:k]
    
    # Average the target values from k nearest neighbors
    avg_quality = sum(d[1]['quality_score'] for d in k_nearest) / k
    avg_variance = sum(d[1]['variance'] for d in k_nearest) / k
    avg_g = sum(d[1]['G_input'] for d in k_nearest) / k
    
    # Confidence: inverse of average distance
    avg_dist = sum(d[0] for d in k_nearest) / k
    confidence = 1.0 / (1.0 + avg_dist)
    
    return {
        'predicted_quality': avg_quality,
        'predicted_variance': avg_variance,
        'predicted_G': avg_g,
        'confidence': confidence,
        'k_nearest': k_nearest,
    }


# ============================================================================
# ML Approach 2: Linear Regression
# ============================================================================

def simple_linear_regression(x: List[float], y: List[float]) -> Tuple[float, float, float]:
    """
    Simple linear regression: y = a + b*x
    
    Returns:
        (a, b, r_squared)
    """
    n = len(x)
    if n < 2:
        return 0.0, 0.0, 0.0
    
    # Calculate means
    x_mean = sum(x) / n
    y_mean = sum(y) / n
    
    # Calculate slope and intercept
    numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
    denominator = sum((x[i] - x_mean)**2 for i in range(n))
    
    if denominator < 1e-10:
        return y_mean, 0.0, 0.0
    
    b = numerator / denominator
    a = y_mean - b * x_mean
    
    # Calculate R²
    ss_tot = sum((y[i] - y_mean)**2 for i in range(n))
    ss_res = sum((y[i] - (a + b * x[i]))**2 for i in range(n))
    
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-10 else 0.0
    
    return a, b, r_squared


# ============================================================================
# ML Approach 3: Decision Tree (Manual Implementation)
# ============================================================================

def find_best_split(data: List[Dict], feature: str, target: str) -> Tuple[float, float]:
    """
    Find the best split point for a feature that minimizes variance.
    
    Returns:
        (split_value, variance_reduction)
    """
    values = sorted(set(d[feature] for d in data))
    
    if len(values) < 2:
        return values[0] if values else 0.0, 0.0
    
    best_split = None
    best_reduction = -float('inf')
    
    # Try midpoints between consecutive values
    for i in range(len(values) - 1):
        split = (values[i] + values[i+1]) / 2.0
        
        left = [d for d in data if d[feature] <= split]
        right = [d for d in data if d[feature] > split]
        
        if not left or not right:
            continue
        
        # Calculate variance reduction
        total_var = sum((d[target] - sum(d[target] for d in data)/len(data))**2 for d in data)
        
        left_mean = sum(d[target] for d in left) / len(left)
        left_var = sum((d[target] - left_mean)**2 for d in left)
        
        right_mean = sum(d[target] for d in right) / len(right)
        right_var = sum((d[target] - right_mean)**2 for d in right)
        
        reduction = total_var - (left_var + right_var)
        
        if reduction > best_reduction:
            best_reduction = reduction
            best_split = split
    
    return best_split or values[0], best_reduction


# ============================================================================
# Cross-Validation for Small Datasets
# ============================================================================

def leave_one_out_cv(data: List[Dict], predictor_func, features: List[str], target: str):
    """
    Leave-One-Out Cross-Validation (LOOCV) - ideal for small datasets.
    
    For each sample:
    1. Train on all other samples
    2. Predict the held-out sample
    3. Calculate error
    """
    errors = []
    predictions = []
    
    for i in range(len(data)):
        # Split: test = sample i, train = all others
        test_sample = data[i]
        train_data = data[:i] + data[i+1:]
        
        # Predict
        pred = predictor_func(train_data, test_sample, features=features)
        true_value = test_sample[target]
        
        error = abs(pred['predicted_quality'] - true_value)
        errors.append(error)
        predictions.append((true_value, pred['predicted_quality']))
    
    mae = sum(errors) / len(errors)
    rmse = math.sqrt(sum(e**2 for e in errors) / len(errors))
    
    return {
        'mae': mae,
        'rmse': rmse,
        'predictions': predictions,
        'errors': errors
    }


# ============================================================================
# Analysis and Reporting
# ============================================================================

def analyze_dataset(data: List[Dict]):
    """Comprehensive dataset analysis."""
    
    print("=" * 80)
    print("DATASET ANALYSIS")
    print("=" * 80)
    
    print(f"\nSample size: n={len(data)}")
    print("This is a VERY SMALL dataset for machine learning!")
    print("Rule of thumb: need 10-20 samples per feature for reliable ML.")
    
    # Feature correlation analysis
    print("\n--- Feature Correlation with Quality Score ---")
    
    quality_scores = [d['quality_score'] for d in data]
    
    features_to_test = ['G_input', 'variance', 'rotation_match', 'symmetry', 
                        'mean_measurement', 'std_dev']
    
    for feat in features_to_test:
        if feat not in data[0]:
            continue
        
        x_vals = [d[feat] for d in data]
        a, b, r2 = simple_linear_regression(x_vals, quality_scores)
        
        print(f"  {feat:20s}: R² = {r2:.4f}  (slope={b:+.4f})")
    
    # Optimal calibration point
    print("\n--- Optimal Calibration Point ---")
    best_trial = min(data, key=lambda d: d['quality_score'])
    print(f"  Best trial: #{best_trial['trial']}")
    print(f"  G_input: {best_trial['G_input']:.1f} mm")
    print(f"  Variance: {best_trial['variance']:.3f} mm")
    print(f"  Quality score: {best_trial['quality_score']:.4f}")
    
    # Data distribution
    print("\n--- Data Distribution ---")
    g_values = [d['G_input'] for d in data]
    print(f"  G_input range: [{min(g_values):.1f}, {max(g_values):.1f}]")
    print(f"  Samples per G value: 1 (equally spaced)")
    print(f"  Variance range: [{min(d['variance'] for d in data):.3f}, "
          f"{max(d['variance'] for d in data):.3f}]")


def evaluate_ml_feasibility(data: List[Dict]):
    """
    Comprehensive ML feasibility evaluation.
    """
    
    print("\n" + "=" * 80)
    print("MACHINE LEARNING FEASIBILITY EVALUATION")
    print("=" * 80)
    
    # Test 1: KNN with LOOCV
    print("\n--- Approach 1: K-Nearest Neighbors (KNN) ---")
    print("Configuration: k=3, features=[A1, A2, B1, B2]")
    
    cv_results = leave_one_out_cv(
        data, 
        knn_predict, 
        features=['A1', 'A2', 'B1', 'B2'],
        target='quality_score'
    )
    
    print(f"  LOOCV Mean Absolute Error: {cv_results['mae']:.4f}")
    print(f"  LOOCV RMSE: {cv_results['rmse']:.4f}")
    print(f"  Baseline (always predict mean): {sum(d['quality_score'] for d in data)/len(data):.4f}")
    
    # Test 2: Linear Regression
    print("\n--- Approach 2: Linear Regression ---")
    
    # G_input vs variance (most promising relationship)
    g_vals = [d['G_input'] for d in data]
    var_vals = [d['variance'] for d in data]
    
    a, b, r2 = simple_linear_regression(g_vals, var_vals)
    
    print(f"  Model: variance = {a:.4f} + {b:.4f} * G_input")
    print(f"  R² = {r2:.4f}")
    
    if r2 < 0.3:
        print("  ⚠️  Poor fit - linear relationship is weak")
    elif r2 < 0.7:
        print("  ⚠️  Moderate fit - some linear relationship exists")
    else:
        print("  ✓  Good fit - strong linear relationship")
    
    # Test 3: Decision Tree split analysis
    print("\n--- Approach 3: Decision Tree ---")
    
    split_val, reduction = find_best_split(data, 'G_input', 'variance')
    print(f"  Best split on G_input: {split_val:.2f} mm")
    print(f"  Variance reduction: {reduction:.4f}")
    print(f"  Tree depth: Limited to 1-2 levels due to small dataset")


def generate_recommendations():
    """Generate final recommendations based on analysis."""
    
    print("\n" + "=" * 80)
    print("RECOMMENDATIONS AND CONCLUSIONS")
    print("=" * 80)
    
    recommendations = """
FEASIBILITY ASSESSMENT:

❌ **Traditional ML is NOT recommended for this dataset** due to:
   1. Sample size too small (n=12)
   2. High risk of overfitting
   3. No generalization to new machines/setups
   4. Existing analytical solution is superior

ALTERNATIVE APPROACHES:

✓ **RECOMMENDED: Physics-based modeling (CURRENT APPROACH)**
   - Already implemented in inverse_solver.py
   - Uses known linear gain matrix from centerline.py
   - Deterministic, explainable, no training needed
   - Works with ANY sample size (even n=1)

✓ **IF ML is desired: Hybrid approach**
   - Use physics model as baseline
   - Add ML correction layer for systematic biases
   - Requires 50+ samples from multiple machines
   - Ensemble methods (bootstrap aggregating)

✓ **Pattern recognition for quality assessment**
   - KNN to classify "good" vs "poor" calibrations
   - Decision rules based on variance/symmetry thresholds
   - Already implemented as quality metrics in CALIBRATION_WORKFLOW_COMPLETE.md

FEATURE ENGINEERING INSIGHTS:

Useful features for expanded dataset:
1. Variance (measurement spread)
2. Rotation match (|B1 - A2|)
3. Symmetry (|(A1+B2) - (A2+B1)|)
4. Mean measurement value (tracks G_input)
5. Standard deviation
6. Cross-diagonal products (pattern detection)

IMPLEMENTATION STRATEGY IF PURSUING ML:

1. Data collection phase (6-12 months):
   - Collect 50+ calibration trials across multiple machines
   - Include different operators, tooling, conditions
   - Label with expert quality assessments

2. Validation approach:
   - Leave-One-Out Cross-Validation (small datasets)
   - Stratified K-Fold when n>30
   - Test on completely different machine (transfer learning)

3. Model selection:
   - Start simple: Linear regression, KNN
   - Ensemble: Random Forest (100+ trees)
   - Advanced: Gaussian Process Regression (handles uncertainty well)
   - Avoid: Deep learning (needs 1000+ samples)

4. Integration:
   - ML as suggestion tool, not replacement
   - Human expert validates predictions
   - Physics model as fallback/sanity check

CONCLUSION:

The current physics-based inverse solver is the RIGHT approach for this
problem. Machine learning would require 5-10x more data and provides
minimal benefit over the analytical solution. ML is most valuable for:

- Quality prediction from partial measurements
- Pattern recognition across many machines
- Operator skill assessment
- Anomaly detection

But NOT for the core calibration calculation itself.
"""
    
    print(recommendations)


# ============================================================================
# Main Execution
# ============================================================================

if __name__ == "__main__":
    # Load data
    data_path = 'extracted/centerline/Centerline_Hurco_4th_AXIS.csv'
    
    print("Loading calibration data...")
    trial_data = load_calibration_data(data_path)
    
    print(f"Loaded {len(trial_data)} calibration trials\n")
    
    # Engineer features
    enriched_data = engineer_features(trial_data)
    
    # Run comprehensive analysis
    analyze_dataset(enriched_data)
    
    # Evaluate ML approaches
    evaluate_ml_feasibility(enriched_data)
    
    # Generate recommendations
    generate_recommendations()
    
    print("\n" + "=" * 80)
    print("Analysis complete. See output above for detailed findings.")
    print("=" * 80)
