# Machine Learning Implementation Guide
## Rotary Centerline Calibration - Practical ML Roadmap

**Status**: Optional future enhancement (NOT recommended for immediate use)  
**Prerequisite**: 50+ calibration samples required  
**Current recommendation**: Continue using physics-based `inverse_solver.py`

---

## Quick Start: Should You Use ML?

### Decision Tree

```
START
  ↓
Do you have 50+ calibration samples? ──NO──→ ❌ Don't use ML yet
  ↓ YES                                      Continue with inverse_solver.py
  │
Are samples from multiple machines? ──NO──→ ⚠️  Risk of overfitting
  ↓ YES                                     Single-machine patterns won't generalize
  │
Do you need to predict quality          ──YES──→ ✅ ML could help
from partial measurements?                      (Quality prediction task)
  ↓ NO
  │
Are you trying to replace the            ──YES──→ ❌ Don't use ML
core calibration calculation?                    Physics model is exact & optimal
  ↓ NO
  │
Do you need anomaly detection           ──YES──→ ✅ ML could help
or pattern discovery?                           (Auxiliary task)
  ↓
✅ Proceed with ML implementation
   (See sections below)
```

---

## Implementation Path 1: Quality Prediction (Recommended)

**Use case**: Predict final calibration quality before completing all measurements

### Problem Statement

**Input**: Partial measurements (e.g., only A1 and A2)  
**Output**: Predicted variance, symmetry, overall quality score  
**Benefit**: Early stopping if quality is already excellent

### Dataset Requirements

- **Minimum**: 50 samples
- **Recommended**: 100+ samples across 5-10 machines
- **Features**: A1, A2, B1, B2, machine_id, operator_id, date
- **Labels**: variance, symmetry, quality_score (calculated from full measurements)

### Model Selection

**Option 1: Gaussian Process Regression** (Best for uncertainty quantification)

```python
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, WhiteKernel

# Define kernel (length scale + noise)
kernel = RBF(length_scale=1.0) + WhiteKernel(noise_level=0.01)

# Train model
gpr = GaussianProcessRegressor(kernel=kernel, n_restarts_optimizer=10)
gpr.fit(X_train, y_train)

# Predict with uncertainty
y_pred, y_std = gpr.predict(X_test, return_std=True)

# Confidence interval: [y_pred - 2*y_std, y_pred + 2*y_std] (95%)
```

**Pros**: Native uncertainty, smooth predictions, kernel interpretability  
**Cons**: O(n³) training time, sensitive to kernel choice

**Option 2: Random Forest Regressor** (Best for robustness)

```python
from sklearn.ensemble import RandomForestRegressor

# Train ensemble
rf = RandomForestRegressor(
    n_estimators=200,
    max_depth=5,
    min_samples_split=10,
    min_samples_leaf=5,
    random_state=42
)
rf.fit(X_train, y_train)

# Predict
y_pred = rf.predict(X_test)

# Feature importance
importance = rf.feature_importances_
```

**Pros**: Robust to outliers, handles non-linearity, feature importance  
**Cons**: No native uncertainty, can overfit with small datasets

### Validation Strategy

```python
from sklearn.model_selection import LeaveOneGroupOut

# Leave-One-Machine-Out Cross-Validation
logo = LeaveOneGroupOut()
scores = []

for train_idx, test_idx in logo.split(X, y, groups=machine_ids):
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]
    
    model.fit(X_train, y_train)
    score = model.score(X_test, y_test)
    scores.append(score)

print(f"Mean R² across machines: {np.mean(scores):.3f}")
print(f"Std R²: {np.std(scores):.3f}")
```

**Success criteria**: R² > 0.7 on held-out machines

### Integration Example

```python
def predict_calibration_quality_early(a1, a2, model, threshold=0.05):
    """
    Predict quality after only two measurements.
    
    Args:
        a1, a2: Initial measurements
        model: Trained ML model
        threshold: Quality threshold for "excellent" (lower is better)
    
    Returns:
        prediction_result dict
    """
    # Feature vector
    X = [[a1, a2, (a1+a2)/2, abs(a1-a2)]]  # + engineered features
    
    # Predict
    if hasattr(model, 'predict') and hasattr(model, 'return_std'):
        # Gaussian Process
        pred_quality, pred_std = model.predict(X, return_std=True)
        confidence = 1.0 / (1.0 + pred_std)
    else:
        # Random Forest or other
        pred_quality = model.predict(X)[0]
        confidence = 0.8  # Default confidence
    
    # Recommendation
    if pred_quality < threshold:
        recommendation = "EXCELLENT - Continue with B1, B2"
    elif pred_quality < 2*threshold:
        recommendation = "GOOD - Continue with B1, B2"
    else:
        recommendation = "POOR - Check setup and restart"
    
    return {
        'predicted_quality': pred_quality,
        'confidence': confidence,
        'recommendation': recommendation,
        'should_continue': pred_quality < 3*threshold
    }
```

---

## Implementation Path 2: Anomaly Detection

**Use case**: Flag unusual measurement patterns for manual review

### Problem Statement

**Input**: Full measurement set (A1, A2, B1, B2)  
**Output**: Anomaly score (0-1, where 1 = highly anomalous)  
**Benefit**: Catch probe drift, setup errors, operator mistakes

### Dataset Requirements

- **Minimum**: 30 "good" calibrations (clean, expert-validated)
- **Optional**: 10+ "bad" calibrations (known errors) for supervised learning
- **Features**: All measurements + derived metrics

### Model Selection

**Option 1: Isolation Forest** (Unsupervised, best for outliers)

```python
from sklearn.ensemble import IsolationForest

# Train on "normal" data only
iso_forest = IsolationForest(
    contamination=0.1,  # Expect 10% anomalies
    random_state=42
)
iso_forest.fit(X_normal)

# Predict (-1 = anomaly, 1 = normal)
anomaly_labels = iso_forest.predict(X_new)
anomaly_scores = iso_forest.score_samples(X_new)  # Lower = more anomalous
```

**Option 2: One-Class SVM** (Boundary-based)

```python
from sklearn.svm import OneClassSVM

# Train boundary around normal data
svm = OneClassSVM(kernel='rbf', gamma='auto', nu=0.1)
svm.fit(X_normal)

# Predict
anomaly_labels = svm.predict(X_new)
```

**Option 3: Autoencoder** (Deep learning, needs 100+ samples)

```python
from tensorflow.keras import Sequential
from tensorflow.keras.layers import Dense

# Encoder-decoder network
autoencoder = Sequential([
    Dense(8, activation='relu', input_shape=(4,)),   # A1,A2,B1,B2
    Dense(4, activation='relu'),  # Bottleneck
    Dense(8, activation='relu'),
    Dense(4, activation='linear') # Reconstruct input
])

autoencoder.compile(optimizer='adam', loss='mse')
autoencoder.fit(X_normal, X_normal, epochs=100)

# Anomaly = high reconstruction error
reconstructions = autoencoder.predict(X_new)
mse = ((X_new - reconstructions)**2).mean(axis=1)
anomaly_scores = mse  # High MSE = anomaly
```

### Integration Example

```python
def check_for_anomalies(a1, a2, b1, b2, model, threshold=0.1):
    """
    Check if measurement pattern is anomalous.
    
    Returns:
        is_anomalous (bool), confidence (float), explanation (str)
    """
    X = [[a1, a2, b1, b2]]
    
    # Get anomaly score
    if hasattr(model, 'score_samples'):
        score = model.score_samples(X)[0]
        is_anomalous = score < threshold
    else:
        label = model.predict(X)[0]
        is_anomalous = (label == -1)
        score = 0.5
    
    # Explain why
    if is_anomalous:
        # Check specific patterns
        if abs(a1 - b2) > 0.1:
            explanation = "Large drift between initial and final measurements"
        elif abs(b1 - a2) > 0.05:
            explanation = "Unusual rotation mismatch"
        elif max(a1,a2,b1,b2) - min(a1,a2,b1,b2) > 0.15:
            explanation = "Excessive measurement variance"
        else:
            explanation = "Unusual pattern detected (unknown cause)"
    else:
        explanation = "Normal calibration pattern"
    
    return {
        'is_anomalous': is_anomalous,
        'anomaly_score': score,
        'explanation': explanation,
        'action': 'REVIEW MANUALLY' if is_anomalous else 'PROCEED'
    }
```

---

## Implementation Path 3: Hybrid Physics + ML

**Use case**: Combine deterministic physics model with learned corrections

### Architecture

```
Input: (A1, A2, B1, B2)
         ↓
┌────────────────────────┐
│  Physics Model         │  ← inverse_solver.py (exact)
│  (Inverse Solver)      │
└────────────────────────┘
         ↓
    Base Prediction
         ↓
┌────────────────────────┐
│  ML Correction Layer   │  ← Learns systematic biases
│  (Trained on residuals)│
└────────────────────────┘
         ↓
    Corrected Prediction ± Uncertainty
         ↓
┌────────────────────────┐
│  Human Validation      │  ← Always required
└────────────────────────┘
```

### Training Approach

**Step 1**: Collect ground truth data

```python
# For each calibration trial:
# 1. Run physics model: pred_physics = inverse_solver.solve_inverse(...)
# 2. Measure actual quality: actual_quality = calculate_quality(A1,A2,B1,B2)
# 3. Calculate residual: residual = actual_quality - pred_physics.quality_estimate

# Build training set
X_train = []  # Features: measurements + physics predictions
y_train = []  # Targets: residuals (what physics model missed)

for trial in calibration_data:
    physics_pred = inverse_solver.solve_inverse(trial['output_deltas'])
    
    features = [
        trial['A1'], trial['A2'], trial['B1'], trial['B2'],
        physics_pred['centerline_offset_raw'],
        trial['machine_id_encoded'],
        trial['operator_id_encoded'],
        trial['ambient_temp']
    ]
    
    actual_quality = trial['variance']
    # If physics model had quality estimate:
    # residual = actual_quality - physics_pred['quality_estimate']
    # For now, predict quality directly:
    
    X_train.append(features)
    y_train.append(actual_quality)
```

**Step 2**: Train correction model

```python
from sklearn.ensemble import GradientBoostingRegressor

# Train on residuals
correction_model = GradientBoostingRegressor(
    n_estimators=100,
    learning_rate=0.1,
    max_depth=3,
    random_state=42
)
correction_model.fit(X_train, y_train)
```

**Step 3**: Inference with hybrid model

```python
def predict_with_hybrid_model(measurements, machine_features):
    """
    Combine physics and ML predictions.
    """
    # Physics model (deterministic)
    output_deltas = calculate_output_deltas(measurements)
    physics_result = inverse_solver.solve_inverse(
        output_deltas, 
        method='decoupled'
    )
    
    # ML correction (learned biases)
    features = [
        *measurements.values(),
        physics_result['centerline_offset_raw'],
        *machine_features.values()
    ]
    ml_correction = correction_model.predict([features])[0]
    
    # Combine (weighted average)
    alpha = 0.8  # Trust physics model 80%
    final_prediction = alpha * physics_result['quality_estimate'] + \
                       (1-alpha) * ml_correction
    
    return {
        'physics_prediction': physics_result,
        'ml_correction': ml_correction,
        'final_prediction': final_prediction,
        'confidence': calculate_confidence(features)
    }
```

**Advantages of hybrid approach**:
- Physics model ensures baseline correctness
- ML learns machine-specific patterns
- Degrades gracefully (if ML fails, physics still works)
- Interpretable (can inspect both components)

---

## Data Collection Specification

### Schema for Production Dataset

```python
calibration_record = {
    # Identifiers
    'record_id': 'CAL-2026-07-24-001',
    'machine_id': 'VMX-SR-042',
    'operator_id': 'OP-123',
    'timestamp': '2026-07-24T14:32:15Z',
    
    # Setup parameters
    'probe_type': 'Mitutoyo-543-250B',
    'probe_serial': 'P-98765',
    'sphere_radius_mm': 12.7,
    'sphere_material': 'tungsten_carbide',
    'gauge_block_height_mm': 152.4,
    'master_tool_length_mm': 127.00508,
    
    # Environmental conditions
    'ambient_temp_C': 21.3,
    'humidity_percent': 45,
    'machine_warmup_minutes': 30,
    
    # Raw measurements
    'measurements': {
        'A1': 0.40,  # Initial position (0°)
        'A2': 0.38,  # -90° rotation
        'B1': 0.40,  # +90° rotation
        'B2': 0.38   # Return to 0°
    },
    
    # Calculated metrics
    'quality_metrics': {
        'variance': 0.020,
        'rotation_match': 0.020,
        'symmetry': 0.000,
        'quality_score': 0.040
    },
    
    # Physics model results
    'physics_result': {
        'centerline_X': 0.01,
        'centerline_Z': 241.305,
        'input_deltas': {...}
    },
    
    # Expert assessment
    'expert_label': 'excellent',  # excellent/good/fair/poor
    'expert_confidence': 0.95,
    'expert_notes': 'Measurements very stable, no vibration detected',
    
    # Outcome
    'calibration_accepted': True,
    'G_applied': 0.4,
    'verification_run_passed': True
}
```

### Automated Logging

Add to calibration workflow:

```python
def log_calibration_to_ml_database(measurements, quality_metrics, 
                                     machine_info, expert_assessment):
    """
    Automatic logging for ML training dataset.
    """
    import json
    from datetime import datetime
    
    record = {
        'record_id': f"CAL-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        'timestamp': datetime.now().isoformat(),
        'measurements': measurements,
        'quality_metrics': quality_metrics,
        'machine_info': machine_info,
        'expert_assessment': expert_assessment
    }
    
    # Append to JSONL file (one record per line)
    with open('calibration_ml_dataset.jsonl', 'a') as f:
        f.write(json.dumps(record) + '\n')
    
    print(f"✓ Logged calibration record: {record['record_id']}")
```

---

## Training Pipeline

### Complete Training Script Template

```python
# train_ml_model.py

import json
import numpy as np
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
import joblib

# 1. Load data
def load_dataset(path='calibration_ml_dataset.jsonl'):
    records = []
    with open(path, 'r') as f:
        for line in f:
            records.append(json.loads(line))
    return records

# 2. Feature engineering
def extract_features(record):
    m = record['measurements']
    features = [
        m['A1'], m['A2'], m['B1'], m['B2'],
        (m['A1'] + m['A2'] + m['B1'] + m['B2']) / 4,  # mean
        max(m.values()) - min(m.values()),             # range
        abs(m['B1'] - m['A2']),                        # rotation_match
        abs((m['A1'] + m['B2']) - (m['A2'] + m['B1'])), # symmetry
        # Add machine-specific features if available
        # record['machine_info'].get('age_years', 0),
        # record['ambient_temp_C'],
    ]
    return features

def extract_target(record):
    return record['quality_metrics']['variance']

# 3. Prepare dataset
records = load_dataset()
X = np.array([extract_features(r) for r in records])
y = np.array([extract_target(r) for r in records])
machine_groups = [r['machine_id'] for r in records]

print(f"Loaded {len(records)} calibration records")
print(f"Feature shape: {X.shape}")
print(f"Target range: [{y.min():.4f}, {y.max():.4f}]")

# 4. Train with cross-validation
logo = LeaveOneGroupOut()
rf = RandomForestRegressor(n_estimators=200, max_depth=5, random_state=42)

cv_scores = []
for train_idx, test_idx in logo.split(X, y, groups=machine_groups):
    rf.fit(X[train_idx], y[train_idx])
    y_pred = rf.predict(X[test_idx])
    score = r2_score(y[test_idx], y_pred)
    cv_scores.append(score)
    print(f"  Fold R²: {score:.3f}")

print(f"\nMean CV R²: {np.mean(cv_scores):.3f} ± {np.std(cv_scores):.3f}")

# 5. Train final model on all data
rf.fit(X, y)

# 6. Save model
joblib.dump(rf, 'calibration_quality_model.pkl')
print("\n✓ Model saved to calibration_quality_model.pkl")

# 7. Feature importance
feature_names = ['A1', 'A2', 'B1', 'B2', 'mean', 'range', 
                 'rotation_match', 'symmetry']
importances = rf.feature_importances_
for name, imp in sorted(zip(feature_names, importances), 
                        key=lambda x: x[1], reverse=True):
    print(f"  {name:20s}: {imp:.4f}")
```

### Deployment Script

```python
# predict_quality.py

import joblib
import numpy as np

# Load trained model
model = joblib.load('calibration_quality_model.pkl')

def predict_calibration_quality(a1, a2, b1, b2):
    """
    Predict quality from measurements.
    
    Usage:
        result = predict_calibration_quality(0.40, 0.38, 0.40, 0.38)
        print(f"Predicted variance: {result['variance']:.4f}")
    """
    # Feature engineering (must match training)
    features = [
        a1, a2, b1, b2,
        (a1 + a2 + b1 + b2) / 4,
        max(a1, a2, b1, b2) - min(a1, a2, b1, b2),
        abs(b1 - a2),
        abs((a1 + b2) - (a2 + b1))
    ]
    
    # Predict
    X = np.array([features])
    pred_variance = model.predict(X)[0]
    
    # Classify quality
    if pred_variance < 0.03:
        quality_label = 'excellent'
    elif pred_variance < 0.05:
        quality_label = 'good'
    elif pred_variance < 0.10:
        quality_label = 'fair'
    else:
        quality_label = 'poor'
    
    return {
        'predicted_variance': pred_variance,
        'quality_label': quality_label,
        'confidence': 0.8,  # From model uncertainty if available
        'recommendation': f"Quality is {quality_label} (variance={pred_variance:.4f})"
    }

# Example
if __name__ == '__main__':
    # Trial 6 (best trial from dataset)
    result = predict_calibration_quality(0.40, 0.38, 0.40, 0.38)
    print(result)
```

---

## Validation and Monitoring

### Model Performance Metrics

```python
def evaluate_model_performance(model, X_test, y_test):
    """
    Comprehensive model evaluation.
    """
    from sklearn.metrics import (mean_absolute_error, mean_squared_error, 
                                   r2_score, max_error)
    import numpy as np
    
    y_pred = model.predict(X_test)
    
    metrics = {
        'MAE': mean_absolute_error(y_test, y_pred),
        'RMSE': np.sqrt(mean_squared_error(y_test, y_pred)),
        'R²': r2_score(y_test, y_pred),
        'Max_Error': max_error(y_test, y_pred),
        'Mean_Pred': y_pred.mean(),
        'Mean_True': y_test.mean(),
    }
    
    print("Model Performance:")
    for name, value in metrics.items():
        print(f"  {name:15s}: {value:.4f}")
    
    # Success criteria
    if metrics['R²'] > 0.7 and metrics['MAE'] < 0.02:
        print("\n✅ Model meets production quality standards")
    else:
        print("\n⚠️  Model needs improvement before production use")
    
    return metrics
```

### Production Monitoring

```python
def monitor_model_drift(new_predictions, new_actuals, 
                        baseline_mae=0.015, alert_threshold=1.5):
    """
    Detect model performance degradation over time.
    
    Args:
        new_predictions: Recent model predictions
        new_actuals: Corresponding ground truth values
        baseline_mae: Expected MAE from validation
        alert_threshold: Multiplier for alert (1.5 = 50% worse)
    """
    import numpy as np
    
    current_mae = np.mean(np.abs(new_predictions - new_actuals))
    
    if current_mae > baseline_mae * alert_threshold:
        print(f"⚠️  MODEL DRIFT ALERT")
        print(f"   Current MAE: {current_mae:.4f}")
        print(f"   Baseline MAE: {baseline_mae:.4f}")
        print(f"   Degradation: {current_mae/baseline_mae:.2f}x")
        print(f"   Action: Retrain model with recent data")
        return True
    else:
        print(f"✓ Model performance stable (MAE={current_mae:.4f})")
        return False
```

---

## Appendix: Gotchas and Best Practices

### Common Pitfalls

1. **❌ Data leakage**: Don't include future data in training
   ```python
   # WRONG: Shuffle before split
   X_train, X_test = train_test_split(X, y, shuffle=True)
   
   # RIGHT: Temporal or group-based split
   split_date = '2026-06-01'
   train_mask = dates < split_date
   X_train, X_test = X[train_mask], X[~train_mask]
   ```

2. **❌ Overfitting on small datasets**: Use regularization
   ```python
   # WRONG: Complex model, no regularization
   rf = RandomForestRegressor(n_estimators=1000, max_depth=None)
   
   # RIGHT: Constrained model
   rf = RandomForestRegressor(
       n_estimators=100, 
       max_depth=3,              # Limit complexity
       min_samples_split=10,     # Require more data per split
       min_samples_leaf=5        # Prevent tiny leaves
   )
   ```

3. **❌ Ignoring machine-specific patterns**: Use mixed-effects models
   ```python
   # Add machine ID as feature (one-hot encoded)
   from sklearn.preprocessing import OneHotEncoder
   
   machine_encoder = OneHotEncoder()
   machine_features = machine_encoder.fit_transform(machine_ids)
   X_with_machine = np.hstack([X, machine_features.toarray()])
   ```

### Best Practices

✅ **Start simple**: Linear regression → Random Forest → Gradient Boosting  
✅ **Use domain knowledge**: Physics model as baseline, ML for corrections  
✅ **Validate properly**: Leave-one-machine-out, not random split  
✅ **Monitor performance**: Track MAE/R² over time, alert on drift  
✅ **Keep human in loop**: ML suggests, human decides  
✅ **Document everything**: Model version, training data, hyperparameters  

---

## Summary: When to Use Each Approach

| Task | Sample Size | Recommended Approach | Priority |
|------|-------------|---------------------|----------|
| **Core calibration calculation** | Any | ✅ Physics model (inverse_solver.py) | ⭐⭐⭐ |
| **Quality prediction** | 50+ | ✅ Gaussian Process / Random Forest | ⭐⭐ |
| **Anomaly detection** | 30+ | ✅ Isolation Forest | ⭐⭐ |
| **Operator skill assessment** | 100+ | ✅ Classification (Logistic Regression) | ⭐ |
| **Machine health monitoring** | 50+ per machine | ✅ Time series analysis | ⭐ |
| **Transfer learning** | 100+ total | ⚠️  Advanced (domain adaptation) | ⭐ |

**Current project status (n=12)**: ❌ No ML approach is recommended yet.

---

**Next steps**: 
1. Continue using `inverse_solver.py` for production
2. Collect 50+ calibration samples (6-12 months)
3. Revisit ML implementation with expanded dataset
4. Start with quality prediction (easiest, highest ROI)

*End of implementation guide*
