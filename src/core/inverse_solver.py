"""
Inverse sensitivity solver for rotary centerline calibration.

Given PERTURBED measurements (outputs with micro-errors) and a REFERENCE sample,
this reconstructs the ORIGINAL INPUTS that would produce the reference outputs.

This is the inverse problem: instead of predicting output changes from input
changes (forward), we solve for the input changes that explain observed outputs.

Pure stdlib implementation (no numpy) to match the repo style.
"""

from __future__ import annotations

from typing import Dict, List, Tuple
from src.core.centerline import VMXFieldCalc, BCCenterlineCalc


# --------------------------------------------------------------------------- #
# Gain matrix construction
# --------------------------------------------------------------------------- #

def build_gain_matrix_vmx_field() -> Tuple[List[List[float]], List[str], List[str]]:
    """
    Build gain matrix for VMXFieldCalc B-axis model.
    
    Returns:
        G: gain matrix (2 outputs × 4 primary field inputs)
        output_names: ['B_centerline_X', 'B_centerline_Z']
        input_names: ['z_at_bneg90_to_gauge', 'z_at_bpos90_to_gauge',
                      'x_at_bneg90_to_sphere', 'x_at_bpos90_to_sphere']
    
    The key insight: B_centerline_X and B_centerline_Z are DECOUPLED:
      - X depends only on Z-measurements (z_at_bneg90, z_at_bpos90)
      - Z depends only on X-measurements (x_at_bneg90, x_at_bpos90)
    
    So the 2×4 system is actually two independent 1×2 subsystems.
    """
    gains = VMXFieldCalc.gains()
    
    # Field measurement inputs (excluding calibration block for now)
    input_names = [
        'z_at_bneg90_to_gauge',
        'z_at_bpos90_to_gauge',
        'x_at_bneg90_to_sphere',
        'x_at_bpos90_to_sphere',
    ]
    
    output_names = ['B_centerline_X', 'B_centerline_Z']
    
    # Build matrix row by row
    G = []
    for out_name in output_names:
        row = []
        for in_name in input_names:
            gain = gains.get(out_name, {}).get(in_name, 0.0)
            row.append(gain)
        G.append(row)
    
    return G, output_names, input_names


def build_gain_matrix_full(input_subset: List[str] = None) -> Tuple[List[List[float]], List[str], List[str]]:
    """
    Build gain matrix for VMXFieldCalc, optionally including calibration inputs.
    
    Args:
        input_subset: list of input names to include, or None for all field inputs.
    
    Returns:
        G: gain matrix (n_outputs × n_inputs)
        output_names: list of output names
        input_names: list of input names (columns of G)
    """
    gains = VMXFieldCalc.gains()
    
    if input_subset is None:
        # Default: primary field measurements only
        input_subset = [
            'z_at_bneg90_to_gauge',
            'z_at_bpos90_to_gauge',
            'x_at_bneg90_to_sphere',
            'x_at_bpos90_to_sphere',
        ]
    
    output_names = ['B_centerline_X', 'B_centerline_Z']
    
    G = []
    for out_name in output_names:
        row = []
        for in_name in input_subset:
            gain = gains.get(out_name, {}).get(in_name, 0.0)
            row.append(gain)
        G.append(row)
    
    return G, output_names, input_subset


# --------------------------------------------------------------------------- #
# Pure-stdlib linear algebra helpers
# --------------------------------------------------------------------------- #

def _solve_2x2(A: List[List[float]], b: List[float]) -> List[float]:
    """Solve 2×2 system A @ x = b by Cramer's rule."""
    det = A[0][0] * A[1][1] - A[0][1] * A[1][0]
    if abs(det) < 1e-15:
        raise ValueError("singular 2×2 system: columns are parallel")
    
    x0 = (b[0] * A[1][1] - b[1] * A[0][1]) / det
    x1 = (A[0][0] * b[1] - A[1][0] * b[0]) / det
    return [x0, x1]


def _transpose(M: List[List[float]]) -> List[List[float]]:
    """Transpose matrix M."""
    if not M:
        return []
    return [[M[i][j] for i in range(len(M))] for j in range(len(M[0]))]


def _matmul(A: List[List[float]], B: List[List[float]]) -> List[List[float]]:
    """Matrix multiply A @ B."""
    n, m, p = len(A), len(A[0]), len(B[0])
    C = [[0.0] * p for _ in range(n)]
    for i in range(n):
        for j in range(p):
            C[i][j] = sum(A[i][k] * B[k][j] for k in range(m))
    return C


def _matvec(A: List[List[float]], x: List[float]) -> List[float]:
    """Matrix-vector multiply A @ x."""
    return [sum(A[i][j] * x[j] for j in range(len(x))) for i in range(len(A))]


def _solve_normal_eqn(A: List[List[float]], b: List[float]) -> List[float]:
    """
    Solve least-squares problem via normal equations: A^T A x = A^T b.
    
    Works for overdetermined (rows > cols) or square systems.
    Uses Gaussian elimination with partial pivoting.
    """
    At = _transpose(A)
    AtA = _matmul(At, A)
    Atb = _matvec(At, b)
    
    # Gaussian elimination with partial pivoting
    n = len(AtA)
    M = [row[:] + [Atb[i]] for i, row in enumerate(AtA)]
    
    for col in range(n):
        # Find pivot
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-15:
            raise ValueError(f"singular system at column {col}: rank-deficient gain matrix")
        M[col], M[piv] = M[piv], M[col]
        
        # Eliminate
        for r in range(n):
            if r == col:
                continue
            f = M[r][col] / M[col][col]
            for c in range(col, n + 1):
                M[r][c] -= f * M[col][c]
    
    return [M[i][n] / M[i][i] for i in range(n)]


# --------------------------------------------------------------------------- #
# Inverse solvers
# --------------------------------------------------------------------------- #

def _pseudo_inverse_1x2(g1: float, g2: float) -> Tuple[float, float]:
    """
    Moore-Penrose pseudo-inverse for 1×2 matrix [g1, g2].
    
    For row vector g = [g1, g2], the pseudo-inverse is:
      g⁺ = gᵀ / (g·gᵀ) = [g1, g2]ᵀ / (g1² + g2²)
    
    So: g⁺ · b = [g1/(g1²+g2²), g2/(g1²+g2²)]ᵀ · b
    
    This gives the minimum-norm solution to g·x = b.
    """
    norm_sq = g1 * g1 + g2 * g2
    if norm_sq < 1e-15:
        raise ValueError("zero row in gain matrix")
    return g1 / norm_sq, g2 / norm_sq


def solve_inverse_decoupled(
    output_deltas: Dict[str, float],
    reference_calc: VMXFieldCalc = None,
) -> Dict[str, float]:
    """
    Solve inverse problem for VMX field model using decoupling structure.
    
    B_centerline_X depends only on (z_bneg90, z_bpos90) with gains (+0.5, -0.5).
    B_centerline_Z depends only on (x_bneg90, x_bpos90) with gains (-0.5, +0.5).
    
    This gives two independent 1×2 subsystems:
      ΔX = 0.5*Δz_neg - 0.5*Δz_pos  =>  solve for (Δz_neg, Δz_pos)
      ΔZ = -0.5*Δx_neg + 0.5*Δx_pos =>  solve for (Δx_neg, Δx_pos)
    
    Each is UNDERDETERMINED (1 equation, 2 unknowns). We use the Moore-Penrose
    pseudo-inverse to get the MINIMUM-NORM solution — the smallest input change
    that explains the observed output change.
    
    Args:
        output_deltas: {'B_centerline_X': ΔX, 'B_centerline_Z': ΔZ} in mm
        reference_calc: optional reference calculator (unused here, for API consistency)
    
    Returns:
        dict of input deltas: {'z_at_bneg90_to_gauge': Δz_neg, ...} in mm
    """
    delta_X = output_deltas.get('B_centerline_X', 0.0)
    delta_Z = output_deltas.get('B_centerline_Z', 0.0)
    
    # Subsystem 1: B_centerline_X = 0.5*Δz_neg - 0.5*Δz_pos
    #   g = [+0.5, -0.5]
    #   b = delta_X
    #   Solve: g·x = b  =>  x = g⁺·b (minimum-norm solution)
    g1, g2 = 0.5, -0.5
    pinv1, pinv2 = _pseudo_inverse_1x2(g1, g2)
    delta_z_neg = pinv1 * delta_X
    delta_z_pos = pinv2 * delta_X
    
    # Subsystem 2: B_centerline_Z = -0.5*Δx_neg + 0.5*Δx_pos
    #   g = [-0.5, +0.5]
    #   b = delta_Z
    g3, g4 = -0.5, 0.5
    pinv3, pinv4 = _pseudo_inverse_1x2(g3, g4)
    delta_x_neg = pinv3 * delta_Z
    delta_x_pos = pinv4 * delta_Z
    
    return {
        'z_at_bneg90_to_gauge': delta_z_neg,
        'z_at_bpos90_to_gauge': delta_z_pos,
        'x_at_bneg90_to_sphere': delta_x_neg,
        'x_at_bpos90_to_sphere': delta_x_pos,
    }


def solve_inverse_least_squares(
    G: List[List[float]],
    output_deltas: List[float],
    input_names: List[str],
) -> Dict[str, float]:
    """
    Solve inverse problem via least-squares (normal equations).
    
    Minimize ||G @ Δx - Δy||² where:
      G: gain matrix (n_outputs × n_inputs)
      Δy: output deltas (n_outputs,)
      Δx: input deltas to solve for (n_inputs,)
    
    Solution: Δx = (G^T G)^{-1} G^T Δy
    
    Args:
        G: gain matrix
        output_deltas: measured output changes
        input_names: names of inputs (for dict keys)
    
    Returns:
        dict of input deltas
    """
    delta_x = _solve_normal_eqn(G, output_deltas)
    return {name: val for name, val in zip(input_names, delta_x)}


def solve_inverse(
    output_deltas: Dict[str, float],
    reference_calc: VMXFieldCalc = None,
    method: str = 'decoupled',
    input_subset: List[str] = None,
) -> Dict[str, float]:
    """
    Main inverse solver interface.
    
    Args:
        output_deltas: {'B_centerline_X': ΔX, 'B_centerline_Z': ΔZ} in mm
        reference_calc: optional reference calculator (for future extensions)
        method: 'decoupled' (fast, closed-form) or 'least_squares' (general)
        input_subset: which inputs to solve for (None = default field measurements)
    
    Returns:
        dict of input deltas in mm
    """
    if method == 'decoupled':
        return solve_inverse_decoupled(output_deltas, reference_calc)
    
    elif method == 'least_squares':
        G, out_names, in_names = build_gain_matrix_full(input_subset)
        delta_y = [output_deltas.get(name, 0.0) for name in out_names]
        return solve_inverse_least_squares(G, delta_y, in_names)
    
    else:
        raise ValueError(f"unknown method '{method}': choose 'decoupled' or 'least_squares'")


# --------------------------------------------------------------------------- #
# Validation utilities
# --------------------------------------------------------------------------- #

def reconstruct_inputs(
    reference_calc: VMXFieldCalc,
    input_deltas: Dict[str, float],
) -> VMXFieldCalc:
    """
    Reconstruct full input set by applying deltas to reference.
    
    Args:
        reference_calc: reference calculator
        input_deltas: dict of input changes in mm
    
    Returns:
        new VMXFieldCalc with reconstructed inputs
    """
    reconstructed = {}
    for field in reference_calc.__dataclass_fields__:
        ref_val = getattr(reference_calc, field)
        delta = input_deltas.get(field, 0.0)
        reconstructed[field] = ref_val + delta
    return VMXFieldCalc(**reconstructed)


def validate_reconstruction(
    predicted_deltas: Dict[str, float],
    true_deltas: Dict[str, float],
    tolerance_um: float = 0.1,
) -> Dict:
    """
    Compare predicted input deltas against ground truth.
    
    Args:
        predicted_deltas: solved input deltas
        true_deltas: known true deltas (from synthetic test)
        tolerance_um: success threshold in microns
    
    Returns:
        validation report dict
    """
    errors_um = {}
    max_error_um = 0.0
    
    all_keys = set(predicted_deltas.keys()) | set(true_deltas.keys())
    for key in all_keys:
        pred = predicted_deltas.get(key, 0.0)
        true = true_deltas.get(key, 0.0)
        error_mm = abs(pred - true)
        error_um = error_mm * 1000.0
        errors_um[key] = error_um
        max_error_um = max(max_error_um, error_um)
    
    success = max_error_um <= tolerance_um
    
    return {
        'success': success,
        'max_error_um': max_error_um,
        'tolerance_um': tolerance_um,
        'errors_um': errors_um,
    }


def forward_check(
    reference_calc: VMXFieldCalc,
    reconstructed_calc: VMXFieldCalc,
    target_outputs: Dict[str, float],
    tolerance_mm: float = 1e-12,
) -> Dict:
    """
    Verify that reconstructed inputs produce target outputs via forward model.
    
    Args:
        reference_calc: reference calculator (unused here, for API consistency)
        reconstructed_calc: calculator with reconstructed inputs
        target_outputs: expected outputs (usually perturbed measurements)
        tolerance_mm: success threshold in mm
    
    Returns:
        forward-check report dict

    NOTE: only the FINAL centerline outputs are checked. An underdetermined
    minimum-norm solution is guaranteed to reproduce the outputs, NOT the
    intermediate cells (B14, B18, E4, ...) — those legitimately differ between
    input sets that yield the same centerline, so including them here would
    report a spurious failure.
    """
    actual_outputs = reconstructed_calc.results()
    primary = {'B_centerline_X', 'B_centerline_Z',
               'C_centerline_X', 'C_centerline_Y'}

    errors_mm = {}
    max_error_mm = 0.0
    
    for key in target_outputs:
        if key not in primary:
            continue
        target = target_outputs[key]
        actual = actual_outputs.get(key, 0.0)
        error = abs(actual - target)
        errors_mm[key] = error
        max_error_mm = max(max_error_mm, error)
    
    success = max_error_mm <= tolerance_mm
    
    return {
        'success': success,
        'max_error_mm': max_error_mm,
        'tolerance_mm': tolerance_mm,
        'errors_mm': errors_mm,
    }


# --------------------------------------------------------------------------- #
# Self-test / demo
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    print("=== Inverse Solver — Decoupled Method Demo ===\n")
    
    # Reference (known good calibration)
    ref = VMXFieldCalc()
    ref_out = ref.results()
    print("Reference outputs:")
    print(f"  B_centerline_X = {ref_out['B_centerline_X']:.6f} mm")
    print(f"  B_centerline_Z = {ref_out['B_centerline_Z']:.6f} mm")
    
    # Inject known input perturbations
    print("\nInjecting known input errors:")
    true_deltas = {
        'z_at_bneg90_to_gauge': +0.002,   # +2 μm
        'x_at_bpos90_to_sphere': -0.0015, # -1.5 μm
    }
    for k, v in true_deltas.items():
        print(f"  {k}: {v*1000:+.1f} μm")
    
    # Forward model with perturbations
    perturbed = VMXFieldCalc(
        z_at_bneg90_to_gauge=ref.z_at_bneg90_to_gauge + true_deltas.get('z_at_bneg90_to_gauge', 0.0),
        z_at_bpos90_to_gauge=ref.z_at_bpos90_to_gauge + true_deltas.get('z_at_bpos90_to_gauge', 0.0),
        x_at_bneg90_to_sphere=ref.x_at_bneg90_to_sphere + true_deltas.get('x_at_bneg90_to_sphere', 0.0),
        x_at_bpos90_to_sphere=ref.x_at_bpos90_to_sphere + true_deltas.get('x_at_bpos90_to_sphere', 0.0),
    )
    pert_out = perturbed.results()
    
    print("\nPerturbed outputs (measured):")
    print(f"  B_centerline_X = {pert_out['B_centerline_X']:.6f} mm  ({(pert_out['B_centerline_X']-ref_out['B_centerline_X'])*1000:+.1f} μm)")
    print(f"  B_centerline_Z = {pert_out['B_centerline_Z']:.6f} mm  ({(pert_out['B_centerline_Z']-ref_out['B_centerline_Z'])*1000:+.1f} μm)")
    
    # Solve inverse problem
    output_deltas = {
        'B_centerline_X': pert_out['B_centerline_X'] - ref_out['B_centerline_X'],
        'B_centerline_Z': pert_out['B_centerline_Z'] - ref_out['B_centerline_Z'],
    }
    
    print("\n--- Solving inverse problem ---")
    predicted_deltas = solve_inverse(output_deltas, ref, method='decoupled')
    
    print("\nPredicted input deltas:")
    for k in ['z_at_bneg90_to_gauge', 'z_at_bpos90_to_gauge', 'x_at_bneg90_to_sphere', 'x_at_bpos90_to_sphere']:
        pred_um = predicted_deltas.get(k, 0.0) * 1000.0
        true_um = true_deltas.get(k, 0.0) * 1000.0
        print(f"  {k:30s}: {pred_um:+8.3f} μm  (true: {true_um:+8.3f} μm)")
    
    # Input-recovery comparison (EXPECTED to differ — see note below)
    print("\n--- Input recovery vs injected truth ---")
    validation = validate_reconstruction(predicted_deltas, true_deltas, tolerance_um=0.1)
    print(f"Max input diff: {validation['max_error_um']:.4f} μm")
    print("(The min-norm solution need NOT equal the injected inputs — the")
    print(" system is underdetermined, so this difference is expected, not a bug.)")

    # Forward check — the ONLY thing an underdetermined solve guarantees:
    # do the reconstructed inputs reproduce the observed OUTPUTS?
    reconstructed = reconstruct_inputs(ref, predicted_deltas)
    fwd_check = forward_check(ref, reconstructed, pert_out, tolerance_mm=1e-9)
    print(f"\nForward check (reconstructed inputs → centerline outputs):")
    print(f"  Max output error: {fwd_check['max_error_mm']:.2e} mm")
    print(f"  Reproduces outputs: {fwd_check['success']}")

    if fwd_check['success']:
        print("\n✓ PASS: min-norm solution reproduces the observed outputs exactly.")
        print("  (It is one of infinitely many input sets that do so; use 3+ angles")
        print("   and fit.py for a unique center.)")
    else:
        print("\n✗ FAIL: reconstructed inputs do not reproduce the observed outputs.")
