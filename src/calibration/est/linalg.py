"""Dense linear algebra on small systems, in stdlib Python.

Gaussian elimination with partial pivoting, matrix inverse, the closed-form
3x3 inverse, and a condition-number estimate.  Pure numerics.

Depends on nothing in this package.
"""

from __future__ import annotations

from typing import List


# --------------------------------------------------------------------------- #
# Pure-stdlib linear algebra (at most 3x3 -- explicit, exact, no dependencies)
# --------------------------------------------------------------------------- #
def _solve(matrix: List[List[float]], rhs: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting, any square size.

    Sizes here are 1x1, 2x2 or 3x3 -- one row per FREE parameter, so locking an
    axis shrinks the system rather than special-casing it.
    """
    n = len(matrix)
    if n == 0:
        return []
    aug = [list(matrix[i]) + [rhs[i]] for i in range(n)]

    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-15:
            raise ZeroDivisionError("singular normal matrix")
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]

        pivot = aug[col][col]
        for row in range(col + 1, n):
            factor = aug[row][col] / pivot
            if factor == 0.0:
                continue
            for k in range(col, n + 1):
                aug[row][k] -= factor * aug[col][k]

    solution = [0.0] * n
    for row in range(n - 1, -1, -1):
        total = aug[row][n] - sum(aug[row][k] * solution[k] for k in range(row + 1, n))
        solution[row] = total / aug[row][row]
    return solution


def _invert(matrix: List[List[float]]) -> List[List[float]]:
    """Inverse of a 1x1, 2x2 or 3x3 matrix.  Used for the parameter covariance.

    Explicit per size rather than a general routine: these are the only three
    sizes the estimator can produce (one row per free parameter), and the closed
    forms are exact.
    """
    n = len(matrix)
    if n == 0:
        return []
    if n == 1:
        value = matrix[0][0]
        if abs(value) < 1e-15:
            raise ZeroDivisionError("singular normal matrix")
        return [[1.0 / value]]
    if n == 2:
        (a, b), (c, d) = matrix[0], matrix[1]
        det = a * d - b * c
        if abs(det) < 1e-15:
            raise ZeroDivisionError("singular normal matrix")
        return [[d / det, -b / det], [-c / det, a / det]]
    return _invert_3x3(matrix)


def _invert_3x3(matrix: List[List[float]]) -> List[List[float]]:
    """Explicit cofactor inverse of a 3x3."""
    m = matrix
    det = (
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
        - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    )
    if abs(det) < 1e-15:
        raise ZeroDivisionError("singular normal matrix")

    cof = [
        [
            (m[1][1] * m[2][2] - m[1][2] * m[2][1]) / det,
            -(m[0][1] * m[2][2] - m[0][2] * m[2][1]) / det,
            (m[0][1] * m[1][2] - m[0][2] * m[1][1]) / det,
        ],
        [
            -(m[1][0] * m[2][2] - m[1][2] * m[2][0]) / det,
            (m[0][0] * m[2][2] - m[0][2] * m[2][0]) / det,
            -(m[0][0] * m[1][2] - m[0][2] * m[1][0]) / det,
        ],
        [
            (m[1][0] * m[2][1] - m[1][1] * m[2][0]) / det,
            -(m[0][0] * m[2][1] - m[0][1] * m[2][0]) / det,
            (m[0][0] * m[1][1] - m[0][1] * m[1][0]) / det,
        ],
    ]
    return cof


def _condition_estimate(matrix: List[List[float]]) -> float:
    """Ratio of largest to smallest row-sum norm: a cheap conditioning proxy."""
    norms = [sum(abs(v) for v in row) for row in matrix]
    smallest = min(norms)
    if smallest < 1e-15:
        return float("inf")
    return max(norms) / smallest
