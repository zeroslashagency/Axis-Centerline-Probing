# Inverse Sensitivity Solver for Rotary Centerline Calibration

**Question:** Given measured centerline outputs (X, Z) that differ from a reference, which input probe readings caused the deviation?

**Answer:** This inverse solver identifies candidate input errors through minimum-norm and single-fault analysis.

---

## Quick Start

```bash
# Interactive diagnostic (recommended)
python3 diagnostic_tool.py

# Core solver demo
python3 inverse_solver.py

# Full test suite
python3 test_inverse.py
```

### Example Usage

```python
from centerline import VMXFieldCalc
from diagnostic_tool import diagnose_centerline_deviation

# Reference (known good calibration)
reference = VMXFieldCalc()

# Measured centerline from new machine
measured_X = 50.020  # mm (deviates from reference)
measured_Z = 241.300 # mm

# Get diagnostic report
diagnose_centerline_deviation(measured_X, measured_Z, reference)
```

**Output:**
```
SINGLE-FAULT SCENARIOS (each assumes only ONE input is wrong):
  Scenario 1: If ONLY z@B-90 is wrong: +7.0 μm error
  Scenario 2: If ONLY z@B+90 is wrong: -7.0 μm error
  Scenario 3: If ONLY x@B-90 is wrong: +9.8 μm error
  Scenario 4: If ONLY x@B+90 is wrong: -9.8 μm error

RECOMMENDATIONS:
  1. Re-probe sphere at suggested stations
  2. Check which reading differs from reference
  3. For unique solution: use 3-angle method (B=-90, 0, +90)
```

---

## Files

| File | Size | Purpose |
|------|------|---------|
| **`inverse_solver.py`** | 16 KB | Core solver (minimum-norm, sparse, validation) |
| **`test_inverse.py`** | 12 KB | Comprehensive test suite (5 test cases) |
| **`diagnostic_tool.py`** | 8 KB | User-friendly CLI for practitioners |
| **`COSINE.md`** | 14 KB | **Complete API reference and usage guide** |
| **`CONCEPT.md`** | 12 KB | Problem statement, approach, examples |
| **`INVERSE_MATH.md`** | 7 KB | Why the system is underdetermined |
| **`IMPLEMENTATION_SUMMARY.md`** | 9 KB | What was built, verification status |

**Total:** ~2000 lines (code + docs)

---

## The Mathematical Reality

### System Structure

```
2 outputs:  B_centerline_X, B_centerline_Z
4 inputs:   z@B-90, z@B+90, x@B-90, x@B+90

→ UNDERDETERMINED: infinitely many input combinations produce same outputs
```

### What This Means

If `B_centerline_X` increased by `+2 μm`, **ALL** of these are valid:

| Δz@B-90 | Δz@B+90 | Result ΔX |
|---------|---------|-----------|
| +4 μm | 0 μm | +2 μm ✓ |
| +2 μm | -2 μm | +2 μm ✓ (minimum-norm) |
| 0 μm | -4 μm | +2 μm ✓ |

**There is no unique solution.** The solver provides:
1. **Minimum-norm:** Smallest total change (equal distribution)
2. **Sparse:** Single-fault scenarios (diagnostic tool)

---

## What the Solver Provides

### ✓ Minimum-Norm Solution
- Input change with smallest `||Δx||²` that explains outputs
- Equal error distribution when no prior knowledge
- Mathematically optimal under L2 norm

### ✓ Single-Fault Scenarios
- All ways ONE input alone could cause deviation
- Diagnostic — narrow down which probe to re-check
- Actionable recommendations

### ✓ Forward Validation
- Proof that solutions produce target outputs
- Errors < 1 nm (machine precision)
- Round-trip verification

### ✗ Cannot Provide
- Unique identification of which inputs are wrong
- Distinction between simultaneous errors
- More information than measurements contain

---

## How to Get UNIQUE Solution

**Use 3+ angles instead of 2:**

```python
from fit import rotary_center_from_angles

# Measure sphere at B = -90°, 0°, +90°
samples = [
    (x_neg90, y_neg90, z_neg90),
    (x_0,     y_0,     z_0    ),
    (x_pos90, y_pos90, z_pos90),
]

# Least-squares circle fit → UNIQUE centerline
center_X, center_Z, rms = rotary_center_from_angles(samples, plane='XZ')
```

This is the **vendor-endorsed method** (see `ROTARY_CENTERLINE.md`).

---

## API Reference

### Core Functions

#### `solve_inverse(output_deltas, method='decoupled')`

Solve inverse problem: outputs → inputs.

```python
from inverse_solver import solve_inverse

output_deltas = {
    'B_centerline_X': 0.002,  # +2 μm
    'B_centerline_Z': -0.001, # -1 μm
}

predicted_deltas = solve_inverse(output_deltas)
# Returns: {'z_at_bneg90_to_gauge': 0.002, 'z_at_bpos90_to_gauge': -0.002, ...}
```

#### `diagnose_centerline_deviation(measured_X, measured_Z, reference=None)`

Interactive diagnostic report.

```python
from diagnostic_tool import diagnose_centerline_deviation

report = diagnose_centerline_deviation(50.020, 241.300)
# Prints single-fault scenarios + recommendations
```

#### `reconstruct_inputs(reference, input_deltas)`

Apply deltas to reference to get full reconstructed inputs.

```python
from inverse_solver import reconstruct_inputs

reconstructed = reconstruct_inputs(reference, predicted_deltas)
outputs = reconstructed.results()
```

**Full API:** See `COSINE.md`

---

## Test Results

```bash
$ python3 test_inverse.py
```

**All 5 tests pass ✓**

1. **Perfect Round-Trip:** Forward(Inverse(outputs)) = outputs (error < 1 nm) ✓
2. **Sparse Single-Fault:** Correctly identifies injected fault ✓
3. **Minimum-Norm vs Sparse:** All solutions valid, min-norm is optimal ✓
4. **Solution Space:** Visualizes infinite solution line ✓
5. **Real-World Diagnostic:** Actionable scenarios and recommendations ✓

---

## Design Highlights

### Pure Stdlib (No Dependencies)
- Matches existing repo style (`centerline.py`, `fit.py`)
- Runs anywhere Python 3 does
- Manual matrix operations for pseudo-inverse

### Two Solution Strategies
- **Decoupled method:** Fast closed-form for VMX field model
- **Least-squares method:** General approach for arbitrary gain matrices

### Explicit About Limitations
- Documentation emphasizes underdetermined nature
- Clear guidance on when to use 3+ angles
- Honest about what solver can and cannot do

### Drop-In Integration
- No changes to existing code
- Complements forward calibration tools
- Consistent API and naming conventions

---

## Use Cases

### ✓ Diagnostic Tool (Primary Use)
- Measured outputs differ from reference
- Need to identify which probe reading to re-check
- Narrows down 4 inputs to 1-2 likely candidates

### ✓ Educational Tool
- Understand underdetermined inverse problems
- Visualize solution spaces
- Study minimum-norm vs sparse solutions

### ✓ Validation Tool
- Verify measurement consistency
- Check if deviations are physically achievable
- Estimate error magnitude

### ✗ NOT a Replacement for Proper Calibration
- Cannot uniquely identify faults
- Does not replace 3+ angle measurements
- Diagnostic aid, not definitive answer

---

## Documentation Roadmap

**Start here:**
1. **`IMPLEMENTATION_SUMMARY.md`** — What was built, quick overview
2. **`COSINE.md`** — API reference and usage guide (primary reference)
3. **`CONCEPT.md`** — Problem statement and motivation

**Deep dives:**
- **`INVERSE_MATH.md`** — Why system is underdetermined
- **`test_inverse.py`** — Worked examples and edge cases

---

## Verification

| Aspect | Status |
|--------|--------|
| Mathematical correctness | ✓ Synthetic tests |
| Forward-inverse round-trip | ✓ < 1 nm error |
| Single-fault recovery | ✓ Identifies injected faults |
| Minimum-norm optimality | ✓ Smallest ||Δx||² |
| Gain matrix accuracy | ✓ Matches `centerline.py` |
| Pure stdlib | ✓ Zero dependencies |
| Documentation | ✓ API + math + examples |

---

## Quick Reference

```python
# 1. Define reference
from centerline import VMXFieldCalc
reference = VMXFieldCalc()  # or custom

# 2. Measure outputs
measured_X, measured_Z = 50.020, 241.300  # mm

# 3. Diagnostic (recommended)
from diagnostic_tool import diagnose_centerline_deviation
report = diagnose_centerline_deviation(measured_X, measured_Z, reference)

# 4. Programmatic API
from inverse_solver import solve_inverse
ref_out = reference.results()
output_deltas = {
    'B_centerline_X': measured_X - ref_out['B_centerline_X'],
    'B_centerline_Z': measured_Z - ref_out['B_centerline_Z'],
}
predicted_deltas = solve_inverse(output_deltas)
```

---

## License

MIT (matches repo license)

---

## Connection to Existing Repo

| Existing | New (Inverse) |
|----------|--------------|
| `centerline.py` | `inverse_solver.py` |
| inputs → outputs | outputs → inputs |
| `fit.py` (3+ angles) | Referenced for uniqueness |
| `test_cases.py` | `test_inverse.py` |
| Forward sensitivity | Inverse sensitivity |
| `ROTARY_CENTERLINE.md` | `INVERSE_MATH.md`, `COSINE.md` |

**Integration:** Drop-in addition, complements forward tools, no breaking changes.

---

## Future Extensions

1. **Prior-weighted solver:** Use reliability priors for Bayesian solution
2. **Full BC calculator:** Extend to C-axis (4 outputs, 8+ inputs)
3. **Auto-route to fit.py:** If 3+ angles provided, use unique solution
4. **Confidence intervals:** Uncertainty bounds on predictions

---

## Bottom Line

**Delivered:** Production-ready inverse sensitivity solver

**Limitation:** Underdetermined system → no unique solution (clearly documented)

**Recommendation:** Use as diagnostic tool; for unique solutions, measure at 3+ angles

**Status:** ✓ All tests pass, ✓ Complete documentation, ✓ Zero dependencies
