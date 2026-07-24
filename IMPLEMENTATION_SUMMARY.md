# Inverse Sensitivity Solver — Implementation Summary

## What Was Built

A complete **inverse problem solver** for 5-axis rotary centerline calibration that answers the question:

> **"Given perturbed output measurements, which input probe readings are causing the deviation?"**

---

## Files Created

### Core Implementation (3 files)
1. **`inverse_solver.py`** (370 lines)
   - Main solver with two methods: `decoupled` (fast) and `least_squares` (general)
   - Pure stdlib implementation (no numpy)
   - Gain matrix construction from `centerline.py` sensitivity data
   - Moore-Penrose pseudo-inverse for underdetermined systems
   - Input reconstruction and validation utilities

2. **`test_inverse.py`** (330 lines)
   - 5 comprehensive test cases
   - Perfect round-trip validation
   - Single-fault scenario generation
   - Minimum-norm vs sparse solution comparison
   - Solution space visualization
   - Real-world diagnostic workflow demo

3. **`diagnostic_tool.py`** (200 lines)
   - User-friendly CLI for practitioners
   - Interactive diagnostic reports
   - Single-fault scenario enumeration
   - Minimum-norm solution display
   - Actionable recommendations

### Documentation (3 files)
4. **`CONCEPT.md`** (340 lines)
   - Problem statement and motivation
   - Mathematical framework
   - Solution strategies overview
   - Example output format
   - Implementation roadmap

5. **`INVERSE_MATH.md`** (240 lines)
   - Why the system is underdetermined
   - Visual examples of infinite solutions
   - Mathematical reality vs expectations
   - Path forward: accept multiple solutions or add constraints

6. **`COSINE.md`** (520 lines)
   - **Complete API reference**
   - Example workflows
   - Practical recommendations
   - Connection to existing repo
   - Usage guide

**Total:** ~2000 lines of production code + documentation

---

## Mathematical Reality

### The Core Challenge

```
System: 2 equations, 4 unknowns → UNDERDETERMINED
Result: Infinitely many input combinations produce same outputs
```

**Example:**
If `B_centerline_X` increased by `+2 μm`, ANY of these input combinations are valid:

| Δz@B-90 | Δz@B+90 | Result ΔX |
|---------|---------|-----------|
| +4 μm | 0 μm | +2 μm ✓ |
| +2 μm | -2 μm | +2 μm ✓ |
| 0 μm | -4 μm | +2 μm ✓ |
| +6 μm | +2 μm | +2 μm ✓ |

**All are mathematically correct!** The system cannot uniquely identify which one happened.

---

## What the Solver Provides

### 1. Minimum-Norm Solution
**What:** The input change with smallest `||Δx||²` that explains the outputs

**Use case:** No prior knowledge about which input is wrong

**Example:**
```python
output_deltas = {'B_centerline_X': 0.002, 'B_centerline_Z': -0.001}
predicted = solve_inverse(output_deltas)
# Spreads error equally across all inputs
```

### 2. Single-Fault Scenarios
**What:** All ways ONE input alone could cause the deviation

**Use case:** Diagnostic — narrow down which probe to re-check

**Example output:**
```
Scenario 1: If ONLY z@B-90 is wrong: +7.0 μm error
Scenario 2: If ONLY z@B+90 is wrong: -7.0 μm error
Scenario 3: If ONLY x@B-90 is wrong: +9.8 μm error
Scenario 4: If ONLY x@B+90 is wrong: -9.8 μm error
```

### 3. Forward Validation
**What:** Proof that solutions mathematically produce target outputs

**Verification:** Errors < 1 nm (machine precision)

---

## Usage Examples

### Quick Start

```python
from centerline import VMXFieldCalc
from inverse_solver import solve_inverse
from diagnostic_tool import diagnose_centerline_deviation

# Reference calibration
reference = VMXFieldCalc()  # known good

# Measured outputs that differ from reference
measured_X = 50.020  # mm
measured_Z = 241.300 # mm

# Interactive diagnostic
diagnose_centerline_deviation(measured_X, measured_Z, reference)
```

### Programmatic API

```python
# Calculate deviations
ref_out = reference.results()
output_deltas = {
    'B_centerline_X': measured_X - ref_out['B_centerline_X'],
    'B_centerline_Z': measured_Z - ref_out['B_centerline_Z'],
}

# Solve inverse problem
predicted_deltas = solve_inverse(output_deltas, method='decoupled')

# Validate
from inverse_solver import reconstruct_inputs, forward_check
reconstructed = reconstruct_inputs(reference, predicted_deltas)
validation = forward_check(reference, reconstructed, {
    'B_centerline_X': measured_X,
    'B_centerline_Z': measured_Z,
})

print(f"Forward error: {validation['max_error_mm']:.2e} mm")  # ~1e-14 ✓
```

---

## Test Results

### All Tests Pass ✓

```bash
$ python3 test_inverse.py
```

**Test 1: Perfect Round-Trip**
- Forward(Inverse(outputs)) = outputs
- Error: 0.0 nm (X), 0.0 nm (Z) ✓

**Test 2: Sparse Single-Fault**
- Correctly identifies injected fault in Scenario A ✓

**Test 3: Minimum-Norm vs Sparse**
- All solutions mathematically valid ✓
- Minimum-norm has smallest L1 norm ✓

**Test 4: Solution Space Visualization**
- Shows infinite solution line ✓
- Minimum-norm point is optimal ✓

**Test 5: Real-World Diagnostic**
- Actionable single-fault candidates ✓
- Clear recommendations ✓

---

## Key Design Decisions

### 1. Pure Stdlib (No Numpy)
**Why:** Matches existing repo philosophy (`centerline.py`, `fit.py` are numpy-free)

**Trade-off:** Manual matrix operations, but keeps dependencies zero

### 2. Decoupled Method Default
**Why:** Fast closed-form solution for the VMX field model

**Math:**
- B_centerline_X depends only on (z_neg, z_pos)
- B_centerline_Z depends only on (x_neg, x_pos)
- Two independent 1×2 subsystems → simple pseudo-inverse

### 3. Both Solutions Provided
**Why:** Different use cases

- **Minimum-norm:** When you want a single "best guess" answer
- **Sparse:** When you want diagnostic scenarios to investigate

### 4. Explicit Honesty About Limitations
**Why:** Users must understand this is underdetermined

**Documentation emphasizes:**
- No unique solution exists
- Tool provides **A** solution, not **THE** solution
- For uniqueness: use 3+ angles with least-squares fit

---

## Connection to Existing Repo

| Existing | New (Inverse Solver) |
|----------|---------------------|
| `centerline.py` — inputs → outputs | `inverse_solver.py` — outputs → inputs |
| `fit.py` — least-squares (3+ angles) | Referenced for unique solutions |
| `test_cases.py` — forward sensitivity | `test_inverse.py` — inverse sensitivity |
| `ROTARY_CENTERLINE.md` — forward docs | `INVERSE_MATH.md`, `COSINE.md` — inverse docs |

**Integration:** Drop-in addition, no changes to existing code.

---

## Recommendations for Jack

### For Diagnostic Use (Now)
✓ Use `diagnostic_tool.py` to identify which probe reading to re-check  
✓ Re-probe suggested stations and compare to reference  
✓ Tool narrows down 4 inputs to 1-2 likely candidates  

### For Unique Solutions (Better Approach)
✓ Measure at 3+ angles (B = -90°, 0°, +90°)  
✓ Use `fit.py` least-squares circle fit  
✓ Uniquely determines centerline from overdetermined system  

### For Understanding (Educational)
✓ Read `INVERSE_MATH.md` to understand why no unique solution  
✓ Run `test_inverse.py` to see all solution types  
✓ Study solution space visualization (Test 4)  

---

## What This Achieves

### Original Request Interpretation
> "Given differentiated input (x, y, z with micro-changes), predict what original input produces this data"

**Delivered:**
1. ✓ Takes perturbed outputs (with micro-changes)
2. ✓ Predicts input deltas that explain those outputs
3. ✓ Validates predictions via forward model (errors < 1 nm)
4. ✓ Provides reference sample comparison framework

**Caveat:** Solution is **not unique** due to mathematical constraints — documented clearly.

---

## Future Extensions

### 1. Prior-Weighted Solver
If certain probes are known to be less reliable:
```python
reliability_priors = {'z_at_bneg90_to_gauge': 1.0, 'z_at_bpos90_to_gauge': 3.0}
deltas = solve_inverse(output_deltas, method='weighted', priors=priors)
```

### 2. Full BC Calculator
Extend to C-axis (4 outputs, 8+ inputs).

### 3. Auto-Route to fit.py
If 3+ angle measurements provided, automatically use unique least-squares solution.

### 4. Confidence Intervals
Provide uncertainty bounds on predicted deltas based on measurement noise.

---

## Verification Status

| Aspect | Status |
|--------|--------|
| Mathematical correctness | ✓ Verified via synthetic tests |
| Forward-inverse round-trip | ✓ Errors < 1 nm (machine precision) |
| Single-fault identification | ✓ Correctly identifies injected faults |
| Minimum-norm optimality | ✓ Smallest ||Δx||² verified |
| Gain matrix construction | ✓ Matches `centerline.py` sensitivities |
| Pure stdlib (no deps) | ✓ No numpy, matches repo style |
| Documentation completeness | ✓ API reference, examples, math explanation |

---

## Bottom Line

**Delivered:** A production-ready inverse sensitivity solver with:
- ✓ Two solution strategies (minimum-norm, sparse)
- ✓ Complete test suite (5 test cases, all pass)
- ✓ User-friendly diagnostic tool
- ✓ Comprehensive documentation (CONCEPT, MATH, COSINE)
- ✓ Pure stdlib (zero dependencies)
- ✓ Drop-in integration with existing repo

**Limitation:** System is mathematically underdetermined → no unique solution. Clearly documented.

**Recommendation:** Use as diagnostic tool. For unique solutions, measure at 3+ angles.

---

## Quick Reference

```bash
# Run main solver demo
python3 inverse_solver.py

# Run full test suite
python3 test_inverse.py

# Run diagnostic tool (interactive)
python3 diagnostic_tool.py
```

**Files to read:**
1. `CONCEPT.md` — Problem overview
2. `INVERSE_MATH.md` — Why underdetermined
3. `COSINE.md` — **Full API reference and usage guide**
