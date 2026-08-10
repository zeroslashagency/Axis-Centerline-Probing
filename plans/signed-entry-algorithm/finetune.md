# FINETUNE REPORT — 8-Only, Signed, No Locks
# Truth TZ -607.681 AY 280.405 AZ -407.518 — 8 inputs per case: TZ,AY,AZ,R,A1,A2,B1,B2

## 1. Sweep sigma × N (CLEAN) — how tight does the 8-only solve get?
| sigma | N | err TZ µm | SE µm | grade | χ²/dof | Birge |
|-------|---|-----------|-------|-------|--------|-------|
|  2µm |  5 |   -0.24 |  0.43 | not trustworthy |  0.52 | 0.72 |
|  2µm |  8 |   -0.42 |  0.33 | provisional    |  0.58 | 0.76 |
|  2µm | 12 |   -0.36 |  0.23 | provisional    |  0.42 | 0.65 |
|  5µm |  5 |   -2.06 |  1.16 | trustworthy    |  3.84 | 1.96 |
|  5µm |  8 |   +0.43 |  0.41 | provisional    |  0.26 | 0.51 |
|  5µm | 12 |   +1.40 |  0.44 | trustworthy    |  0.68 | 0.83 |
| 15µm |  5 |   -4.51 |  2.95 | trustworthy    |  2.93 | 1.71 |
| 15µm |  8 |   -0.91 |  2.38 | trustworthy    |  1.34 | 1.16 |
| 15µm | 12 |   +1.15 |  2.51 | trustworthy    |  2.45 | 1.57 |
| 30µm |  5 |   -0.32 |  6.34 | not trustworthy |  0.53 | 0.73 |
| 30µm |  8 |   -1.79 |  7.49 | provisional    |  5.36 | 2.32 |
| 30µm | 12 |  +14.73 |  3.67 | provisional    |  1.38 | 1.17 |

## 2. All 8 scenario types @ N=5 σ=5µm — finetune verdicts
| Scenario | err TZ µm | SE µm | χ²/dof | Birge | PRESS | grade | signs ok |
|----------|-----------|-------|--------|-------|-------|-------|----------|
| CLEAN              |   +0.80 |  0.81 |  0.99 | 1.00 |  0.000 | trustworthy    | True  |
| ONE_OUTLIER        |   +0.32 |  1.21 |  0.09 | 0.31 |  0.002 | not trustworthy | True  |
| TWO_OUTLIERS       |   -0.86 |  2.88 |  0.24 | 0.49 |  0.003 | not trustworthy | True  |
| DRIFTING_TRUTH     |   +8.49 |  2.89 |  9.23 | 3.04 |  0.002 | not trustworthy | True  |
| SIGN_FLIPPED       |   +1.40 |  2.11 |  8.89 | 2.98 |  0.002 | not trustworthy | True  |
| TOOL_DRIFT         |   -9.96 |  2.41 | 13.70 | 3.70 |  0.001 | not trustworthy | True  |
| POOR_REPEATABILITY |   -9.56 |  3.56 |  0.15 | 0.39 |  0.002 | not trustworthy | True  |
| IDENTICAL_LOADED   |   +0.88 |  0.63 |  0.32 | 0.56 |  0.000 | not trustworthy | True  |

## 3. Signed preservation — TZ negative stays negative
loaded TZ -607.681 -> fitted TZ -607.685 sign kept True
loaded TZ -607.500 -> fitted TZ -607.504 sign kept True
loaded TZ +607.681 -> fitted TZ +607.677 sign kept True
