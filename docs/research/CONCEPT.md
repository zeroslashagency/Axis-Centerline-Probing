# Inverse Calibration Problem — Concept & Goal

## Problem Statement

**Given:** Measured sphere center positions (x, y, z) with micro-perturbations
**Find:** The original/true input values that would produce these perturbed measurements

This is the **inverse sensitivity problem** — instead of predicting output changes from input changes (forward sensitivity), we solve for the input changes that explain observed output differences.

---

## Motivation

### Current State (Forward Problem)
The existing `centerline.py` solves the **forward problem**:
```
Input: z_at_bneg90, z_at_bpos90, x_at_bneg90, x_at_bpos90, ...
  ↓ (difference-and-halve OR least-squares fit)
Output: B_centerline_X, B_centerline_Z
```

It also provides **forward sensitivity** (gains):
```python
gains = VMXFieldCalc.gains()
# {'B_centerline_X': {'z_at_bneg90_to_gauge': +0.5, ...}}
```

Meaning: if you perturb `z_at_bneg90_to_gauge` by +1 μm, then `B_centerline_X` changes by +0.5 μm.

### The Inverse Problem (What You Want)
Given **differentiated/perturbed measurements**, predict what the **original ideal inputs** were:

```
Input: perturbed measurements (x', y', z') at each angle
       + reference sample (known good calibration)
  ↓ (inverse sensitivity solver)
Output: reconstructed original inputs (x₀, y₀, z₀)
        + prediction confidence / residual error
```

**Real-world scenario:**
- Machine operator probes a sphere and gets measurements that are slightly off
- The algorithm compares against a reference sample (gold-standard calibration)
- It reverse-engineers what the "true" measurement should have been
- It identifies which input (which probe reading) is causing the deviation

---

## Mathematical Framework

### Forward Model (Current)
```
output = f(input₁, input₂, ..., inputₙ)
```

For `B_centerline_X`:
```
B_centerline_X = (z_at_bneg90 - gauge_neg - (z_at_bpos90 - gauge_pos)) / 2
               = (z_at_bneg90 - z_at_bpos90 - gauge_neg + gauge_pos) / 2
```

### Forward Sensitivity (Current)
```
Δoutput = Σᵢ (∂f/∂inputᵢ) × Δinputᵢ

For linear models:  gain_i = ∂f/∂inputᵢ  (constant)
```

### Inverse Problem (Target)
Given observed output `y_measured` and reference output `y_reference`:
```
Δy = y_measured - y_reference

Solve for Δinputs:
  Δy = G × Δx
  where G is the gain/Jacobian matrix
  
  Δx = G⁻¹ × Δy
```

**Challenges:**
1. **Underdetermined system:** If you have 2 outputs (B_centerline_X, B_centerline_Z) but 6+ inputs, there are infinite solutions
2. **Measurement noise:** Real probe readings have noise; need regularization
3. **Physical constraints:** Some input combinations are impossible (e.g., negative sphere radius)

---

## Solution Approach

### Phase 1: Reference Sample Setup
Create a **gold-standard reference** measurement set:
```python
reference = {
    'inputs': {
        'z_at_bneg90_to_gauge': -482.27,
        'z_at_bpos90_to_gauge': -582.303,
        'x_at_bneg90_to_sphere': 188.124,
        'x_at_bpos90_to_sphere': 1045.56,
        # ... all calibration inputs
    },
    'outputs': {
        'B_centerline_X': 50.0165,
        'B_centerline_Z': 241.30492,
    }
}
```

### Phase 2: Differentiated Input Generation
Add controlled micro-perturbations to test the inverse solver:
```python
def generate_perturbed_measurements(reference, perturbations):
    """
    perturbations: dict of {input_name: delta_microns}
    Returns: perturbed outputs using forward model
    """
    perturbed_inputs = {
        k: v + perturbations.get(k, 0.0) * 1e-3  # convert μm to mm
        for k, v in reference['inputs'].items()
    }
    calc = VMXFieldCalc(**perturbed_inputs)
    return calc.results()
```

### Phase 3: Inverse Solver (Core Algorithm)

#### Method A: Pseudo-Inverse (Least-Squares)
For overdetermined/square systems (# outputs ≥ # unknown inputs):
```python
import numpy as np  # or pure-stdlib equivalent

def solve_inverse_linear(gains_matrix, output_delta):
    """
    gains_matrix G: shape (n_outputs, n_inputs)
    output_delta Δy: shape (n_outputs,)
    
    Solve: G @ Δx = Δy
    Returns: Δx = pinv(G) @ Δy
    """
    G_pinv = np.linalg.pinv(gains_matrix)  # Moore-Penrose pseudo-inverse
    delta_inputs = G_pinv @ output_delta
    return delta_inputs
```

#### Method B: Regularized Least-Squares (Tikhonov)
For underdetermined systems (more inputs than outputs):
```python
def solve_inverse_regularized(G, delta_y, lambda_reg=1e-6):
    """
    Minimize: ||G @ Δx - Δy||² + λ||Δx||²
    
    Solution: Δx = (G^T G + λI)⁻¹ G^T Δy
    """
    n = G.shape[1]
    GtG = G.T @ G
    Gty = G.T @ delta_y
    regularized = GtG + lambda_reg * np.eye(n)
    delta_x = np.linalg.solve(regularized, Gty)
    return delta_x
```

#### Method C: Constrained Optimization (Physical Bounds)
```python
from scipy.optimize import minimize

def solve_inverse_constrained(G, delta_y, bounds):
    """
    Find Δx that minimizes ||G @ Δx - Δy||²
    subject to physical constraints on Δx
    """
    def objective(delta_x):
        residual = G @ delta_x - delta_y
        return np.sum(residual ** 2)
    
    result = minimize(objective, x0=np.zeros(G.shape[1]), 
                     bounds=bounds, method='L-BFGS-B')
    return result.x
```

### Phase 4: Validation & Metrics
```python
def validate_reconstruction(predicted_inputs, true_inputs, tolerance_um=1.0):
    """
    Compare predicted vs true inputs
    Returns: dict of per-input errors and success flag
    """
    errors = {}
    max_error_um = 0.0
    
    for key in true_inputs:
        true_val = true_inputs[key]
        pred_val = predicted_inputs[key]
        error_mm = abs(pred_val - true_val)
        error_um = error_mm * 1000.0
        errors[key] = error_um
        max_error_um = max(max_error_um, error_um)
    
    success = max_error_um <= tolerance_um
    return {
        'errors_um': errors,
        'max_error_um': max_error_um,
        'success': success,
        'tolerance_um': tolerance_um,
    }
```

---

## Example Workflow

### Step 1: Setup Reference
```python
from centerline import VMXFieldCalc

# Known good calibration
reference_calc = VMXFieldCalc()  # uses default values
reference_outputs = reference_calc.results()
```

### Step 2: Create Perturbed Measurements
```python
# Simulate measurement errors
perturbations = {
    'z_at_bneg90_to_gauge': +2.0,   # +2 μm error
    'x_at_bpos90_to_sphere': -1.5,  # -1.5 μm error
}

# Forward model with errors
perturbed_calc = VMXFieldCalc(
    z_at_bneg90_to_gauge=-482.27 + 2.0e-3,  # add 2 μm
    x_at_bpos90_to_sphere=1045.56 - 1.5e-3, # subtract 1.5 μm
    # ... other inputs unchanged
)
perturbed_outputs = perturbed_calc.results()
```

### Step 3: Solve Inverse Problem
```python
# Calculate output deltas
delta_outputs = {
    'B_centerline_X': perturbed_outputs['B_centerline_X'] - reference_outputs['B_centerline_X'],
    'B_centerline_Z': perturbed_outputs['B_centerline_Z'] - reference_outputs['B_centerline_Z'],
}

# Build gain matrix from VMXFieldCalc.gains()
gains = VMXFieldCalc.gains()
# ... (convert to matrix form)

# Solve for input deltas
predicted_deltas = solve_inverse(gains_matrix, delta_outputs)

# Reconstruct original inputs
predicted_inputs = {
    k: reference_calc.__dict__[k] + predicted_deltas[k]
    for k in predicted_deltas
}
```

### Step 4: Validate
```python
true_inputs = reference_calc.__dict__
validation = validate_reconstruction(predicted_inputs, true_inputs, tolerance_um=0.1)

if validation['success']:
    print("✓ Successfully reconstructed original inputs within tolerance")
else:
    print(f"✗ Max error: {validation['max_error_um']:.3f} μm")
```

---

## Key Questions to Resolve

1. **Which inputs to solve for?**
   - All field measurements? (6 inputs: z@-90, z@+90, gauge blocks, x@-90, x@+90)
   - Include calibration block? (sphere radius, tool lengths)
   - Subset selection based on sensitivity?

2. **What is the reference sample?**
   - A single known-good measurement set?
   - Statistical distribution from multiple calibrations?
   - Manufacturer's nominal values?

3. **Overdetermined or underdetermined?**
   - 2 outputs (B_centerline_X, B_centerline_Z) vs N inputs
   - If N > 2: need regularization or constraint
   - If N = 2: unique solution (if gains are independent)
   - If N < 2: overdetermined (least-squares)

4. **Noise handling:**
   - Measurement noise in the perturbed data
   - Regularization parameter tuning
   - Confidence intervals on predictions

5. **Physical validation:**
   - Are predicted inputs physically plausible?
   - Bounds checking (e.g., sphere radius > 0)
   - Consistency checks (e.g., gauge block heights match)

---

## Deliverable Structure

```
inverse_solver.py          # Core inverse problem solver
  - build_gain_matrix()    # Convert .gains() dict to numpy/list matrix
  - solve_inverse_linear() # Pseudo-inverse solver
  - solve_inverse_regularized()  # Tikhonov regularization
  - solve_inverse_constrained()  # With physical bounds

test_inverse.py            # Validation suite
  - test_perfect_recovery()      # Noise-free round-trip
  - test_noisy_measurements()    # Realistic probe noise
  - test_single_input_error()    # Isolate one bad reading
  - test_multiple_input_errors() # Combined errors

inverse_cases.py           # Worked examples
  - Example 1: Single probe reading off by 2 μm
  - Example 2: Gauge block height mismeasured
  - Example 3: Sphere radius calibration error
  - Example 4: Combined X and Z errors

INVERSE_SOLVER.md          # Documentation (this file)
```

---

## Implementation Notes

### Pure Stdlib vs Numpy
- **Current repo is pure stdlib** (no numpy)
- **Inverse solver needs linear algebra:**
  - Option A: Add numpy dependency (clean, fast)
  - Option B: Implement pseudo-inverse in pure Python (matches repo style)
  - Option C: Hybrid — optional numpy import with stdlib fallback

### Gain Matrix Construction
```python
def build_gain_matrix_for_B_centerline():
    """
    Construct gain matrix G where:
      [ΔB_centerline_X]   [g11 g12 g13 g14]   [Δz_bneg90]
      [ΔB_centerline_Z] = [g21 g22 g23 g24] × [Δz_bpos90]
                                              [Δx_bneg90]
                                              [Δx_bpos90]
    """
    gains = VMXFieldCalc.gains()
    
    # Row 1: B_centerline_X sensitivities
    row1 = [
        gains['B_centerline_X']['z_at_bneg90_to_gauge'],  # +0.5
        gains['B_centerline_X']['z_at_bpos90_to_gauge'],  # -0.5
        0.0,  # x_at_bneg90 doesn't affect B_centerline_X
        0.0,  # x_at_bpos90 doesn't affect B_centerline_X
    ]
    
    # Row 2: B_centerline_Z sensitivities
    row2 = [
        0.0,  # z_at_bneg90 doesn't affect B_centerline_Z
        0.0,  # z_at_bpos90 doesn't affect B_centerline_Z
        gains['B_centerline_Z']['x_at_bneg90_to_sphere'],  # -0.5
        gains['B_centerline_Z']['x_at_bpos90_to_sphere'],  # +0.5
    ]
    
    return [row1, row2]
```

**Key insight:** B_centerline_X and B_centerline_Z are **decoupled** in the simplified model:
- X depends only on Z-measurements
- Z depends only on X-measurements

This means the 4×2 system splits into two independent 2×1 problems — **trivial to solve!**

---

## Next Steps

1. **Confirm understanding** with Jack
2. **Choose scope:** full inputs or subset?
3. **Choose solver:** numpy or pure stdlib?
4. **Implement** inverse solver with validation
5. **Document** with worked examples matching `test_cases.py` style

---

## Example Output (Target)

```
=== Inverse Solver — Example 1 ===
Reference outputs:
  B_centerline_X = 50.0165 mm
  B_centerline_Z = 241.30492 mm

Measured (perturbed) outputs:
  B_centerline_X = 50.0175 mm  (+10 μm error)
  B_centerline_Z = 241.30392 mm  (-10 μm error)

Solving for input errors...
Predicted input deltas:
  z_at_bneg90_to_gauge: +0.020 mm  (+20.0 μm)
  z_at_bpos90_to_gauge: +0.000 mm  (±0.0 μm)
  x_at_bneg90_to_sphere: +0.000 mm  (±0.0 μm)
  x_at_bpos90_to_sphere: -0.020 mm  (-20.0 μm)

Validation:
  Forward check: reconstructed outputs match measured outputs to 1e-14 mm ✓
  Known truth: predicted deltas match injected errors to 0.01 μm ✓
```
