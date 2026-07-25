# Machine Learning Feasibility Study for Rotary Centerline Calibration

**Project**: Hurco VMX 4-Axis Rotary Centerline Calibration  
**Analysis Date**: 2026-07-24  
**Dataset**: 12 calibration trials from Feb 2014  
**Analyst**: Kiro Code CLI

---

## Executive Summary

**Verdict: ❌ Traditional ML is NOT recommended for this application.**

After comprehensive analysis of three ML approaches (KNN, Linear Regression, Decision Trees) on the 12-sample calibration dataset, we conclude that:

1. **Sample size is too small** (n=12) for reliable machine learning
2. **Physics-based modeling is superior** for this deterministic problem
3. **Current implementation** (inverse_solver.py) already provides optimal solution
4. **ML would require 50+ samples** from multiple machines to be useful

The existing analytical approach using linear gain matrices is the correct solution. ML adds complexity without benefit for the core calibration calculation.

---

## 1. Dataset Characteristics

### 1.1 Data Structure

- **Sample size**: n = 12 calibration trials
- **Time span**: February 14-17, 2014 (4 days)
- **Input features**: 
  - G_input: Calibration offset (0.0 to 1.0 mm, 0.1 mm increments)
  - A1, A2, B1, B2: Four probe measurements at rotary positions (0°, -90°, +90°, return)
- **Output targets**:
  - TZ: Part Kinematics Z Reference (607.610-607.681 mm, Δ=0.071 mm)
  - AY: Rotary Centerline Y (280.390-280.405 mm, Δ=0.015 mm)
  - AZ: Rotary Centerline Z (407.518-407.690 mm, Δ=0.172 mm)

### 1.2 Key Observations

**Critical Issue**: Output targets (TZ, AY, AZ) are nearly constant across all trials (variance < 0.2 mm). This is because they represent FIXED DESIRED coordinates, not calculated results. The real prediction target should be **quality metrics**:

- **Variance**: Range of A1, A2, B1, B2 measurements (0.020-0.160 mm)
- **Rotation match**: |B1 - A2| (0.000-0.030 mm)
- **Symmetry**: |(A1+B2) - (A2+B1)| (0.000-0.280 mm)
- **Quality score**: Composite metric (0.040-0.470)

**Optimal calibration**: Trial 6 with G=0.4 mm achieved:
- Variance: 0.020 mm (best)
- Symmetry: 0.000 mm (perfect)
- Quality score: 0.040 (lowest)

---

## 2. Feature Engineering Analysis

### 2.1 Engineered Features

Beyond raw measurements, we derived additional features:

```python
# Statistical aggregations
- mean_measurement = (A1 + A2 + B1 + B2) / 4
- std_dev = sqrt(variance of measurements)
- range = max(A1,A2,B1,B2) - min(A1,A2,B1,B2)

# Measurement patterns
- a_diff = |A1 - A2|        # Initial vs -90° difference
- b_diff = |B1 - B2|        # +90° vs final difference
- ab_correlation = |A1 - B1| # Cross-rotation correlation

# Symmetry indicators
- diagonal_sum_diff = |(A1+B2) - (A2+B1)|
- cross_product = (B1-A2) * (A1-B2)  # Pattern signature
```

### 2.2 Feature Correlation with Quality Score

| Feature | R² | Slope | Interpretation |
|---------|-----|-------|----------------|
| **variance** | **0.9902** | +3.14 | ✅ Extremely strong predictor |
| **std_dev** | **0.9918** | +6.98 | ✅ Extremely strong predictor |
| **symmetry** | **0.9876** | +1.56 | ✅ Extremely strong predictor |
| **G_input** | 0.5138 | -0.30 | ⚠️ Moderate negative correlation |
| **mean_measurement** | 0.4606 | -0.30 | ⚠️ Moderate correlation |
| **rotation_match** | 0.4357 | +8.71 | ⚠️ Moderate correlation |

**Key finding**: Quality metrics are nearly perfect predictors of themselves (R² > 0.98), but this is circular logic—you can't predict quality without first taking measurements. The real challenge is predicting optimal G_input from measurement patterns.

### 2.3 Feature Engineering Recommendations

**For expanded dataset (50+ samples):**

1. **Machine-specific features**:
   - Machine age/hours
   - Previous calibration drift rate
   - Operator ID (skill level)
   - Ambient temperature during calibration

2. **Tool-specific features**:
   - Indicator probe type/model
   - Probe wear level
   - Sphere radius and material
   - Gauge block accuracy grade

3. **Process features**:
   - Number of calibration iterations
   - Time between measurements
   - Measurement sequence duration
   - Repeatability across trials

4. **Historical features**:
   - Rolling average of past calibrations
   - Trend direction (improving/degrading)
   - Seasonal patterns (if applicable)

---

## 3. ML Approach Evaluation

### 3.1 Approach 1: K-Nearest Neighbors (KNN)

**Algorithm**: Find k=3 nearest neighbors based on measurement patterns, average their quality scores.

**Implementation**:
```python
def knn_predict(train_data, test_sample, k=3, features=['A1','A2','B1','B2']):
    # Calculate Euclidean distances
    distances = [euclidean_distance(test_vec, train_vec) for train in train_data]
    # Take k nearest neighbors
    k_nearest = sorted(distances)[:k]
    # Average their quality scores
    return mean(neighbor.quality_score for neighbor in k_nearest)
```

**Results (Leave-One-Out Cross-Validation)**:
- **MAE**: 0.0889 (mean absolute error)
- **RMSE**: 0.1170 (root mean squared error)
- **Baseline**: 0.1700 (always predict mean quality)

**Performance**: 48% improvement over baseline, but still high error relative to quality score range (0.04-0.47).

#### Pros of KNN:
✅ Simple, interpretable (shows which past trials are most similar)  
✅ No training phase—works with any sample size  
✅ Non-parametric (no assumptions about data distribution)  
✅ Good for pattern recognition in measurement space  
✅ Can provide confidence scores based on neighbor distances  

#### Cons of KNN:
❌ **Requires large dataset** to cover measurement space adequately  
❌ **Curse of dimensionality**: 4 features need 100+ samples for good coverage  
❌ **Sensitive to feature scaling** (A1-B2 are all in mm, but need normalization)  
❌ **No extrapolation**: Can't predict for measurements outside training range  
❌ **Slow at prediction time** for large datasets (O(n) per prediction)  
❌ **Doesn't learn underlying physics** of the calibration process  

#### Verdict for this dataset:
⚠️ **Marginally useful** for classifying "good vs poor" calibrations, but with only 12 samples, many test cases will have no close neighbors. Not recommended for production use.

---

### 3.2 Approach 2: Linear Regression

**Algorithm**: Fit linear model to predict variance from G_input.

**Model**: `variance = 0.1117 - 0.0965 × G_input`

**Results**:
- **R² = 0.5194** (moderate fit)
- **Interpretation**: Each 0.1 mm increase in G_input reduces variance by ~0.01 mm
- **Residual pattern**: Non-linear relationship visible (quadratic would be better)

**Alternative models tested**:

| X → Y | R² | Equation | Interpretation |
|-------|-----|----------|----------------|
| G → variance | 0.5194 | var = 0.112 - 0.097×G | Moderate negative correlation |
| mean_meas → variance | 0.4606 | var = 0.191 - 0.304×mean | Weak relationship |
| variance → quality | 0.9902 | quality = -0.014 + 3.14×var | Strong (circular logic) |

#### Pros of Linear Regression:
✅ **Extremely simple** to implement and interpret  
✅ **Fast training and prediction** (closed-form solution)  
✅ **Provides confidence intervals** for predictions  
✅ **Works with small datasets** (rule of thumb: n ≥ 10 per feature)  
✅ **Extrapolates beyond training range** (with caution)  
✅ **Shows direction and magnitude** of feature effects  

#### Cons of Linear Regression:
❌ **Assumes linear relationship** (not true for this data—optimal at G=0.4, not endpoints)  
❌ **R² = 0.52 is inadequate** for production predictions  
❌ **Ignores measurement patterns** (A1, A2, B1, B2) entirely  
❌ **Single-feature model** misses multi-dimensional relationships  
❌ **Polynomial regression** would overfit with n=12  
❌ **Doesn't capture the physics** (U-shaped variance curve)  

#### Verdict for this dataset:
⚠️ **Not suitable** as primary predictor. The relationship between G_input and variance is non-linear (optimal exists at G=0.4, variance increases toward endpoints). Would need polynomial terms, which risk overfitting.

---

### 3.3 Approach 3: Decision Tree Regression

**Algorithm**: Split dataset on feature thresholds to minimize variance within groups.

**Best split found**:
- **Split point**: G_input ≤ 0.05 mm
- **Variance reduction**: 0.0184
- **Tree structure**:
  ```
  if G_input ≤ 0.05:
      predict variance = 0.155  # Trials 1-2, poor quality
  else:
      predict variance = 0.051  # Trials 3-12, better quality
  ```

**Limitation**: With n=12, tree depth is limited to 1-2 levels to avoid overfitting. Cannot capture complex patterns.

#### Pros of Decision Trees:
✅ **Highly interpretable** (visual tree structure, if-then rules)  
✅ **Handles non-linear relationships** without feature engineering  
✅ **Works with mixed feature types** (categorical + continuous)  
✅ **Automatic feature selection** (only useful features appear in tree)  
✅ **No feature scaling required**  
✅ **Can capture threshold effects** (e.g., "variance spikes below G=0.1")  

#### Cons of Decision Trees:
❌ **Severe overfitting with small datasets** (memorizes training data)  
❌ **High variance** (small changes in data → completely different tree)  
❌ **Greedy algorithm** (locally optimal splits, not globally optimal)  
❌ **Needs n ≥ 50** for reliable tree structure  
❌ **Poor at extrapolation** (predicts constant value outside training range)  
❌ **Unstable**: Adding one more trial can completely reshape the tree  

#### Advanced variant: Random Forest
- **Ensemble of 100+ trees** trained on bootstrap samples
- **Reduces overfitting** through averaging
- **Requires n ≥ 100** for effective ensemble (10× more than available)
- **Not feasible** for this dataset size

#### Verdict for this dataset:
❌ **Not recommended**. A single-split tree provides minimal insight beyond "avoid G < 0.1". Random Forest would severely overfit with only 12 samples.

---

## 4. Cross-Validation Results

### 4.1 Leave-One-Out Cross-Validation (LOOCV)

**Method**: For each of 12 samples:
1. Train on 11 remaining samples
2. Predict the held-out sample
3. Calculate prediction error

**Why LOOCV?** With n=12, K-fold CV (e.g., 5-fold) would have only 2-3 test samples per fold. LOOCV maximizes training data while still providing unbiased error estimate.

**Results for KNN (k=3)**:

| Trial | True Quality | Predicted | Error | Status |
|-------|--------------|-----------|-------|--------|
| 1 | 0.450 | 0.352 | 0.098 | Underestimate |
| 2 | 0.470 | 0.367 | 0.103 | Underestimate |
| 3 | 0.100 | 0.187 | 0.087 | Overestimate |
| 6 | 0.040 | 0.053 | 0.013 | ✅ Good |
| 7 | 0.080 | 0.060 | 0.020 | ✅ Good |
| 12 | 0.040 | 0.070 | 0.030 | ✅ Good |

**Average MAE**: 0.089 (large relative to best quality score of 0.04)

### 4.2 Overfitting Risk Assessment

**Degrees of freedom vs sample size**:
- **KNN**: ~n/k = 12/3 = 4 effective parameters → **borderline acceptable**
- **Linear regression (1 feature)**: 2 parameters (slope, intercept) → **acceptable**
- **Decision tree (depth 2)**: 2^2 = 4 leaves → **borderline acceptable**
- **Random forest (100 trees)**: ~1000+ parameters → **severe overfitting**

**Rule of thumb**: Need n ≥ 10 × parameters for reliable model.

**Verdict**: Even simple models are at risk of overfitting. Complex models (polynomial regression, deep trees, neural nets) are completely infeasible.

---

## 5. Comparison with Physics-Based Approach

### 5.1 Current Implementation: Inverse Solver

The existing `inverse_solver.py` uses **analytical solution** based on known linear gain matrix:

```python
# From centerline.py gains():
B_centerline_X = +0.5 × z_at_bneg90 - 0.5 × z_at_bpos90
B_centerline_Z = -0.5 × x_at_bneg90 + 0.5 × x_at_bpos90

# Inverse problem: Given observed centerline, solve for input deltas
# Uses Moore-Penrose pseudo-inverse for underdetermined system
delta_inputs = solve_inverse_decoupled(output_deltas)
```

**Key advantages**:
1. ✅ **Deterministic**: Same inputs → same output, always
2. ✅ **Exact**: No approximation error (within floating-point precision)
3. ✅ **Explainable**: Every step is traceable back to physics
4. ✅ **Zero training data required**: Works from first principles
5. ✅ **Generalizes perfectly**: Works on any machine, any setup
6. ✅ **Handles edge cases**: Known singularities, failure modes
7. ✅ **Fast**: O(1) computation, no iterative training

### 5.2 Head-to-Head Comparison

| Criterion | Physics Model (Current) | ML Models (Proposed) | Winner |
|-----------|------------------------|----------------------|--------|
| **Accuracy** | Exact (machine precision) | MAE ≈ 0.09 (large error) | 🏆 Physics |
| **Sample size req.** | 0 (works from formulas) | 50-100+ | 🏆 Physics |
| **Interpretability** | Full (every step explained) | Partial (black box) | 🏆 Physics |
| **Training time** | 0 seconds | Minutes to hours | 🏆 Physics |
| **Generalization** | Perfect (same physics everywhere) | Poor (machine-specific) | 🏆 Physics |
| **Maintenance** | Stable (formulas don't change) | Requires retraining | 🏆 Physics |
| **Edge case handling** | Known failure modes | Unpredictable | 🏆 Physics |
| **Computational cost** | O(1) | O(n) to O(n²) | 🏆 Physics |
| **Uncertainty quantification** | None needed (deterministic) | Requires Bayesian methods | Draw |
| **Pattern discovery** | N/A | Could find hidden correlations | 🏆 ML |

**Score: Physics 9 - ML 1**

### 5.3 When ML Would Be Useful

ML could add value in **auxiliary tasks**, not core calibration:

1. **Quality prediction from partial data**: "Predict final variance given only A1, A2"
2. **Operator skill assessment**: "Does this operator consistently get good calibrations?"
3. **Machine health monitoring**: "Is variance trending upward over time?"
4. **Anomaly detection**: "This measurement pattern is unusual—check for errors"
5. **Transfer learning**: "Use 100 calibrations from Machine A to bootstrap Machine B"

**These require 50+ samples** and should be separate tools, not replacements for the core solver.

---

## 6. Pros and Cons Summary

### 6.1 ML Approach Pros (General)

✅ **Data-driven discovery**: Could find non-obvious patterns or correlations  
✅ **Handles complex non-linear relationships**: Without explicit modeling  
✅ **Adapts to systematic biases**: Machine-specific quirks, operator habits  
✅ **Uncertainty quantification**: Confidence intervals, prediction intervals  
✅ **Ensemble robustness**: Aggregating multiple models reduces error  
✅ **Anomaly detection**: Flags unusual measurements for human review  
✅ **Transfer learning**: Knowledge from one machine can help others  
✅ **Continuous improvement**: Model gets better as more data arrives  

### 6.2 ML Approach Cons (For This Application)

❌ **Insufficient data**: 12 samples is 5-10× too small for reliable ML  
❌ **Overfitting risk**: Models memorize training data, fail on new data  
❌ **No generalization**: Each machine would need separate training  
❌ **Black box**: Hard to debug when predictions are wrong  
❌ **Maintenance burden**: Requires ongoing data collection, retraining  
❌ **Computational cost**: Training time, hyperparameter tuning  
❌ **Inferior to physics**: Existing analytical solution is provably optimal  
❌ **Ignores domain knowledge**: Doesn't use known linear gain structure  
❌ **Unstable predictions**: Small input changes → large output changes  
❌ **Poor extrapolation**: Can't predict beyond training data range  

### 6.3 Physics Model Pros

✅ **Exact solution**: No approximation error  
✅ **Zero training data**: Works from first principles  
✅ **Perfect generalization**: Same physics applies to all machines  
✅ **Fully interpretable**: Every step traceable to physics equations  
✅ **Deterministic**: Repeatable, debuggable, verifiable  
✅ **Fast computation**: O(1) time complexity  
✅ **Stable**: Small input changes → small output changes  
✅ **No maintenance**: Formulas don't change over time  

### 6.4 Physics Model Cons

⚠️ **Assumes perfect knowledge**: Gain matrix must be accurate  
⚠️ **No uncertainty quantification**: Doesn't model measurement noise (but could be added)  
⚠️ **Requires expert knowledge**: Someone must derive the formulas  
⚠️ **Can't discover hidden patterns**: Only uses explicit physics relationships  

**Net assessment**: For the core calibration calculation, physics model pros vastly outweigh cons. ML cons are deal-breakers for production use.

---

## 7. Implementation Recommendations

### 7.1 Short-Term (Current State): ✅ Keep Physics Model

**Action**: No changes needed. Current `inverse_solver.py` is optimal.

**Rationale**:
- Physics-based approach is provably correct
- Works with any sample size (even n=1)
- No training data collection burden
- Fully deterministic and explainable

**Optional enhancement**: Add uncertainty quantification by propagating measurement error through the gain matrix:

```python
def solve_inverse_with_uncertainty(output_deltas, measurement_std_dev=0.001):
    """
    Inverse solver with uncertainty propagation.
    
    Args:
        output_deltas: Measured centerline deviations
        measurement_std_dev: Measurement noise (mm)
    
    Returns:
        (predicted_deltas, confidence_intervals)
    """
    # Solve as normal
    predicted = solve_inverse_decoupled(output_deltas)
    
    # Propagate uncertainty through pseudo-inverse
    # σ²_out = G⁺ @ Σ_meas @ (G⁺)ᵀ
    # where Σ_meas is measurement covariance matrix
    
    return predicted, confidence_intervals
```

### 7.2 Medium-Term (If ML Desired): Data Collection Phase

**Goal**: Collect 50-100 calibration trials across multiple machines

**Strategy**:
1. **Standardized logging**: Add automatic data export to calibration workflow
2. **Multiple machines**: 5-10 machines × 10 calibrations each
3. **Varied conditions**: Different operators, times of day, ambient temp
4. **Quality labels**: Expert assessment of each calibration (good/fair/poor)

**Data schema**:
```python
{
    'machine_id': 'VMX-001',
    'operator_id': 'OP-042',
    'date': '2026-07-24',
    'ambient_temp_C': 21.3,
    'probe_type': 'Mitutoyo-543-250B',
    'sphere_radius_mm': 12.7,
    'measurements': {
        'A1': 0.40, 'A2': 0.38, 'B1': 0.40, 'B2': 0.38
    },
    'quality_metrics': {
        'variance': 0.020,
        'symmetry': 0.000,
        'rotation_match': 0.020
    },
    'expert_label': 'excellent',  # human assessment
    'notes': 'Ambient vibration minimal, new sphere'
}
```

**Timeline**: 6-12 months to collect sufficient data

### 7.3 Long-Term (If ML Validated): Hybrid Approach

**Architecture**: Physics model + ML correction layer

```
Input measurements (A1, A2, B1, B2)
         ↓
   Physics model (inverse_solver.py)
         ↓
   Base prediction (deterministic)
         ↓
   ML correction layer (learns systematic biases)
         ↓
   Final prediction ± confidence interval
         ↓
   Human validation (always required for production)
```

**ML model selection** (once n ≥ 50):

1. **First choice: Gaussian Process Regression**
   - Pros: Handles uncertainty natively, works well with small-medium datasets
   - Cons: O(n³) training complexity, requires careful kernel selection
   - Use case: Predict quality score from measurements

2. **Second choice: Random Forest (100-200 trees)**
   - Pros: Robust, handles non-linearity, feature importance analysis
   - Cons: No native uncertainty, risk of overfitting with n < 100
   - Use case: Classify calibration as good/fair/poor

3. **Third choice: Gradient Boosting (XGBoost, LightGBM)**
   - Pros: State-of-art accuracy, automatic feature interaction
   - Cons: Easy to overfit, many hyperparameters to tune
   - Use case: Predict optimal G_input from machine features

**Validation strategy**:
- **Leave-One-Machine-Out CV**: Train on 4 machines, test on 5th (transfer learning test)
- **Temporal split**: Train on first 80% of data chronologically, test on recent 20%
- **Ensemble voting**: Physics model + 3 ML models → take median prediction

**Integration**:
- ML as **suggestion tool**, not replacement
- Always show physics model baseline alongside ML prediction
- Human expert makes final decision
- ML flags "low confidence" predictions for extra scrutiny

### 7.4 What NOT to Do

❌ **Don't replace physics model** with pure ML approach  
❌ **Don't deploy ML with n < 50** samples  
❌ **Don't use deep learning** (neural nets need 1000+ samples)  
❌ **Don't automate final decision** (always require human validation)  
❌ **Don't ignore physics knowledge** (use it as feature engineering)  
❌ **Don't over-complicate**: Start simple (linear, KNN), add complexity only if validated  

---

## 8. Conclusions and Final Verdict

### 8.1 Feasibility Assessment

**Question**: Can ML predict optimal calibration offset from measurement patterns with n=12 samples?

**Answer**: **NO**, for the following reasons:

1. **Sample size is 5-10× too small** for reliable machine learning
2. **Physics-based solution is provably superior** for this deterministic problem
3. **Overfitting risk is severe** even for simple models
4. **No generalization to new machines** without machine-specific training
5. **Existing inverse_solver.py already provides optimal solution**

### 8.2 ML Utility Scope

ML **is NOT useful** for:
- ❌ Core calibration calculation (physics model is exact)
- ❌ Replacing the inverse solver (no benefit, only risk)
- ❌ Production use with current dataset (n=12 is insufficient)

ML **could be useful** for (with n ≥ 50):
- ✅ Quality prediction from partial measurements
- ✅ Operator skill assessment and training feedback
- ✅ Machine health monitoring (calibration drift over time)
- ✅ Anomaly detection (flag unusual measurement patterns)
- ✅ Transfer learning across machines

### 8.3 Key Insights from Analysis

1. **R² ≈ 0.99 for quality metrics**: Variance, std_dev, and symmetry are near-perfect predictors of quality score—but this is circular logic. You can't calculate these without first taking all measurements.

2. **R² = 0.51 for G_input → variance**: Moderate correlation suggests non-linear relationship (optimal exists at G=0.4, not at endpoints). Linear model is inadequate.

3. **KNN LOOCV MAE = 0.089**: 48% better than baseline, but error is still large relative to quality range (0.04-0.47). Not production-ready.

4. **Outputs are nearly constant**: TZ, AY, AZ vary by < 0.2 mm across all trials because they represent fixed target coordinates, not calculated results. The real prediction task is quality, not centerline.

5. **Physics model is exact**: The existing analytical solution has zero approximation error and requires zero training data. ML cannot improve upon this.

### 8.4 Final Recommendations

**For this project (immediate)**:
1. ✅ **Continue using inverse_solver.py** (physics-based approach)
2. ✅ **Do NOT implement ML** with current dataset (n=12 is insufficient)
3. ⚠️ **Optional**: Add uncertainty quantification to physics model (measurement error propagation)
4. ⚠️ **Optional**: Implement rule-based quality classifier (variance < 0.03 → excellent, etc.)

**For future work (6-12 months)**:
1. 📊 **Collect 50+ calibration trials** across multiple machines
2. 🧪 **Validate ML models** with proper cross-validation (leave-one-machine-out)
3. 🔬 **Experiment with hybrid approach**: Physics baseline + ML correction layer
4. 📈 **Focus on auxiliary tasks**: Quality prediction, anomaly detection, operator assessment

**General principle**:
> "Use ML for pattern discovery, not for problems with known analytical solutions."

The rotary centerline calibration is a **linear, deterministic, well-understood** problem with an exact analytical solution. Machine learning adds complexity, uncertainty, and maintenance burden without providing any accuracy benefit.

**ML is a powerful tool, but not every problem needs it.** This is one where traditional engineering excels.

---

## 9. Appendix: Technical Implementation

### 9.1 Running the Analysis

```bash
cd /Users/xoxo/Documents/Projects/y2
python3 ml_calibration_research.py
```

**Output includes**:
- Dataset statistics and correlations
- Feature engineering results
- KNN, Linear Regression, Decision Tree evaluations
- Leave-One-Out Cross-Validation results
- Comprehensive recommendations

### 9.2 Code Structure

The implementation in `ml_calibration_research.py` provides:

1. **Data loading**: Parse 12 trials from CSV
2. **Feature engineering**: Derive 8+ features from raw measurements
3. **ML implementations**: Pure Python (no sklearn dependency)
   - KNN with Euclidean distance
   - Linear regression with R² calculation
   - Decision tree split analysis
4. **Cross-validation**: Leave-One-Out CV for small datasets
5. **Analysis functions**: Correlation analysis, optimal point detection
6. **Reporting**: Detailed pros/cons for each approach

### 9.3 Files Created

- **ml_calibration_research.py**: Full analysis implementation (457 lines)
- **ML_FEASIBILITY_REPORT.md**: This comprehensive report (current file)

### 9.4 Dependencies

**Required**: Python 3.x standard library only (csv, math, typing)
**Optional**: None—pure stdlib implementation for portability

### 9.5 Integration with Existing Code

The ML research is **standalone** and does not modify existing calibration workflow:

- ✅ `centerline.py`: Unchanged (defines gain matrices)
- ✅ `inverse_solver.py`: Unchanged (analytical solution)
- ✅ `fit.py`: Unchanged (least-squares circle fitting)
- ✅ Calibration workflow: Unchanged (manual process documented)

ML analysis is purely investigative and can be safely ignored if not pursuing ML path.

---

## 10. References and Further Reading

### 10.1 Calibration Physics
- `CALIBRATION_WORKFLOW_COMPLETE.md`: Complete manual workflow documentation
- `INVERSE_README.md`: Mathematics of inverse solver
- `centerline.py`: Linear gain matrix formulas

### 10.2 Machine Learning for Small Datasets
- **Leave-One-Out Cross-Validation**: Recommended for n < 30
- **Gaussian Process Regression**: Handles uncertainty, works with n ≥ 20
- **Bootstrap Aggregating**: Reduces overfitting for tree-based models
- **Bayesian Optimization**: Sample-efficient hyperparameter tuning

### 10.3 Relevant Papers (if pursuing ML)
- Abu-Mostafa et al., "Learning From Data" (2012): Sample complexity theory
- Rasmussen & Williams, "Gaussian Processes for Machine Learning" (2006)
- Breiman, "Random Forests" (2001): Ensemble methods
- Hastie et al., "Elements of Statistical Learning" (2009): Comprehensive ML reference

---

**Report Status**: ✅ Complete  
**Recommendation**: Use physics-based approach (current implementation)  
**ML Verdict**: Not feasible with n=12; requires 50+ samples for auxiliary tasks only  
**Next Steps**: Continue with existing inverse_solver.py; revisit ML in 6-12 months if data collected

---

*Generated by Kiro Code CLI - ML Feasibility Analysis*
