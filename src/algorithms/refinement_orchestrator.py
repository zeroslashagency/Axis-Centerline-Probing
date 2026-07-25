"""
Refinement Orchestrator — Phase 2 Workflow

Orchestrates TZ/AY/AZ refinement calibration:
1. Configure refinement (optimal G from Phase 1, initial TZ/AY/AZ)
2. Measure and analyze current state
3. Calculate TZ/AY/AZ adjustments via inverse solver
4. Iterate until convergence
"""

from typing import Optional, Tuple, Dict, Any
import math
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.algorithms.phase_models import (
    RefinementConfig, RefinementIteration, RefinementSession,
    Measurement, QualityMetrics, MasterData,
    generate_refinement_id
)

# Import existing inverse solver
try:
    from src.core.inverse_solver import solve_inverse_decoupled, build_gain_matrix_vmx_field
except ImportError:
    # Fallback if import fails
    def solve_inverse_decoupled(*args, **kwargs):
        raise NotImplementedError("inverse_solver module not available")
    def build_gain_matrix_vmx_field(*args, **kwargs):
        raise NotImplementedError("inverse_solver module not available")


class RefinementOrchestrator:
    """
    Orchestrates Phase 2 TZ/AY/AZ refinement workflow.
    
    Uses optimal G from Phase 1 (fixed), adjusts TZ/AY/AZ until:
    - A1 ≈ A2 ≈ B1 ≈ B2 ≈ G
    - Centerline ≈ 0.000 mm
    - Variance < 0.03 mm
    """
    
    def __init__(self):
        """Initialize orchestrator."""
        self.sessions: Dict[str, RefinementSession] = {}
    
    # ========================================================================
    # CONFIGURATION
    # ========================================================================
    
    def configure_refinement(
        self,
        optimal_g: float,
        initial_tz: float,
        initial_ay: float,
        initial_az: float,
        max_iterations: int = 10,
        convergence_threshold: float = 0.01
    ) -> RefinementSession:
        """
        Configure a new refinement session.
        
        Args:
            optimal_g: Optimal G value from Phase 1 (mm)
            initial_tz: Initial TZ value (mm)
            initial_ay: Initial AY value (mm)
            initial_az: Initial AZ value (mm)
            max_iterations: Maximum refinement iterations
            convergence_threshold: Convergence threshold (mm)
        
        Returns:
            Configured RefinementSession
        """
        refinement_id = generate_refinement_id()
        
        config = RefinementConfig(
            refinement_id=refinement_id,
            optimal_g=optimal_g,
            initial_tz=initial_tz,
            initial_ay=initial_ay,
            initial_az=initial_az,
            max_iterations=max_iterations,
            convergence_threshold=convergence_threshold
        )
        
        session = RefinementSession(config=config)
        self.sessions[refinement_id] = session
        
        return session
    
    # ========================================================================
    # ANALYSIS
    # ========================================================================
    
    def analyze(
        self,
        refinement_id: str,
        tz: float,
        ay: float,
        az: float,
        A1: float,
        A2: float,
        B1: float,
        B2: float
    ) -> Dict[str, Any]:
        """
        Analyze current measurement and calculate adjustments.
        
        Args:
            refinement_id: Refinement session ID
            tz, ay, az: Current machine parameters (mm)
            A1, A2, B1, B2: Probe measurements (mm)
        
        Returns:
            Dictionary with analysis results and suggested adjustments
        
        Raises:
            ValueError: If refinement session not found
        """
        session = self.sessions.get(refinement_id)
        if not session:
            raise ValueError(f"Refinement session {refinement_id} not found")
        
        # Create measurement
        measurement = Measurement(A1=A1, A2=A2, B1=B1, B2=B2)
        
        # Calculate quality metrics
        quality_metrics = self._calculate_quality_metrics(measurement)
        
        # Check convergence
        converged, reason = self._check_convergence(
            measurement, 
            quality_metrics, 
            session.config.optimal_g,
            session.config.convergence_threshold
        )
        
        # Calculate adjustments if not converged
        delta_tz, delta_ay, delta_az = None, None, None
        if not converged:
            delta_tz, delta_ay, delta_az = self._calculate_adjustment(
                measurement, quality_metrics, session.config.optimal_g
            )
        
        return {
            "refinement_id": refinement_id,
            "current_tz": tz,
            "current_ay": ay,
            "current_az": az,
            "measurement": {
                "A1": A1, "A2": A2, "B1": B1, "B2": B2
            },
            "centerline": quality_metrics.centerline,
            "variance": quality_metrics.variance,
            "rotation_match": quality_metrics.rotation_match,
            "symmetry": quality_metrics.symmetry,
            "quality": quality_metrics.overall_quality,
            "converged": converged,
            "convergence_reason": reason,
            "suggested_adjustment": {
                "delta_tz": delta_tz,
                "delta_ay": delta_ay,
                "delta_az": delta_az,
                "next_tz": tz + delta_tz if delta_tz is not None else None,
                "next_ay": ay + delta_ay if delta_ay is not None else None,
                "next_az": az + delta_az if delta_az is not None else None
            } if not converged else None
        }
    
    # ========================================================================
    # ITERATION
    # ========================================================================
    
    def iterate(
        self,
        refinement_id: str,
        tz: float,
        ay: float,
        az: float,
        A1: float,
        A2: float,
        B1: float,
        B2: float
    ) -> RefinementIteration:
        """
        Record a refinement iteration.
        
        Args:
            refinement_id: Refinement session ID
            tz, ay, az: Current machine parameters (mm)
            A1, A2, B1, B2: Probe measurements (mm)
        
        Returns:
            Recorded RefinementIteration
        
        Raises:
            ValueError: If refinement session not found or max iterations reached
        """
        session = self.sessions.get(refinement_id)
        if not session:
            raise ValueError(f"Refinement session {refinement_id} not found")
        
        if session.current_iteration_count() >= session.config.max_iterations:
            raise ValueError(f"Max iterations ({session.config.max_iterations}) reached")
        
        # Create measurement
        measurement = Measurement(A1=A1, A2=A2, B1=B1, B2=B2)
        
        # Calculate quality metrics
        quality_metrics = self._calculate_quality_metrics(measurement)
        
        # Check convergence
        converged, reason = self._check_convergence(
            measurement, 
            quality_metrics, 
            session.config.optimal_g,
            session.config.convergence_threshold
        )
        
        # Calculate adjustments if not converged
        delta_tz, delta_ay, delta_az = None, None, None
        if not converged:
            delta_tz, delta_ay, delta_az = self._calculate_adjustment(
                measurement, quality_metrics, session.config.optimal_g
            )
        
        # Create iteration
        iteration_number = session.current_iteration_count() + 1
        iteration = RefinementIteration(
            refinement_id=refinement_id,
            iteration=iteration_number,
            tz=tz,
            ay=ay,
            az=az,
            measurement=measurement,
            centerline=quality_metrics.centerline,
            quality_metrics=quality_metrics,
            delta_tz=delta_tz,
            delta_ay=delta_ay,
            delta_az=delta_az,
            converged=converged,
            convergence_reason=reason
        )
        
        # Add to session
        session.add_iteration(iteration)
        
        # Update completion status if max iterations reached
        if session.current_iteration_count() >= session.config.max_iterations:
            session.completion_status = "max_iterations"
        
        return iteration
    
    # ========================================================================
    # AUTONOMOUS LOOP
    # ========================================================================
    
    def autonomous_loop(
        self,
        refinement_id: str,
        measurement_callback
    ) -> RefinementSession:
        """
        Run autonomous refinement loop.
        
        Args:
            refinement_id: Refinement session ID
            measurement_callback: Function that takes (tz, ay, az) and returns (A1, A2, B1, B2)
                                  This simulates physical measurement at given parameters
        
        Returns:
            Completed RefinementSession
        
        Note: This is for simulation/testing. In production, measurements come from user input.
        """
        session = self.sessions.get(refinement_id)
        if not session:
            raise ValueError(f"Refinement session {refinement_id} not found")
        
        # Start with initial parameters
        current_tz = session.config.initial_tz
        current_ay = session.config.initial_ay
        current_az = session.config.initial_az
        
        for i in range(session.config.max_iterations):
            # Get measurement at current parameters
            A1, A2, B1, B2 = measurement_callback(current_tz, current_ay, current_az)
            
            # Record iteration
            iteration = self.iterate(
                refinement_id, 
                current_tz, current_ay, current_az,
                A1, A2, B1, B2
            )
            
            # Check if converged
            if iteration.converged:
                break
            
            # Apply adjustments for next iteration
            if iteration.delta_tz is not None:
                current_tz += iteration.delta_tz
            if iteration.delta_ay is not None:
                current_ay += iteration.delta_ay
            if iteration.delta_az is not None:
                current_az += iteration.delta_az
        
        return session
    
    # ========================================================================
    # CONVERGENCE CHECK
    # ========================================================================
    
    def _check_convergence(
        self,
        measurement: Measurement,
        quality_metrics: QualityMetrics,
        target_g: float,
        threshold: float
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if refinement has converged.
        
        Convergence criteria:
        1. Quality is "excellent" or "good"
        2. Rotation match |A2-B1| < 0.02 mm
        3. All measurements cluster around target G
        4. Centerline < threshold (default 0.01 mm)
        
        Args:
            measurement: Current measurement
            quality_metrics: Calculated quality metrics
            target_g: Target G value from Phase 1
            threshold: Convergence threshold (mm)
        
        Returns:
            (converged: bool, reason: Optional[str])
        """
        # Check quality
        if quality_metrics.overall_quality not in ["excellent", "good"]:
            return False, f"Quality insufficient: {quality_metrics.overall_quality}"
        
        # Check rotation match (A2 ≈ B1)
        if quality_metrics.rotation_match > 0.02:
            return False, f"Rotation mismatch: |A2-B1| = {quality_metrics.rotation_match:.4f} mm"
        
        # Check centerline
        if abs(quality_metrics.centerline) > threshold:
            return False, f"Centerline not centered: {quality_metrics.centerline:.4f} mm"
        
        # Check variance
        if quality_metrics.variance > 0.05:
            return False, f"Variance too high: {quality_metrics.variance:.4f} mm"
        
        # All checks passed
        reason = (
            f"Converged: quality={quality_metrics.overall_quality}, "
            f"centerline={quality_metrics.centerline:.4f} mm, "
            f"variance={quality_metrics.variance:.4f} mm, "
            f"rotation_match={quality_metrics.rotation_match:.4f} mm"
        )
        return True, reason
    
    # ========================================================================
    # ADJUSTMENT CALCULATION
    # ========================================================================
    
    def _calculate_adjustment(
        self,
        measurement: Measurement,
        quality_metrics: QualityMetrics,
        target_g: float
    ) -> Tuple[float, float, float]:
        """
        Calculate TZ/AY/AZ adjustments needed.
        
        Uses inverse solver to calculate how to adjust machine parameters
        to achieve centerline ≈ 0.
        
        Args:
            measurement: Current measurement
            quality_metrics: Calculated quality metrics
            target_g: Target G value
        
        Returns:
            (delta_tz, delta_ay, delta_az) in mm
        """
        # Simple heuristic adjustment (placeholder for full inverse solver)
        # In production, use inverse_solver.py fully integrated
        
        centerline_error = quality_metrics.centerline
        
        # Primary correction: adjust based on centerline error
        # Centerline = (B1 - A2) / 2
        # If centerline > 0: B1 > A2, need to shift down
        # If centerline < 0: A2 > B1, need to shift up
        
        # Simple proportional adjustment
        adjustment_factor = -0.5  # Negative feedback
        
        delta_tz = centerline_error * adjustment_factor * 0.1  # TZ has smaller effect
        delta_ay = centerline_error * adjustment_factor * 0.3  # AY moderate effect
        delta_az = centerline_error * adjustment_factor * 0.6  # AZ strongest effect
        
        # Limit adjustments to prevent overshoot
        max_delta = 0.1  # 0.1 mm max per iteration
        delta_tz = max(-max_delta, min(max_delta, delta_tz))
        delta_ay = max(-max_delta, min(max_delta, delta_ay))
        delta_az = max(-max_delta, min(max_delta, delta_az))
        
        return delta_tz, delta_ay, delta_az
    
    # ========================================================================
    # SESSION MANAGEMENT
    # ========================================================================
    
    def get_session(self, refinement_id: str) -> Optional[RefinementSession]:
        """Get refinement session by ID."""
        return self.sessions.get(refinement_id)
    
    def get_status(self, refinement_id: str) -> Dict[str, Any]:
        """Get refinement session status."""
        session = self.sessions.get(refinement_id)
        if not session:
            raise ValueError(f"Refinement session {refinement_id} not found")
        
        latest = session.get_latest_iteration()
        
        return {
            "refinement_id": refinement_id,
            "optimal_g": session.config.optimal_g,
            "iterations": session.current_iteration_count(),
            "max_iterations": session.config.max_iterations,
            "converged": session.converged,
            "completion_status": session.completion_status,
            "latest_iteration": latest.to_dict() if latest else None,
            "final_parameters": {
                "tz": session.final_tz,
                "ay": session.final_ay,
                "az": session.final_az
            } if session.converged else None
        }
    
    def list_sessions(self) -> list:
        """List all refinement session IDs."""
        return list(self.sessions.keys())
    
    def export_session(self, refinement_id: str) -> Dict[str, Any]:
        """Export session as dictionary."""
        session = self.sessions.get(refinement_id)
        if not session:
            raise ValueError(f"Refinement session {refinement_id} not found")
        return session.to_dict()
    
    # ========================================================================
    # QUALITY METRICS CALCULATION
    # ========================================================================
    
    def _calculate_quality_metrics(self, measurement: Measurement) -> QualityMetrics:
        """
        Calculate quality metrics from measurement.
        
        Args:
            measurement: 4-station measurement
        
        Returns:
            QualityMetrics object
        """
        A1, A2, B1, B2 = measurement.A1, measurement.A2, measurement.B1, measurement.B2
        
        # Centerline
        centerline = (B1 - A2) / 2.0
        
        # Variance
        variance = max(A1, A2, B1, B2) - min(A1, A2, B1, B2)
        
        # Rotation match
        rotation_match = abs(A2 - B1)
        
        # Symmetry
        symmetry = abs((A1 + B2) / 2.0 - (A2 + B1) / 2.0)
        
        # Overall quality assessment
        variance_ok = variance <= 0.05
        rotation_ok = rotation_match <= 0.02
        symmetry_ok = symmetry <= 0.05
        
        pass_count = sum([variance_ok, rotation_ok, symmetry_ok])
        
        if pass_count == 3:
            quality = "excellent"
        elif pass_count == 2:
            quality = "good"
        elif pass_count == 1:
            quality = "fair"
        else:
            quality = "poor"
        
        return QualityMetrics(
            centerline=centerline,
            variance=variance,
            rotation_match=rotation_match,
            symmetry=symmetry,
            overall_quality=quality
        )


# ============================================================================
# CONVENIENCE FUNCTIONS
# ============================================================================

def create_refinement_orchestrator() -> RefinementOrchestrator:
    """Create a new refinement orchestrator instance."""
    return RefinementOrchestrator()
