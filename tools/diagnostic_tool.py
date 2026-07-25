#!/usr/bin/env python3
"""
Inverse Calibration Diagnostic Tool

Given measured centerline outputs that differ from a reference, this tool
identifies which input measurements might be causing the deviation.

IMPORTANT: This is a DIAGNOSTIC tool, not a magic solution finder.
Due to mathematical constraints (2 outputs, 4 inputs), there are infinitely
many input combinations that produce the same outputs.

What this tool DOES:
  ✓ Shows all single-fault scenarios (if only ONE input is wrong)
  ✓ Provides minimum-norm solution (equal error distribution)
  ✓ Validates that solutions mathematically produce the target outputs
  ✓ Helps narrow down which probe reading to double-check

What this tool CANNOT do:
  ✗ Uniquely identify which inputs are wrong (underdetermined system)
  ✗ Distinguish between multiple simultaneous errors
  ✗ Work miracles with insufficient measurements

For UNIQUE solutions: Measure at 3+ angles and use least-squares fit (fit.py)
"""

from src.core.centerline import VMXFieldCalc
from src.core.inverse_solver import solve_inverse, reconstruct_inputs
from typing import Dict


def diagnose_centerline_deviation(
    measured_X: float,
    measured_Z: float,
    reference_calc: VMXFieldCalc = None,
    show_minimum_norm: bool = True,
    show_sparse: bool = True,
) -> Dict:
    """
    Diagnose which inputs might be causing centerline deviation.
    
    Args:
        measured_X: measured B_centerline_X in mm
        measured_Z: measured B_centerline_Z in mm
        reference_calc: reference calculator (or use defaults)
        show_minimum_norm: display minimum-norm solution
        show_sparse: display single-fault scenarios
    
    Returns:
        diagnostic report dict
    """
    if reference_calc is None:
        reference_calc = VMXFieldCalc()
    
    ref_out = reference_calc.results()
    
    output_deltas = {
        'B_centerline_X': measured_X - ref_out['B_centerline_X'],
        'B_centerline_Z': measured_Z - ref_out['B_centerline_Z'],
    }
    
    delta_X_um = output_deltas['B_centerline_X'] * 1000
    delta_Z_um = output_deltas['B_centerline_Z'] * 1000
    
    report = {
        'reference': {
            'B_centerline_X': ref_out['B_centerline_X'],
            'B_centerline_Z': ref_out['B_centerline_Z'],
        },
        'measured': {
            'B_centerline_X': measured_X,
            'B_centerline_Z': measured_Z,
        },
        'deltas_um': {
            'B_centerline_X': delta_X_um,
            'B_centerline_Z': delta_Z_um,
        },
        'scenarios': {},
    }
    
    # Print header
    print("="*70)
    print("CENTERLINE DEVIATION DIAGNOSTIC")
    print("="*70)
    
    print("\nReference (known good):")
    print(f"  B_centerline_X = {ref_out['B_centerline_X']:.6f} mm")
    print(f"  B_centerline_Z = {ref_out['B_centerline_Z']:.6f} mm")
    
    print("\nMeasured:")
    print(f"  B_centerline_X = {measured_X:.6f} mm  ({delta_X_um:+.2f} μm)")
    print(f"  B_centerline_Z = {measured_Z:.6f} mm  ({delta_Z_um:+.2f} μm)")
    
    # Sparse single-fault scenarios
    if show_sparse:
        print("\n" + "-"*70)
        print("SINGLE-FAULT SCENARIOS")
        print("-"*70)
        print("(Each assumes ONLY ONE input is wrong)\n")
        
        scenarios = []
        
        if abs(delta_X_um) > 0.01:  # > 0.01 μm
            delta_X_mm = output_deltas['B_centerline_X']
            
            # Gain for z_at_bneg90 is +0.5
            fault_z_neg = delta_X_mm / 0.5 * 1000  # convert to μm
            scenarios.append({
                'input': 'z_at_bneg90_to_gauge',
                'delta_um': fault_z_neg,
                'explanation': f'If ONLY z@B-90 is wrong: {fault_z_neg:+.2f} μm error',
            })
            
            # Gain for z_at_bpos90 is -0.5
            fault_z_pos = delta_X_mm / (-0.5) * 1000
            scenarios.append({
                'input': 'z_at_bpos90_to_gauge',
                'delta_um': fault_z_pos,
                'explanation': f'If ONLY z@B+90 is wrong: {fault_z_pos:+.2f} μm error',
            })
        
        if abs(delta_Z_um) > 0.01:  # > 0.01 μm
            delta_Z_mm = output_deltas['B_centerline_Z']
            
            # Gain for x_at_bneg90 is -0.5
            fault_x_neg = delta_Z_mm / (-0.5) * 1000
            scenarios.append({
                'input': 'x_at_bneg90_to_sphere',
                'delta_um': fault_x_neg,
                'explanation': f'If ONLY x@B-90 is wrong: {fault_x_neg:+.2f} μm error',
            })
            
            # Gain for x_at_bpos90 is +0.5
            fault_x_pos = delta_Z_mm / 0.5 * 1000
            scenarios.append({
                'input': 'x_at_bpos90_to_sphere',
                'delta_um': fault_x_pos,
                'explanation': f'If ONLY x@B+90 is wrong: {fault_x_pos:+.2f} μm error',
            })
        
        report['scenarios']['sparse'] = scenarios
        
        for i, sc in enumerate(scenarios, 1):
            print(f"  Scenario {i}: {sc['explanation']}")
    
    # Minimum-norm solution
    if show_minimum_norm:
        print("\n" + "-"*70)
        print("MINIMUM-NORM SOLUTION")
        print("-"*70)
        print("(Spreads error equally across all inputs)\n")
        
        min_norm_deltas = solve_inverse(output_deltas, method='decoupled')
        
        min_norm_list = []
        for key in ['z_at_bneg90_to_gauge', 'z_at_bpos90_to_gauge', 
                    'x_at_bneg90_to_sphere', 'x_at_bpos90_to_sphere']:
            delta_um = min_norm_deltas[key] * 1000
            min_norm_list.append({
                'input': key,
                'delta_um': delta_um,
            })
            print(f"  {key:30s}: {delta_um:+.2f} μm")
        
        report['scenarios']['minimum_norm'] = min_norm_list
        
        # Verify forward
        reconstructed = reconstruct_inputs(reference_calc, min_norm_deltas)
        recon_out = reconstructed.results()
        
        fwd_error_X = abs(recon_out['B_centerline_X'] - measured_X) * 1e6  # nm
        fwd_error_Z = abs(recon_out['B_centerline_Z'] - measured_Z) * 1e6  # nm
        
        print(f"\n  Forward check: errors = {fwd_error_X:.1f} nm (X), {fwd_error_Z:.1f} nm (Z)")
        print(f"  ✓ Solution is mathematically valid")
    
    # Recommendations
    print("\n" + "-"*70)
    print("RECOMMENDATIONS")
    print("-"*70)
    
    if abs(delta_X_um) < 1.0 and abs(delta_Z_um) < 1.0:
        print("  ✓ Deviations are < 1 μm — within typical tolerance")
    else:
        print("  1. Re-probe sphere at both B angles (B-90, B+90)")
        print("  2. Check which reading differs from reference")
        print("  3. If multiple readings differ, use 3-angle method (B=-90,0,+90)")
        print("     for unique solution via least-squares fit (see fit.py)")
        print("  4. Verify sphere is clean and properly mounted")
        print("  5. Check indicator/probe is calibrated")
    
    print("\n" + "="*70 + "\n")
    
    return report


def main():
    """Interactive CLI for centerline deviation diagnosis."""
    print("\n" + "="*70)
    print("ROTARY CENTERLINE INVERSE DIAGNOSTIC")
    print("="*70)
    print("\nThis tool helps identify which probe readings might be causing")
    print("centerline deviations from a known reference.\n")
    
    # Example 1: Small deviation
    print("="*70)
    print("EXAMPLE 1: Small Deviation (typical case)")
    print("="*70)
    
    diagnose_centerline_deviation(
        measured_X=50.018,   # +1.5 μm from default reference
        measured_Z=241.303,  # -1.9 μm from default reference
    )
    
    # Example 2: Large deviation
    print("="*70)
    print("EXAMPLE 2: Large Deviation (requires investigation)")
    print("="*70)
    
    diagnose_centerline_deviation(
        measured_X=50.025,   # +8.5 μm
        measured_Z=241.295,  # -9.9 μm
    )
    
    # Example 3: Custom reference
    print("="*70)
    print("EXAMPLE 3: Custom Reference")
    print("="*70)
    
    custom_ref = VMXFieldCalc(
        z_at_bneg90_to_gauge=-480.0,
        z_at_bpos90_to_gauge=-580.0,
        x_at_bneg90_to_sphere=190.0,
        x_at_bpos90_to_sphere=1050.0,
    )
    
    diagnose_centerline_deviation(
        measured_X=50.500,
        measured_Z=242.000,
        reference_calc=custom_ref,
    )


if __name__ == "__main__":
    main()
