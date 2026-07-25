"""
Advanced VMX-Formula Integration Module
========================================

Integrates VMX centerline formulas with deep analysis engine.

VMX Formulas (from VMX SR Centerline Data Calculations.xlsx):
1. B Centerline X = (Z @ -90° - Z @ +90°) / 2
2. B Centerline Z = (X @ +90° - X @ -90°) / 2 - Indicator_Length - Sphere_Radius

For Hurco 4-axis (rotary on X-axis):
- A2 measurement = -90° position
- B1 measurement = +90° position
- Core formula: Centerline = (B1 - A2) / 2
"""

from __future__ import annotations
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
import math


# ============================================================================
# VMX Formula Implementation
# ============================================================================

@dataclass
class ProbeGeometry:
    """Probe and fixture geometry parameters"""
    indicator_length: float = 0.0  # Traveling indicator gauge length (mm)
    sphere_radius: float = 12.7    # Sphere radius for measurements (mm)
    gauge_length: float = 50.0     # Compression gauge (mm)
    tool_length: float = 127.00508 # Master reference tool length (mm)
    tool_radius: float = 6.35635   # Reference tool radius (mm)


@dataclass
class RotaryPosition:
    """Measurement at a specific rotary angle"""
    angle: float  # degrees
    z_position: float  # Z coordinate (mm)
    x_position: Optional[float] = None  # X coordinate (mm), optional


class VMXFormulaCalculator:
    """
    VMX-based centerline calculator with geometric corrections.
    
    Implements the formulas extracted from VMX SR Centerline Data Calculations.xlsx
    """
    
    def __init__(self, probe_geometry: Optional[ProbeGeometry] = None):
        """
        Initialize calculator with probe geometry.
        
        Args:
            probe_geometry: Probe and fixture parameters
        """
        self.probe = probe_geometry or ProbeGeometry()
    
    def calculate_b_centerline_x(
        self, 
        z_at_neg90: float, 
        z_at_pos90: float
    ) -> float:
        """
        Calculate B-axis centerline X coordinate.
        
        Formula: B_centerline_X = (Z @ -90° - Z @ +90°) / 2
        
        Args:
            z_at_neg90: Z position at -90° rotation (to table top)
            z_at_pos90: Z position at +90° rotation (to table top)
            
        Returns:
            B centerline X coordinate (mm)
        """
        return (z_at_neg90 - z_at_pos90) / 2.0
    
    def calculate_b_centerline_z(
        self,
        x_at_neg90: float,
        x_at_pos90: float
    ) -> float:
        """
        Calculate B-axis centerline Z coordinate with geometric correction.
        
        Formula: B_centerline_Z = (X @ +90° - X @ -90°) / 2 - Indicator_Length - Sphere_Radius
        
        Args:
            x_at_neg90: Machine X position at -90° to sphere
            x_at_pos90: Machine X position at +90° to sphere
            
        Returns:
            B centerline Z coordinate (mm)
        """
        half_difference = (x_at_pos90 - x_at_neg90) / 2.0
        corrected = half_difference - self.probe.indicator_length - self.probe.sphere_radius
        return corrected
    
    def calculate_from_hurco_measurements(
        self,
        A1: float,
        A2: float,  # @ -90°
        B1: float,  # @ +90°
        B2: float
    ) -> Dict[str, float]:
        """
        Calculate centerline from Hurco 4-point measurement pattern.
        
        For rotary on X-axis:
        - A2 = measurement at -90°
        - B1 = measurement at +90°
        - Core formula: (B1 - A2) / 2
        
        Args:
            A1: Initial/reference position
            A2: At -90° rotation
            B1: At +90° rotation  
            B2: Final/verification position
            
        Returns:
            Dict with centerline offsets and quality metrics
        """
        # Primary centerline calculation (VMX formula)
        centerline_offset = (B1 - A2) / 2.0
        
        # Eccentricity (absolute deviation from centerline)
        eccentricity = abs(centerline_offset)
        
        # Measurement spread
        measurements = [A1, A2, B1, B2]
        spread = max(measurements) - min(measurements)
        average = sum(measurements) / len(measurements)
        
        # Rotation symmetry check
        rotation_difference = abs(A2 - B1)
        
        # Diagonal symmetry (should balance)
        diagonal_symmetry = abs((A1 + B2) / 2 - (A2 + B1) / 2)
        
        return {
            'centerline_offset': centerline_offset,
            'eccentricity': eccentricity,
            'spread': spread,
            'average': average,
            'rotation_difference': rotation_difference,
            'diagonal_symmetry': diagonal_symmetry,
            'A1': A1,
            'A2': A2,
            'B1': B1,
            'B2': B2
        }


# ============================================================================
# Advanced Sensitivity Analysis
# ============================================================================

class SensitivityAnalyzer:
    """
    Analyze measurement sensitivity and error propagation.
    
    Helps understand how measurement errors affect centerline calculation.
    """
    
    def __init__(self, calculator: VMXFormulaCalculator):
        self.calculator = calculator
    
    def calculate_partial_derivatives(
        self,
        A2: float,
        B1: float
    ) -> Dict[str, float]:
        """
        Calculate partial derivatives of centerline w.r.t. measurements.
        
        For centerline = (B1 - A2) / 2:
        - ∂centerline/∂B1 = +0.5
        - ∂centerline/∂A2 = -0.5
        
        Returns:
            Dict of partial derivatives
        """
        return {
            'dC_dB1': 0.5,   # Sensitivity to B1
            'dC_dA2': -0.5,  # Sensitivity to A2
            'dC_dA1': 0.0,   # A1 doesn't affect centerline directly
            'dC_dB2': 0.0    # B2 doesn't affect centerline directly
        }
    
    def propagate_measurement_error(
        self,
        measurement_uncertainty_um: float = 1.0
    ) -> Dict[str, float]:
        """
        Calculate how measurement error propagates to centerline error.
        
        For independent errors with same standard deviation σ:
        σ_centerline = sqrt((∂C/∂B1)² + (∂C/∂A2)²) * σ_measurement
                     = sqrt(0.5² + 0.5²) * σ
                     = sqrt(0.5) * σ
                     ≈ 0.707 * σ
        
        Args:
            measurement_uncertainty_um: Single measurement uncertainty (µm)
            
        Returns:
            Error propagation analysis
        """
        sigma_measurement_mm = measurement_uncertainty_um / 1000.0
        
        # For centerline = (B1 - A2) / 2
        sigma_centerline_mm = math.sqrt(0.5) * sigma_measurement_mm
        
        return {
            'measurement_uncertainty_um': measurement_uncertainty_um,
            'centerline_uncertainty_um': sigma_centerline_mm * 1000.0,
            'error_amplification_factor': math.sqrt(0.5),
            'note': 'Centerline error is ~71% of measurement error'
        }
    
    def calculate_required_precision(
        self,
        target_centerline_accuracy_um: float = 10.0
    ) -> Dict[str, float]:
        """
        Calculate required measurement precision to achieve target accuracy.
        
        Args:
            target_centerline_accuracy_um: Desired centerline accuracy (µm)
            
        Returns:
            Required measurement precision
        """
        # Reverse calculation: σ_measurement = σ_centerline / sqrt(0.5)
        target_centerline_mm = target_centerline_accuracy_um / 1000.0
        required_measurement_mm = target_centerline_mm / math.sqrt(0.5)
        
        return {
            'target_centerline_accuracy_um': target_centerline_accuracy_um,
            'required_measurement_precision_um': required_measurement_mm * 1000.0,
            'precision_factor': 1.0 / math.sqrt(0.5),
            'note': 'Measurement precision must be ~141% of target centerline accuracy'
        }


# ============================================================================
# Geometric Correction Calculator
# ============================================================================

class GeometricCorrection:
    """
    Apply geometric corrections for probe offset, thermal expansion, etc.
    """
    
    @staticmethod
    def thermal_correction(
        measurement_mm: float,
        temp_celsius: float,
        reference_temp: float = 20.0,
        coefficient: float = 11.5e-6  # Steel thermal expansion (1/°C)
    ) -> float:
        """
        Apply thermal expansion correction.
        
        Args:
            measurement_mm: Raw measurement
            temp_celsius: Measurement temperature
            reference_temp: Reference temperature (typically 20°C)
            coefficient: Linear thermal expansion coefficient
            
        Returns:
            Temperature-corrected measurement
        """
        delta_temp = temp_celsius - reference_temp
        correction_factor = 1.0 + coefficient * delta_temp
        return measurement_mm / correction_factor
    
    @staticmethod
    def probe_offset_correction(
        centerline_raw: float,
        probe_radius: float,
        contact_direction: str = 'radial'
    ) -> float:
        """
        Correct for probe ball radius.
        
        Args:
            centerline_raw: Raw centerline calculation
            probe_radius: Probe ball radius
            contact_direction: 'radial' or 'axial'
            
        Returns:
            Corrected centerline
        """
        if contact_direction == 'radial':
            # Radial contact: subtract radius
            return centerline_raw - probe_radius
        else:
            # Axial contact: no correction needed
            return centerline_raw


# ============================================================================
# Integrated Analysis Engine
# ============================================================================

class IntegratedVMXAnalyzer:
    """
    Complete analysis system integrating VMX formulas with deep analysis.
    """
    
    def __init__(self, probe_geometry: Optional[ProbeGeometry] = None):
        self.calculator = VMXFormulaCalculator(probe_geometry)
        self.sensitivity = SensitivityAnalyzer(self.calculator)
        
    def full_analysis(
        self,
        A1: float,
        A2: float,
        B1: float,
        B2: float,
        temperature: Optional[float] = None
    ) -> Dict[str, any]:
        """
        Perform complete analysis with all corrections and metrics.
        
        Args:
            A1, A2, B1, B2: Four-point measurements
            temperature: Optional temperature for thermal correction
            
        Returns:
            Complete analysis result
        """
        # Basic calculation
        basic_result = self.calculator.calculate_from_hurco_measurements(A1, A2, B1, B2)
        
        # Thermal correction if temperature provided
        if temperature is not None:
            A2_corrected = GeometricCorrection.thermal_correction(A2, temperature)
            B1_corrected = GeometricCorrection.thermal_correction(B1, temperature)
            centerline_corrected = (B1_corrected - A2_corrected) / 2.0
        else:
            centerline_corrected = basic_result['centerline_offset']
        
        # Sensitivity analysis
        partials = self.sensitivity.calculate_partial_derivatives(A2, B1)
        error_prop = self.sensitivity.propagate_measurement_error(1.0)
        precision_req = self.sensitivity.calculate_required_precision(10.0)
        
        # Quality assessment
        quality = self._assess_quality(basic_result)
        
        return {
            'measurements': {'A1': A1, 'A2': A2, 'B1': B1, 'B2': B2},
            'centerline_offset': basic_result['centerline_offset'],
            'centerline_corrected': centerline_corrected,
            'eccentricity': basic_result['eccentricity'],
            'quality': quality,
            'sensitivity': {
                'partials': partials,
                'error_propagation': error_prop,
                'precision_requirements': precision_req
            },
            'metrics': {
                'spread': basic_result['spread'],
                'rotation_difference': basic_result['rotation_difference'],
                'diagonal_symmetry': basic_result['diagonal_symmetry']
            }
        }
    
    def _assess_quality(self, result: Dict) -> Dict[str, any]:
        """Assess measurement quality"""
        variance = result['spread']
        rotation_diff = result['rotation_difference']
        symmetry = result['diagonal_symmetry']
        
        # Quality gates
        variance_ok = variance <= 0.05
        rotation_ok = rotation_diff <= 0.02
        symmetry_ok = symmetry <= 0.05
        
        pass_count = sum([variance_ok, rotation_ok, symmetry_ok])
        
        if pass_count == 3:
            quality_level = 'excellent'
        elif pass_count == 2:
            quality_level = 'good'
        elif pass_count == 1:
            quality_level = 'fair'
        else:
            quality_level = 'poor'
        
        return {
            'level': quality_level,
            'variance_ok': variance_ok,
            'rotation_ok': rotation_ok,
            'symmetry_ok': symmetry_ok,
            'pass_count': pass_count
        }


# ============================================================================
# CLI Demo
# ============================================================================

if __name__ == '__main__':
    print("=" * 70)
    print("VMX Formula Integration — Advanced Calibration Analysis")
    print("=" * 70)
    
    # Initialize analyzer
    analyzer = IntegratedVMXAnalyzer()
    
    # Test cases
    test_cases = [
        {'name': 'Poor Quality (Trial 1)', 'A1': 0.0, 'A2': 0.15, 'B1': 0.13, 'B2': 0.0},
        {'name': 'Excellent Quality (Trial 6)', 'A1': 0.4, 'A2': 0.38, 'B1': 0.4, 'B2': 0.38},
        {'name': 'Good Quality (Trial 9)', 'A1': 0.7, 'A2': 0.69, 'B1': 0.69, 'B2': 0.72},
    ]
    
    for i, test in enumerate(test_cases, 1):
        print(f"\n{i}. {test['name']}")
        print("-" * 70)
        
        result = analyzer.full_analysis(
            test['A1'], test['A2'], test['B1'], test['B2']
        )
        
        print(f"Measurements: A1={test['A1']}, A2={test['A2']}, B1={test['B1']}, B2={test['B2']}")
        print(f"Centerline Offset: {result['centerline_offset']:.4f} mm")
        print(f"Eccentricity: {result['eccentricity']:.4f} mm")
        print(f"Quality: {result['quality']['level']} ({result['quality']['pass_count']}/3 gates)")
        print(f"Variance: {result['metrics']['spread']:.4f} mm")
        print(f"Rotation Match: {result['metrics']['rotation_difference']:.4f} mm")
        print(f"Diagonal Symmetry: {result['metrics']['diagonal_symmetry']:.4f} mm")
    
    print("\n" + "=" * 70)
    print("Sensitivity Analysis")
    print("=" * 70)
    
    sens = analyzer.sensitivity
    
    # Error propagation
    error_prop = sens.propagate_measurement_error(1.0)
    print(f"\nMeasurement uncertainty: {error_prop['measurement_uncertainty_um']:.1f} µm")
    print(f"Centerline uncertainty: {error_prop['centerline_uncertainty_um']:.2f} µm")
    print(f"Amplification factor: {error_prop['error_amplification_factor']:.3f}")
    
    # Precision requirements
    precision = sens.calculate_required_precision(10.0)
    print(f"\nTarget centerline accuracy: {precision['target_centerline_accuracy_um']:.1f} µm")
    print(f"Required measurement precision: {precision['required_measurement_precision_um']:.2f} µm")
    
    print("\n" + "=" * 70)
    print("✓ VMX Formula Integration Complete")
    print("=" * 70)
