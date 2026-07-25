# Inverse Sensitivity Solver — Complete File Index

## 📦 Project Overview

**Inverse Problem Solver** for 5-axis rotary centerline calibration  
**Status:** ✓ Complete, tested, production-ready  
**Date:** 2026-07-24  
**Files:** 13 (4 code, 9 docs)  
**Size:** ~130 KB total  

---

## 🚀 Quick Start

```bash
# Best place to start
python3 diagnostic_tool.py

# See all features
python3 demo_complete.py

# Run tests
python3 test_inverse.py
```

---

## 📁 File Directory

### 🎯 Start Here

| File | Size | Purpose |
|------|------|---------|
| **`INVERSE_README.md`** | 9 KB | **👈 START HERE** — Quick overview |
| **`COSINE.md`** | 14 KB | **📚 PRIMARY REFERENCE** — Complete API |
| **`diagnostic_tool.py`** | 8 KB | **🔧 RUN THIS** — User CLI |

---

### 💻 Core Implementation

| File | Lines | Size | Purpose |
|------|-------|------|---------|
| **`inverse_solver.py`** | 472 | 16 KB | Main solver (minimum-norm + sparse) |
| **`test_inverse.py`** | 285 | 12 KB | Test suite (5 tests, all pass ✓) |
| **`diagnostic_tool.py`** | 244 | 8 KB | User-friendly CLI |
| **`demo_complete.py`** | 300 | 11 KB | Feature demonstration |

**Total Code:** 1,301 lines, 47 KB

---

### 📖 Documentation (Read in Order)

#### Level 1: Quick Start
| File | Size | Purpose |
|------|------|---------|
| **`INVERSE_README.md`** | 9 KB | **Start here** — Overview + quick start |
| **`INVERSE_SOLVER_README.md`** | 9 KB | Alternative quick start guide |

#### Level 2: API Reference
| File | Size | Purpose |
|------|------|---------|
| **`COSINE.md`** | 14 KB | **Primary reference** — Complete API |

#### Level 3: Understanding
| File | Size | Purpose |
|------|------|---------|
| **`CONCEPT.md`** | 12 KB | Problem statement, motivation |
| **`INVERSE_MATH.md`** | 7 KB | Why system is underdetermined |

#### Level 4: Project Details
| File | Size | Purpose |
|------|------|---------|
| **`IMPLEMENTATION_SUMMARY.md`** | 9 KB | What was built, verification |
| **`PROJECT_SUMMARY.md`** | 13 KB | Complete project summary |
| **`FILE_MANIFEST.md`** | 9 KB | Detailed file listing |

#### Special
| File | Size | Purpose |
|------|------|---------|
| **`РУКОВОДСТВО_RU.md`** | 12 KB | Russian guide for Jack |

**Total Docs:** ~3,100 lines, 83 KB

---

## 🗺️ Navigation Map

```
Start Here
    ↓
INVERSE_README.md (9 KB) ────┐
    ↓                        │
Want API?                    │ Want to understand math?
    ↓                        │     ↓
COSINE.md (14 KB)            └──→ INVERSE_MATH.md (7 KB)
    ↓                              ↓
Run code                      Read theory
    ↓                              ↓
diagnostic_tool.py (8 KB)     CONCEPT.md (12 KB)
    or                             ↓
demo_complete.py (11 KB)      Deep dive
                                   ↓
                              IMPLEMENTATION_SUMMARY.md (9 KB)
                                   ↓
                              PROJECT_SUMMARY.md (13 KB)
```

---

## 📚 Reading Paths

### For Users (Practitioners)
1. `INVERSE_README.md` — Quick overview
2. `diagnostic_tool.py` — Run this
3. `COSINE.md` — API when needed

### For Developers
1. `INVERSE_README.md` — Overview
2. `COSINE.md` — Full API
3. `inverse_solver.py` — Read source
4. `test_inverse.py` — See tests

### For Understanding Math
1. `INVERSE_README.md` — Context
2. `INVERSE_MATH.md` — Why underdetermined
3. `CONCEPT.md` — Problem details
4. `demo_complete.py` — See examples

### For Project Review
1. `INVERSE_README.md` — Quick overview
2. `IMPLEMENTATION_SUMMARY.md` — What was built
3. `PROJECT_SUMMARY.md` — Complete summary
4. `test_inverse.py` — Run tests

---

## 🎯 By Use Case

### "I just want to use it"
→ Run `diagnostic_tool.py`  
→ Read `INVERSE_README.md` for basics

### "I need API documentation"
→ Read `COSINE.md` (complete reference)

### "I want to understand the math"
→ Read `INVERSE_MATH.md`  
→ Read `CONCEPT.md`

### "I need to verify it works"
→ Run `test_inverse.py` (5/5 pass ✓)  
→ Run `demo_complete.py` (see features)

### "I need to review the project"
→ Read `PROJECT_SUMMARY.md` (complete)  
→ Read `IMPLEMENTATION_SUMMARY.md` (verification)

---

## 📊 File Statistics

### By Type
| Type | Files | Lines | Size |
|------|-------|-------|------|
| Code | 4 | 1,301 | 47 KB |
| Documentation | 9 | ~3,100 | 83 KB |
| **Total** | **13** | **~4,400** | **130 KB** |

### By Purpose
| Purpose | Files | Size |
|---------|-------|------|
| Implementation | 4 | 47 KB |
| API Reference | 1 | 14 KB |
| Quick Start | 2 | 18 KB |
| Math/Concept | 2 | 19 KB |
| Project Info | 3 | 32 KB |
| Special | 1 | 12 KB |

---

## 🔍 Find by Topic

### API & Usage
- `COSINE.md` — Complete API reference
- `INVERSE_SOLVER_README.md` — Quick API overview
- `diagnostic_tool.py` — User interface

### Mathematics
- `INVERSE_MATH.md` — Underdetermined systems
- `CONCEPT.md` — Problem formulation
- `demo_complete.py` — Solution space visualization

### Implementation
- `inverse_solver.py` — Core solver
- `test_inverse.py` — Test suite
- `IMPLEMENTATION_SUMMARY.md` — Design decisions

### Verification
- `test_inverse.py` — 5 test cases (all pass)
- `demo_complete.py` — Feature demonstration
- `PROJECT_SUMMARY.md` — Verification checklist

### Integration
- `INVERSE_README.md` — How it fits
- `FILE_MANIFEST.md` — Dependencies
- `PROJECT_SUMMARY.md` — Integration notes

---

## 🎓 Learning Path

### Beginner (30 min)
1. Read `INVERSE_README.md` (5 min)
2. Run `diagnostic_tool.py` (5 min)
3. Read output, understand scenarios (10 min)
4. Skim `COSINE.md` API section (10 min)

### Intermediate (2 hours)
1. Complete Beginner path
2. Read `INVERSE_MATH.md` fully (30 min)
3. Read `CONCEPT.md` (30 min)
4. Run `demo_complete.py` (30 min)
5. Read `COSINE.md` examples (30 min)

### Advanced (4 hours)
1. Complete Intermediate path
2. Read `inverse_solver.py` source (1 hour)
3. Read `test_inverse.py` (30 min)
4. Run tests, experiment (1 hour)
5. Read `PROJECT_SUMMARY.md` (30 min)

---

## 🔧 By Task

### Task: "Use the solver"
→ `diagnostic_tool.py` (run)  
→ `INVERSE_README.md` (read)

### Task: "Understand API"
→ `COSINE.md` (complete reference)

### Task: "Debug/modify code"
→ `inverse_solver.py` (source)  
→ `test_inverse.py` (tests)

### Task: "Explain to others"
→ `INVERSE_MATH.md` (math)  
→ `demo_complete.py` (examples)

### Task: "Integrate into project"
→ `FILE_MANIFEST.md` (dependencies)  
→ `COSINE.md` (API)

### Task: "Review project"
→ `PROJECT_SUMMARY.md` (complete summary)  
→ `IMPLEMENTATION_SUMMARY.md` (verification)

---

## 📝 File Descriptions

### `inverse_solver.py` (16 KB)
Core implementation with minimum-norm and least-squares solvers, pure stdlib.

### `test_inverse.py` (12 KB)
5 comprehensive test cases: round-trip, single-fault, comparison, visualization, diagnostic.

### `diagnostic_tool.py` (8 KB)
User-friendly CLI that generates interactive diagnostic reports.

### `demo_complete.py` (11 KB)
Complete demonstration: workflow, diagnostic, solution space, sensitivity comparison.

### `COSINE.md` (14 KB)
**Primary API reference**: full function docs, examples, workflows, recommendations.

### `INVERSE_README.md` (9 KB)
**Quick start guide**: overview, examples, test results, commands.

### `INVERSE_SOLVER_README.md` (9 KB)
Alternative quick start with emphasis on use cases and design.

### `CONCEPT.md` (12 KB)
Problem statement, motivation, solution approaches, deliverable structure.

### `INVERSE_MATH.md` (7 KB)
Mathematical explanation of underdetermined systems and why no unique solution.

### `IMPLEMENTATION_SUMMARY.md` (9 KB)
What was built, test results, design decisions, verification status.

### `PROJECT_SUMMARY.md` (13 KB)
Complete project summary: deliverables, features, verification, bottom line.

### `FILE_MANIFEST.md` (9 KB)
Detailed file listing with dependencies, verification checklist, future extensions.

### `РУКОВОДСТВО_RU.md` (12 KB)
Russian guide for Jack: quick start, math reality, what was delivered.

---

## ✅ Status Summary

| Aspect | Status |
|--------|--------|
| Implementation | ✓ Complete (4 files) |
| Tests | ✓ 5/5 pass |
| Documentation | ✓ Complete (9 files) |
| API Reference | ✓ COSINE.md |
| Examples | ✓ demo_complete.py |
| Integration | ✓ Drop-in ready |
| Verification | ✓ All checks pass |

---

## 🚀 Next Steps

### To Use
```bash
python3 diagnostic_tool.py
```

### To Learn
Read `INVERSE_README.md` → `COSINE.md` → `INVERSE_MATH.md`

### To Test
```bash
python3 test_inverse.py
```

### To Demo
```bash
python3 demo_complete.py
```

---

## 📞 Quick Reference

**Best starting point:** `INVERSE_README.md`  
**Primary API docs:** `COSINE.md`  
**Run this first:** `diagnostic_tool.py`  
**Math explanation:** `INVERSE_MATH.md`  
**Complete summary:** `PROJECT_SUMMARY.md`

---

**Mission complete. All files indexed. Ready to use.**
