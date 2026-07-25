"""
G-Sweep Orchestrator — Phase 1 Workflow

Orchestrates G-offset sweep calibration:
1. Configure sweep (G range, baseline TZ/AY/AZ)
2. Record trials for each G value
3. Analyze sweep results
4. Select optimal G value
"""

from typing import List, Optional, Tuple, Dict, Any
import math
from src.algorithms.phase_models import (
    GSweepConfig, GSweepTrial, GSweepSession,
    Measurement, QualityMetrics,
    generate_sweep_id
)


class GSweepOrchestrator:
    """
    Orchestrates Phase 1 G-sweep workflow.
    
    Manages G-offset sweep from start to finish:
    - Configuration
    - Trial recording
    - Analysis
    - Optimal G selection
    """
    
    def __init__(self):
        """Initialize orchestrator."""
        self.sessions: Dict[str, GSweepSession] = {}
    
    # ========================================================================
    # CONFIGURATION
    # ========================================================================
    
    def configure_sweep(
        self,
        baseline_tz: float,
        baseline_ay: float,
        baseline_az: float,
        g_start: float = 0.0,
        g_end: float = 1.0,
        g_step: float = 0.1
    ) -> GSweepSession:
        """
        Configure a new G-sweep session.
        
        Args:
            baseline_tz: Fixed TZ value (mm)
            baseline_ay: Fixed AY value (mm)
            baseline_az: Fixed AZ value (mm)
            g_start: Starting G value (mm)
            g_end: Ending G value (mm)
            g_step: Step size (mm)
        
        Returns:
            Configured GSweepSession
        """
        sweep_id = generate_sweep_id()
        
        config = GSweepConfig(
            sweep_id=sweep_id,
            baseline_tz=baseline_tz,
            baseline_ay=baseline_ay,
            baseline_az=baseline_az,
            g_start=g_start,
            g_end=g_end,
            g_step=g_step
        )
        
        session = GSweepSession(config=config)
        self.sessions[sweep_id] = session
        
        return session
    
    # ========================================================================
    # TRIAL RECORDING
    # ========================================================================
    
    def record_trial(
        self,
        sweep_id: str,
        g_value: float,
        A1: float,
        A2: float,
        B1: float,
        B2: float
    ) -> GSweepTrial:
        """
        Record a single G-sweep trial.
        
        Args:
            sweep_id: G-sweep session ID
            g_value: G offset value for this trial (mm)
            A1, A2, B1, B2: Probe measurements (mm)
        
        Returns:
            Recorded GSweepTrial
        
        Raises:
            ValueError: If sweep_id not found
        """
        session = self.sessions.get(sweep_id)
        if not session:
            raise ValueError(f"Sweep session {sweep_id} not found")
        
        # Create measurement
        measurement = Measurement(A1=A1, A2=A2, B1=B1, B2=B2)
        
        # Calculate quality metrics
        quality_metrics = self._calculate_quality_metrics(measurement)
        
        # Calculate centerline
        centerline = (B1 - A2) / 2.0
        
        # Calculate variance
        variance = max(A1, A2, B1, B2) - min(A1, A2, B1, B2)
        
        # Create trial
        trial_number = len(session.trials) + 1
        trial = GSweepTrial(
            sweep_id=sweep_id,
            trial_number=trial_number,
            g_value=g_value,
            measurement=measurement,
            centerline=centerline,
            variance=variance,
            quality_metrics=quality_metrics
        )
        
        # Add to session
        session.add_trial(trial)
        
        return trial
    
    # ========================================================================
    # ANALYSIS
    # ========================================================================
    
    def analyze_sweep(self, sweep_id: str) -> Dict[str, Any]:
        """
        Analyze complete G-sweep results.
        
        Args:
            sweep_id: G-sweep session ID
        
        Returns:
            Dictionary with analysis results:
            - trials: List of trial summaries
            - optimal_g: Recommended G value
            - optimal_trial: Trial number
            - reasoning: Why this G is optimal
            - charts_data: Data for visualization
        
        Raises:
            ValueError: If sweep not found or incomplete
        """
        session = self.sessions.get(sweep_id)
        if not session:
            raise ValueError(f"Sweep session {sweep_id} not found")
        
        if not session.trials:
            raise ValueError(f"No trials recorded for sweep {sweep_id}")
        
        # Compile trial summaries
        trial_summaries = []
        for trial in session.trials:
            trial_summaries.append({
                "trial_number": trial.trial_number,
                "g_value": trial.g_value,
                "centerline": trial.centerline,
                "variance": trial.variance,
                "quality": trial.quality_metrics.overall_quality,
                "rotation_match": trial.quality_metrics.rotation_match,
                "A1": trial.measurement.A1,
                "A2": trial.measurement.A2,
                "B1": trial.measurement.B1,
                "B2": trial.measurement.B2
            })
        
        # Find optimal G
        optimal_trial, reasoning = self._find_optimal_g(session.trials)
        
        # Prepare chart data
        charts_data = self._prepare_charts_data(session.trials)
        
        return {
            "sweep_id": sweep_id,
            "trial_count": len(session.trials),
            "trials": trial_summaries,
            "optimal_g": optimal_trial.g_value,
            "optimal_trial_number": optimal_trial.trial_number,
            "reasoning": reasoning,
            "charts_data": charts_data
        }
    
    def _find_optimal_g(self, trials: List[GSweepTrial]) -> Tuple[GSweepTrial, str]:
        """
        Find optimal G value from sweep trials.
        
        Strategy (lower score is better):
        1. Centerline closest to 0.000 mm
        2. Minimum variance
        3. Best rotation match (|A2-B1|)
        4. Tie-break: readings clustered tightest around G itself.
           PLAN.md's success criterion is A1≈A2≈B1≈B2≈G, and the first
           three terms are all differences between readings, so they are
           blind to whether the cluster actually sits on G. Real sweeps
           produce exact ties on those terms (trials at G=0.7 and G=1.0
           both score centerline 0.000 / variance 0.030 / rotation 0.000),
           and without this term the winner is decided by list order.
        
        Args:
            trials: List of G-sweep trials
        
        Returns:
            (optimal_trial, reasoning)
        """
        if not trials:
            raise ValueError("No trials to analyze")
        
        # Score each trial
        scored_trials = []
        for trial in trials:
            # Primary: centerline distance from zero (lower is better)
            centerline_score = abs(trial.centerline) * 10.0
            
            # Secondary: variance (lower is better)
            variance_score = trial.variance * 2.0
            
            # Tertiary: rotation match (lower is better)
            rotation_score = trial.quality_metrics.rotation_match * 5.0
            
            # Tie-break: mean |reading - G| (lower is better)
            m = trial.measurement
            g = trial.g_value
            target_score = (
                abs(m.A1 - g) + abs(m.A2 - g) + abs(m.B1 - g) + abs(m.B2 - g)
            ) / 4.0
            
            # Total score (lower is better)
            total_score = (
                centerline_score + variance_score + rotation_score + target_score
            )
            
            scored_trials.append({
                "trial": trial,
                "score": total_score,
                "centerline_score": centerline_score,
                "variance_score": variance_score,
                "rotation_score": rotation_score,
                "target_score": target_score
            })
        
        # Sort by score (ascending)
        scored_trials.sort(key=lambda x: x["score"])
        
        # Best trial
        best = scored_trials[0]
        optimal_trial = best["trial"]
        
        # Generate reasoning
        reasoning = (
            f"G = {optimal_trial.g_value:.3f} mm selected: "
            f"centerline = {optimal_trial.centerline:.6f} mm, "
            f"variance = {optimal_trial.variance:.3f} mm, "
            f"rotation match = {optimal_trial.quality_metrics.rotation_match:.3f} mm, "
            f"mean deviation from G = {best['target_score']:.5f} mm, "
            f"quality = {optimal_trial.quality_metrics.overall_quality}"
        )
        
        return optimal_trial, reasoning
    
    def _prepare_charts_data(self, trials: List[GSweepTrial]) -> Dict[str, Any]:
        """
        Prepare data for visualization charts.
        
        Args:
            trials: List of G-sweep trials
        
        Returns:
            Dictionary with chart data arrays
        """
        g_values = []
        centerlines = []
        variances = []
        rotation_matches = []
        qualities = []
        
        for trial in sorted(trials, key=lambda t: t.g_value):
            g_values.append(trial.g_value)
            centerlines.append(trial.centerline)
            variances.append(trial.variance)
            rotation_matches.append(trial.quality_metrics.rotation_match)
            qualities.append(trial.quality_metrics.overall_quality)
        
        return {
            "g_vs_centerline": {
                "x": g_values,
                "y": centerlines,
                "xlabel": "G Offset (mm)",
                "ylabel": "Centerline (mm)",
                "title": "G vs Centerline"
            },
            "g_vs_variance": {
                "x": g_values,
                "y": variances,
                "xlabel": "G Offset (mm)",
                "ylabel": "Variance (mm)",
                "title": "G vs Variance"
            },
            "g_vs_rotation": {
                "x": g_values,
                "y": rotation_matches,
                "xlabel": "G Offset (mm)",
                "ylabel": "Rotation Match |A2-B1| (mm)",
                "title": "G vs Rotation Match"
            },
            "quality_distribution": {
                "categories": ["excellent", "good", "fair", "poor"],
                "counts": [
                    qualities.count("excellent"),
                    qualities.count("good"),
                    qualities.count("fair"),
                    qualities.count("poor")
                ]
            }
        }
    
    # ========================================================================
    # OPTIMAL G SELECTION
    # ========================================================================
    
    def select_optimal_g(self, sweep_id: str, g_value: Optional[float] = None) -> GSweepSession:
        """
        Mark a G value as optimal for the sweep.
        
        Args:
            sweep_id: G-sweep session ID
            g_value: G value to select (if None, uses auto-detected optimal)
        
        Returns:
            Updated GSweepSession with optimal_g set
        
        Raises:
            ValueError: If sweep not found or G value invalid
        """
        session = self.sessions.get(sweep_id)
        if not session:
            raise ValueError(f"Sweep session {sweep_id} not found")
        
        if g_value is None:
            # Auto-select optimal G
            optimal_trial, _ = self._find_optimal_g(session.trials)
            g_value = optimal_trial.g_value
        
        # Find trial with this G value
        trial = session.get_trial_by_g(g_value)
        if not trial:
            raise ValueError(f"No trial found with G = {g_value} mm")
        
        # Mark as optimal
        session.optimal_g = g_value
        session.optimal_trial_number = trial.trial_number
        session.completion_status = "completed"
        
        return session
    
    # ========================================================================
    # SESSION MANAGEMENT
    # ========================================================================
    
    def get_session(self, sweep_id: str) -> Optional[GSweepSession]:
        """Get G-sweep session by ID."""
        return self.sessions.get(sweep_id)
    
    def list_sessions(self) -> List[str]:
        """List all G-sweep session IDs."""
        return list(self.sessions.keys())
    
    def export_session(self, sweep_id: str) -> Dict[str, Any]:
        """Export session as dictionary."""
        session = self.sessions.get(sweep_id)
        if not session:
            raise ValueError(f"Sweep session {sweep_id} not found")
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

def create_gsweep_orchestrator() -> GSweepOrchestrator:
    """Create a new G-sweep orchestrator instance."""
    return GSweepOrchestrator()
