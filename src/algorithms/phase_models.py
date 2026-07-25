"""
Phase-Aware Data Models

Data structures for two-phase calibration workflow:
- Phase 1: G-Offset Sweep
- Phase 2: TZ/AY/AZ Refinement
"""

from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from datetime import datetime
import json


# ============================================================================
# CORE MEASUREMENT DATA
# ============================================================================

@dataclass
class Measurement:
    """
    4-station probe measurement at rotary positions.
    
    A1 = measurement at 0° (initial)
    A2 = measurement at -90° rotation
    B1 = measurement at +90° rotation
    B2 = measurement at 0° (final verification)
    """
    A1: float
    A2: float
    B1: float
    B2: float
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def is_complete(self) -> bool:
        """Check if all measurements are present and valid."""
        return all([
            self.A1 is not None,
            self.A2 is not None,
            self.B1 is not None,
            self.B2 is not None,
        ])
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class MasterData:
    """
    CNC machine master data parameters (adjustable).
    
    TZ = Part Kinematics Z Reference (mm)
    AY = Rotary Centerline Y (mm)
    AZ = Rotary Centerline Z (mm)
    """
    TZ: float
    AY: float
    AZ: float
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class QualityMetrics:
    """
    Quality assessment metrics for calibration measurement.
    
    All values in mm.
    """
    centerline: float           # (B1 - A2) / 2
    variance: float             # max(A1,A2,B1,B2) - min(A1,A2,B1,B2)
    rotation_match: float       # |A2 - B1|
    symmetry: float             # |(A1+B2)/2 - (A2+B1)/2|
    overall_quality: str        # "excellent" | "good" | "fair" | "poor"
    
    def passes_threshold(self, variance_max=0.05, rotation_max=0.02, symmetry_max=0.05) -> bool:
        """Check if quality meets thresholds."""
        return (
            self.variance <= variance_max and
            self.rotation_match <= rotation_max and
            self.symmetry <= symmetry_max
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


# ============================================================================
# PHASE 1: G-OFFSET SWEEP DATA MODELS
# ============================================================================

@dataclass
class GSweepConfig:
    """
    Configuration for Phase 1 G-sweep.
    
    G-sweep tests multiple G offset values with fixed TZ/AY/AZ baseline.
    """
    sweep_id: str
    baseline_tz: float
    baseline_ay: float
    baseline_az: float
    g_start: float
    g_end: float
    g_step: float
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def get_g_values(self) -> List[float]:
        """Generate list of G values to test."""
        import numpy as np
        return list(np.arange(self.g_start, self.g_end + self.g_step/2, self.g_step))
    
    def trial_count(self) -> int:
        """Calculate expected number of trials."""
        return len(self.get_g_values())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class GSweepTrial:
    """
    Single trial within a G-sweep (Phase 1).
    
    Each trial tests one G value with the same baseline TZ/AY/AZ.
    """
    sweep_id: str
    trial_number: int
    g_value: float
    measurement: Measurement
    centerline: float
    variance: float
    quality_metrics: QualityMetrics
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary with nested structures."""
        return {
            "sweep_id": self.sweep_id,
            "trial_number": self.trial_number,
            "g_value": self.g_value,
            "measurement": self.measurement.to_dict(),
            "centerline": self.centerline,
            "variance": self.variance,
            "quality_metrics": self.quality_metrics.to_dict(),
            "timestamp": self.timestamp
        }


@dataclass
class GSweepSession:
    """
    Complete G-sweep session (Phase 1).
    
    Contains configuration, all trials, and optimal G selection.
    """
    config: GSweepConfig
    trials: List[GSweepTrial] = field(default_factory=list)
    optimal_g: Optional[float] = None
    optimal_trial_number: Optional[int] = None
    completion_status: str = "in_progress"  # "in_progress" | "completed"
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def add_trial(self, trial: GSweepTrial):
        """Add a trial to the session."""
        self.trials.append(trial)
    
    def is_complete(self) -> bool:
        """Check if all expected trials are recorded."""
        return len(self.trials) >= self.config.trial_count()
    
    def get_trial_by_g(self, g_value: float) -> Optional[GSweepTrial]:
        """Find trial by G value."""
        for trial in self.trials:
            if abs(trial.g_value - g_value) < 0.001:
                return trial
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "config": self.config.to_dict(),
            "trials": [trial.to_dict() for trial in self.trials],
            "optimal_g": self.optimal_g,
            "optimal_trial_number": self.optimal_trial_number,
            "completion_status": self.completion_status,
            "timestamp": self.timestamp
        }


# ============================================================================
# PHASE 2: TZ/AY/AZ REFINEMENT DATA MODELS
# ============================================================================

@dataclass
class RefinementConfig:
    """
    Configuration for Phase 2 refinement.
    
    Uses optimal G from Phase 1, adjusts TZ/AY/AZ until convergence.
    """
    refinement_id: str
    optimal_g: float                    # From Phase 1
    initial_tz: float
    initial_ay: float
    initial_az: float
    max_iterations: int = 10
    convergence_threshold: float = 0.01  # 10 µm
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class RefinementIteration:
    """
    Single iteration within Phase 2 refinement.
    
    Records current TZ/AY/AZ, measurement, and whether convergence achieved.
    """
    refinement_id: str
    iteration: int
    tz: float
    ay: float
    az: float
    measurement: Measurement
    centerline: float
    quality_metrics: QualityMetrics
    delta_tz: Optional[float] = None     # Suggested adjustment
    delta_ay: Optional[float] = None
    delta_az: Optional[float] = None
    converged: bool = False
    convergence_reason: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "refinement_id": self.refinement_id,
            "iteration": self.iteration,
            "tz": self.tz,
            "ay": self.ay,
            "az": self.az,
            "measurement": self.measurement.to_dict(),
            "centerline": self.centerline,
            "quality_metrics": self.quality_metrics.to_dict(),
            "delta_tz": self.delta_tz,
            "delta_ay": self.delta_ay,
            "delta_az": self.delta_az,
            "converged": self.converged,
            "convergence_reason": self.convergence_reason,
            "timestamp": self.timestamp
        }


@dataclass
class RefinementSession:
    """
    Complete refinement session (Phase 2).
    
    Contains configuration, iteration history, and final calibrated parameters.
    """
    config: RefinementConfig
    iterations: List[RefinementIteration] = field(default_factory=list)
    final_tz: Optional[float] = None
    final_ay: Optional[float] = None
    final_az: Optional[float] = None
    converged: bool = False
    convergence_iteration: Optional[int] = None
    completion_status: str = "in_progress"  # "in_progress" | "converged" | "max_iterations"
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def add_iteration(self, iteration: RefinementIteration):
        """Add an iteration to the session."""
        self.iterations.append(iteration)
        
        # Update convergence status
        if iteration.converged:
            self.converged = True
            self.convergence_iteration = iteration.iteration
            self.final_tz = iteration.tz
            self.final_ay = iteration.ay
            self.final_az = iteration.az
            self.completion_status = "converged"
    
    def current_iteration_count(self) -> int:
        """Get number of iterations completed."""
        return len(self.iterations)
    
    def is_complete(self) -> bool:
        """Check if refinement is complete (converged or max iterations)."""
        return (
            self.converged or
            self.current_iteration_count() >= self.config.max_iterations
        )
    
    def get_latest_iteration(self) -> Optional[RefinementIteration]:
        """Get most recent iteration."""
        return self.iterations[-1] if self.iterations else None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "config": self.config.to_dict(),
            "iterations": [it.to_dict() for it in self.iterations],
            "final_tz": self.final_tz,
            "final_ay": self.final_ay,
            "final_az": self.final_az,
            "converged": self.converged,
            "convergence_iteration": self.convergence_iteration,
            "completion_status": self.completion_status,
            "timestamp": self.timestamp
        }


# ============================================================================
# COMPLETE CALIBRATION SESSION (BOTH PHASES)
# ============================================================================

@dataclass
class CalibrationSession:
    """
    Complete two-phase calibration session.
    
    Links Phase 1 G-sweep to Phase 2 refinement.
    """
    session_id: str
    phase1: Optional[GSweepSession] = None
    phase2: Optional[RefinementSession] = None
    current_phase: str = "phase1"  # "phase1" | "phase2" | "complete"
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def start_phase2(self, optimal_g: float, initial_tz: float, initial_ay: float, initial_az: float):
        """Transition from Phase 1 to Phase 2."""
        if self.phase1 and self.phase1.optimal_g:
            refinement_id = f"{self.session_id}_phase2"
            config = RefinementConfig(
                refinement_id=refinement_id,
                optimal_g=optimal_g,
                initial_tz=initial_tz,
                initial_ay=initial_ay,
                initial_az=initial_az
            )
            self.phase2 = RefinementSession(config=config)
            self.current_phase = "phase2"
        else:
            raise ValueError("Phase 1 must be completed before starting Phase 2")
    
    def is_complete(self) -> bool:
        """Check if both phases are complete."""
        return (
            self.phase1 and self.phase1.completion_status == "completed" and
            self.phase2 and self.phase2.is_complete()
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "session_id": self.session_id,
            "phase1": self.phase1.to_dict() if self.phase1 else None,
            "phase2": self.phase2.to_dict() if self.phase2 else None,
            "current_phase": self.current_phase,
            "metadata": self.metadata,
            "timestamp": self.timestamp
        }
    
    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=2)


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def generate_session_id() -> str:
    """Generate unique session ID."""
    from datetime import datetime
    return f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def generate_sweep_id() -> str:
    """Generate unique G-sweep ID."""
    from datetime import datetime
    return f"gsweep_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def generate_refinement_id() -> str:
    """Generate unique refinement ID."""
    from datetime import datetime
    return f"refinement_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
