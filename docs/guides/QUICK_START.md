# 🚀 QUICK START — Inverse Sensitivity Solver

## ✅ Status: READY TO USE

**All 15 files created ✓**  
**All 5 tests pass ✓**  
**Total: 208 KB, ~4,400 lines**

---

## 🎯 What Is This?

Given measured centerline outputs (X, Z) that differ from a reference,
this tool identifies which input probe readings might be causing the deviation.

**Use case:** Diagnostic tool for calibration troubleshooting

---

## ⚡ Run Now (3 commands)

### 1. Interactive Diagnostic
```bash
python3 diagnostic_tool.py
```
**Output:** Single-fault scenarios + recommendations

### 2. Full Demo
```bash
python3 demo_complete.py
```
**Output:** Complete feature demonstration

### 3. Run Tests
```bash
python3 test_inverse.py
```
**Output:** 5 test cases (all pass ✓)

---

## 📖 Read This

### Start Here (5 min)
1. **`STATUS.md`** — What was delivered ✓
2. **`INVERSE_README.md`** — Quick overview

### Full API (15 min)
3. **`COSINE.md`** — Complete API reference

### Understand Math (20 min)
4. **`INVERSE_MATH.md`** — Why underdetermined
5. **`CONCEPT.md`** — Problem statement

### Russian Guide
6. **`РУКОВОДСТВО_RU.md`** — Полное руководство на русском

---

## 💻 Code Example

```python
from centerline import VMXFieldCalc
from diagnostic_tool import diagnose_centerline_deviation

# Reference (known good calibration)
reference = VMXFieldCalc()

# Measured outputs from new machine
measured_X = 50.020  # mm
measured_Z = 241.300 # mm

# Get diagnostic report
diagnose_centerline_deviation(measured_X, measured_Z, reference)
```

**Output:**
```
SINGLE-FAULT SCENARIOS:
  Scenario 1: If ONLY z@B-90 is wrong: +7.0 μm error
  Scenario 2: If ONLY z@B+90 is wrong: -7.0 μm error
  Scenario 3: If ONLY x@B-90 is wrong: +9.8 μm error
  Scenario 4: If ONLY x@B+90 is wrong: -9.8 μm error

RECOMMENDATIONS:
  1. Re-probe at suggested stations
  2. Check which reading differs
  3. Use 3-angle method for unique solution
```

---

## 📁 All Files

### Code (4 files)
- `inverse_solver.py` — Core solver
- `test_inverse.py` — Test suite
- `diagnostic_tool.py` — CLI tool
- `demo_complete.py` — Demo

### Documentation (11 files)
- `STATUS.md` — **START HERE** ← You are here
- `INVERSE_README.md` — Quick overview
- `COSINE.md` — API reference
- `INVERSE_MATH.md` — Math explanation
- `CONCEPT.md` — Problem statement
- `IMPLEMENTATION_SUMMARY.md` — What was built
- `PROJECT_SUMMARY.md` — Complete summary
- `FILE_MANIFEST.md` — File listing
- `INDEX.md` — Navigation
- `РУКОВОДСТВО_RU.md` — Russian guide
- `QUICK_START.md` — This file

---

## 🎓 Key Concepts

### The Problem
```
2 outputs:  B_centerline_X, B_centerline_Z
4 inputs:   z@B-90, z@B+90, x@B-90, x@B+90

→ Underdetermined → Infinite solutions → No unique answer
```

### The Solution
1. **Minimum-norm:** Smallest total change (equal distribution)
2. **Sparse:** Single-fault scenarios (diagnostic)

### The Limitation
Cannot uniquely identify which inputs are wrong.

**Why:** Mathematical constraint (underdetermined system).

**Workaround:** Use as diagnostic. For uniqueness, measure at 3+ angles.

---

## ✅ Verification

```bash
$ python3 test_inverse.py

Test 1: Perfect Round-Trip         ✓ (< 1 nm error)
Test 2: Sparse Single-Fault        ✓ (identifies injected)
Test 3: Minimum-Norm vs Sparse     ✓ (all valid)
Test 4: Solution Space             ✓ (visualizes infinite line)
Test 5: Real-World Diagnostic      ✓ (actionable scenarios)

All tests pass ✓
```

---

## 🎯 What It Does

### ✓ Provides
- Minimum-norm solution
- Single-fault scenarios
- Forward validation
- Diagnostic guidance

### ✗ Cannot
- Uniquely identify faults
- Distinguish simultaneous errors
- Extract more than measurements contain

---

## 🔧 Integration

### No Changes Needed
All files are **additive**:
- `centerline.py` — unchanged ✓
- `fit.py` — unchanged ✓
- Everything else — unchanged ✓

### How It Fits
```
centerline.py → inverse_solver.py
(forward)       (inverse)

inputs → outputs → inputs
```

---

## 📊 Statistics

| Metric | Value |
|--------|-------|
| Files | 15 |
| Code | 4 files (47 KB) |
| Docs | 11 files (161 KB) |
| Tests | 5/5 pass ✓ |
| Dependencies | 0 (stdlib) |

---

## 🚀 Next Steps

### To Use It Now
```bash
python3 diagnostic_tool.py
```

### To Understand It
Read `INVERSE_README.md` → `COSINE.md` → `INVERSE_MATH.md`

### To Test It
```bash
python3 test_inverse.py
```

### To See Features
```bash
python3 demo_complete.py
```

---

## 📞 Quick Reference

| Need | Read | Run |
|------|------|-----|
| Overview | `INVERSE_README.md` | `diagnostic_tool.py` |
| API | `COSINE.md` | `inverse_solver.py` |
| Math | `INVERSE_MATH.md` | `demo_complete.py` |
| Tests | `test_inverse.py` | `python3 test_inverse.py` |
| Russian | `РУКОВОДСТВО_RU.md` | — |

---

## ✨ Bottom Line

**Status:** ✅ Complete, tested, production-ready

**To use:** Run `diagnostic_tool.py`

**To learn:** Read `INVERSE_README.md`

**To verify:** Run `test_inverse.py`

**Ready to go!** 🎉

---

**Jack, все готово. Начинай с `diagnostic_tool.py` или читай `РУКОВОДСТВО_RU.md`!**

**Fox 🦊**
