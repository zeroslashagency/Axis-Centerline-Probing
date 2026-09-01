"""
Monte Carlo harness for validating the master data estimator against known truth.

This module generates synthetic probing rounds from a known ground truth, adds
realistic noise and defects, and measures whether the estimator recovers the truth
with the claimed uncertainty.

STDLIB ONLY. No numpy, no scipy, no matplotlib. The estimator does its own linear
algebra and this harness does the same.
"""

from __future__ import annotations

import random
import math
from typing import Dict, List, Tuple, Callable, Optional, Any

from src.calibration.estimator import (
    estimate_master_data,
    predict_readings,
    PARAMETERS,
)
from src.calibration.models import Trial


def build_trials(rows: List[Tuple[float, float, float, float, float, float, float, float]]) -> List[Trial]:
    """Convert 8-tuples (TZ, AY, AZ, R, A1, A2, B1, B2) to Trial objects.
    
    Matches the pattern in test_validation.py.
    """
    return [
        Trial.from_payload(
            {
                "machine": {"x": tz, "y": ay, "z": az},
                "master": {"TZ": tz, "AY": ay, "AZ": az},
                "readings": {
                    "tool_output": r,
                    "A1": a1,
                    "A2": a2,
                    "B1": b1,
                    "B2": b2,
                },
            }
        )
        for tz, ay, az, r, a1, a2, b1, b2 in rows
    ]


def quantise(value: float, resolution: float) -> float:
    """Round to indicator resolution (1 micron = 0.001 mm by default)."""
    return round(value / resolution) * resolution


class SyntheticGenerator:
    """Generate probing rounds from a known truth with controlled noise and defects."""
    
    def __init__(self, seed: int = 42):
        """Create a seeded generator for reproducible synthetic data.
        
        Args:
            seed: Random seed. Every output is reproducible from this seed.
        """
        self.rng = random.Random(seed)
        self.seed = seed
    
    def generate_clean_rounds(
        self,
        truth: Dict[str, float],
        n_rounds: int,
        sigma: float,
        tool_r: float = 127.0,
        quantise_readings: bool = True,
        resolution: float = 0.001,
    ) -> List[Tuple[float, float, float, float, float, float, float, float]]:
        """Generate N rounds from known truth with Gaussian noise only.
        
        Args:
            truth: Ground truth master data {"TZ": ..., "AY": ..., "AZ": ...}
            n_rounds: Number of rounds to generate
            sigma: Measurement noise standard deviation, mm
            tool_r: Reference tool reading (held constant unless scenario says otherwise)
            quantise_readings: Round readings to indicator resolution
            resolution: Indicator resolution in mm (default 0.001 = 1 micron)
            
        Returns:
            List of 8-tuples: (TZ_loaded, AY_loaded, AZ_loaded, R, A1, A2, B1, B2)
        """
        rows = []
        
        # Vary loaded master data round-to-round so parameters are observable
        offsets = self._generate_loaded_offsets(n_rounds)
        
        for offset in offsets:
            loaded = {
                "TZ": truth["TZ"] + offset,
                "AY": truth["AY"] + offset * 0.5,
                "AZ": truth["AZ"] - offset * 0.3,
            }
            
            # Perfect readings from the forward model
            predicted = predict_readings(truth, loaded)
            
            # Add Gaussian noise to all four stations
            noise = [self.rng.gauss(0, sigma) for _ in range(4)]
            
            readings = {
                "A1": predicted["A1"] + noise[0],
                "A2": predicted["A2"] + noise[1],
                "B1": predicted["B1"] + noise[2],
                "B2": predicted["B2"] + noise[3],
            }
            
            if quantise_readings:
                readings = {k: quantise(v, resolution) for k, v in readings.items()}
            
            rows.append((
                loaded["TZ"],
                loaded["AY"],
                loaded["AZ"],
                tool_r,
                readings["A1"],
                readings["A2"],
                readings["B1"],
                readings["B2"],
            ))
        
        return rows
    
    def _generate_loaded_offsets(self, n_rounds: int) -> List[float]:
        """Generate varied loaded master data offsets for observability.
        
        Offsets must vary or the parameters are unidentifiable. Pattern is
        deterministic from the seed but spreads the probing across ~50 microns.
        """
        if n_rounds == 0:
            return []
        # Spread across ±0.025 mm
        return [0.05 * (i / (n_rounds - 1) - 0.5) if n_rounds > 1 else 0.0 
                for i in range(n_rounds)]


# --------------------------------------------------------------------------- #
# Scenario builders: each returns a defect-injected set of rounds
# --------------------------------------------------------------------------- #

def scenario_clean(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """Baseline: just measurement noise."""
    return gen.generate_clean_rounds(truth, n_rounds, sigma, **kwargs)


def scenario_one_outlier(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    outlier_magnitude: float = 0.100,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """One round has a mis-keyed reading (one cell off by outlier_magnitude mm)."""
    rows = gen.generate_clean_rounds(truth, n_rounds, sigma, **kwargs)
    if n_rounds < 1:
        return rows
    
    # Corrupt one reading in the middle round
    target_round = n_rounds // 2
    row = list(rows[target_round])
    # Corrupt A1 (reading at index 4)
    row[4] += outlier_magnitude
    rows[target_round] = tuple(row)
    
    return rows


def scenario_two_outliers(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    outlier_magnitude: float = 0.100,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """Two rounds have corrupted readings."""
    rows = gen.generate_clean_rounds(truth, n_rounds, sigma, **kwargs)
    if n_rounds < 2:
        return rows
    
    # Corrupt two different rounds
    indices = [n_rounds // 3, 2 * n_rounds // 3]
    for idx in indices:
        row = list(rows[idx])
        row[4] += outlier_magnitude  # A1
        rows[idx] = tuple(row)
    
    return rows


def scenario_drifting_truth(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    drift_per_round: float = 0.010,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """Truth changes linearly across the set (thermal growth during measurement).
    
    The estimator assumes one unchanging truth. If the truth drifts by
    drift_per_round * n_rounds total, the fit will chase a moving target.
    """
    rows = []
    offsets = gen._generate_loaded_offsets(n_rounds)
    
    for i, offset in enumerate(offsets):
        # Truth drifts in TZ
        current_truth = {
            "TZ": truth["TZ"] + i * drift_per_round,
            "AY": truth["AY"],
            "AZ": truth["AZ"],
        }
        
        loaded = {
            "TZ": current_truth["TZ"] + offset,
            "AY": current_truth["AY"] + offset * 0.5,
            "AZ": current_truth["AZ"] - offset * 0.3,
        }
        
        predicted = predict_readings(current_truth, loaded)
        
        noise = [gen.rng.gauss(0, sigma) for _ in range(4)]
        readings = {
            "A1": quantise(predicted["A1"] + noise[0], kwargs.get("resolution", 0.001)),
            "A2": quantise(predicted["A2"] + noise[1], kwargs.get("resolution", 0.001)),
            "B1": quantise(predicted["B1"] + noise[2], kwargs.get("resolution", 0.001)),
            "B2": quantise(predicted["B2"] + noise[3], kwargs.get("resolution", 0.001)),
        }
        
        rows.append((
            loaded["TZ"],
            loaded["AY"],
            loaded["AZ"],
            kwargs.get("tool_r", 127.0),
            readings["A1"],
            readings["A2"],
            readings["B1"],
            readings["B2"],
        ))
    
    return rows


def scenario_sign_flipped(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """A2 and B1 swapped: operator probed stations in opposite rotation direction.
    
    This is a systematic error that preserves the drift mode (A1 vs B2 unchanged)
    but inverts the differential mode. Statistically it may look clean while being
    geometrically wrong.
    """
    rows = gen.generate_clean_rounds(truth, n_rounds, sigma, **kwargs)
    
    # Swap A2 and B1 in every row
    swapped = []
    for tz, ay, az, r, a1, a2, b1, b2 in rows:
        swapped.append((tz, ay, az, r, a1, b1, a2, b2))  # Swap positions 5 and 6
    
    return swapped


def scenario_tool_drift(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    tool_drift_magnitude: float = 0.020,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """Reference tool reading R varies and leaks into the common mode (aliased with TZ)."""
    rows = []
    offsets = gen._generate_loaded_offsets(n_rounds)
    
    for i, offset in enumerate(offsets):
        loaded = {
            "TZ": truth["TZ"] + offset,
            "AY": truth["AY"] + offset * 0.5,
            "AZ": truth["AZ"] - offset * 0.3,
        }
        
        # Tool length changes
        tool_r = kwargs.get("tool_r", 127.0) + (i / max(n_rounds - 1, 1)) * tool_drift_magnitude
        
        predicted = predict_readings(truth, loaded)
        
        # Tool change shifts the common mode
        tool_effect = tool_r - kwargs.get("tool_r", 127.0)
        noise = [gen.rng.gauss(0, sigma) for _ in range(4)]
        
        readings = {
            "A1": quantise(predicted["A1"] + noise[0] + tool_effect, kwargs.get("resolution", 0.001)),
            "A2": quantise(predicted["A2"] + noise[1] + tool_effect, kwargs.get("resolution", 0.001)),
            "B1": quantise(predicted["B1"] + noise[2] + tool_effect, kwargs.get("resolution", 0.001)),
            "B2": quantise(predicted["B2"] + noise[3] + tool_effect, kwargs.get("resolution", 0.001)),
        }
        
        rows.append((
            loaded["TZ"],
            loaded["AY"],
            loaded["AZ"],
            tool_r,
            readings["A1"],
            readings["A2"],
            readings["B1"],
            readings["B2"],
        ))
    
    return rows


def scenario_poor_repeatability(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """Drift mode dominates: setup scatter >> geometry signal.
    
    B2-A1 is huge relative to the other modes, so the geometric signal drowns.
    """
    rows = []
    offsets = gen._generate_loaded_offsets(n_rounds)
    
    for offset in offsets:
        loaded = {
            "TZ": truth["TZ"] + offset,
            "AY": truth["AY"] + offset * 0.5,
            "AZ": truth["AZ"] - offset * 0.3,
        }
        
        predicted = predict_readings(truth, loaded)
        
        # Normal noise on three stations, 10x noise on B2 to create huge drift
        noise = [gen.rng.gauss(0, sigma) for _ in range(3)]
        noise_b2 = gen.rng.gauss(0, sigma * 10.0)
        
        readings = {
            "A1": quantise(predicted["A1"] + noise[0], kwargs.get("resolution", 0.001)),
            "A2": quantise(predicted["A2"] + noise[1], kwargs.get("resolution", 0.001)),
            "B1": quantise(predicted["B1"] + noise[2], kwargs.get("resolution", 0.001)),
            "B2": quantise(predicted["B2"] + noise_b2, kwargs.get("resolution", 0.001)),
        }
        
        rows.append((
            loaded["TZ"],
            loaded["AY"],
            loaded["AZ"],
            kwargs.get("tool_r", 127.0),
            readings["A1"],
            readings["A2"],
            readings["B1"],
            readings["B2"],
        ))
    
    return rows


def scenario_identical_loaded(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """Every round loads the same master data: parameters are unobservable.
    
    With no variation in loaded values, the readings carry only noise and the
    parameters cannot be identified. The estimator should flag this as unobservable.
    """
    rows = []
    
    # Same loaded value every round
    loaded = {
        "TZ": truth["TZ"],
        "AY": truth["AY"],
        "AZ": truth["AZ"],
    }
    
    for _ in range(n_rounds):
        predicted = predict_readings(truth, loaded)
        
        noise = [gen.rng.gauss(0, sigma) for _ in range(4)]
        readings = {
            "A1": quantise(predicted["A1"] + noise[0], kwargs.get("resolution", 0.001)),
            "A2": quantise(predicted["A2"] + noise[1], kwargs.get("resolution", 0.001)),
            "B1": quantise(predicted["B1"] + noise[2], kwargs.get("resolution", 0.001)),
            "B2": quantise(predicted["B2"] + noise[3], kwargs.get("resolution", 0.001)),
        }
        
        rows.append((
            loaded["TZ"],
            loaded["AY"],
            loaded["AZ"],
            kwargs.get("tool_r", 127.0),
            readings["A1"],
            readings["A2"],
            readings["B1"],
            readings["B2"],
        ))
    
    return rows


def scenario_thermal_ramp(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    ramp_per_round: float = 0.085,
    tool_tracks_ramp: bool = True,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """A common-mode ramp on every station, taken from the real 2014 shop log.

    WHY THIS SCENARIO EXISTS
    ------------------------
    Every other scenario here perturbs data around a static truth with i.i.d.
    Gaussian noise.  The only real dataset this project has -- 12 trials on a
    Hurco VMX SR over four days, in `tests/fixtures/Centerline_Hurco_4th_AXIS.csv`
    -- does not look like that at all.  Its readings climb steadily and together:
    ordinary least squares across the 12 trials gives +84.0, +85.5 and
    +96.6 micron per trial on the three populated stations, a common-mode march
    of roughly 1 mm over the four days.  The reference tool value climbs with it
    at r = 0.99, which identifies it as tool/setup common mode rather than
    geometry.

    That is 50x larger than the biggest drift any other scenario injects, and
    roughly 5x worse per round than DRIFTING_TRUTH.  So the dominant behaviour of
    the only real data available had never been tested by any of the 16,000 fits
    the thresholds were tuned against.  This scenario fixes that.

    A common-mode shift aliases directly into TZ, because the common mode is
    `(A1+A2+B1+B2)/4` and TZ is the only parameter it feeds.  The correct
    outcome is therefore NOT a good fit -- it is a refusal.  A run of this
    scenario that grades `trustworthy` is a bug in the estimator, and the
    accompanying test asserts exactly that.

    `ramp_per_round` defaults to 0.085 mm, the fitted real slope.
    """
    rows = []
    offsets = gen._generate_loaded_offsets(n_rounds)
    base_tool = kwargs.get("tool_r", 127.0)
    resolution = kwargs.get("resolution", 0.001)

    for index, offset in enumerate(offsets):
        loaded = {
            "TZ": truth["TZ"] + offset,
            "AY": truth["AY"] + offset * 0.5,
            "AZ": truth["AZ"] - offset * 0.3,
        }
        predicted = predict_readings(truth, loaded)

        # The ramp is the same on all four stations: it is a datum march, not a
        # geometric change, which is why it lands wholly on the common mode.
        ramp = ramp_per_round * index
        tool_r = base_tool + (ramp if tool_tracks_ramp else 0.0)
        noise = [gen.rng.gauss(0, sigma) for _ in range(4)]

        readings = {
            "A1": quantise(predicted["A1"] + noise[0] + ramp, resolution),
            "A2": quantise(predicted["A2"] + noise[1] + ramp, resolution),
            "B1": quantise(predicted["B1"] + noise[2] + ramp, resolution),
            "B2": quantise(predicted["B2"] + noise[3] + ramp, resolution),
        }

        rows.append((
            loaded["TZ"],
            loaded["AY"],
            loaded["AZ"],
            tool_r,
            readings["A1"],
            readings["A2"],
            readings["B1"],
            readings["B2"],
        ))

    return rows


def scenario_correlated_noise(
    gen: SyntheticGenerator,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    rho: float = 0.8,
    **kwargs
) -> List[Tuple[float, float, float, float, float, float, float, float]]:
    """AR(1) noise across rounds: breaks independence without shifting the mean.

    The estimator's uncertainty rests on rounds being independent -- pooled
    repeatability treats N rounds as N degrees of freedom (GUM JCGM 100:2008
    section 4.2).  If consecutive rounds are correlated instead, the pooled
    estimate understates the true scatter and every interval comes out too
    narrow, while chi squared can still look perfectly healthy because the
    within-round drift mode is unaffected.

    This is a subtler cousin of THERMAL_RAMP: no monotone march, no mean shift,
    just memory between rounds, which is what a slowly warming machine or a
    settling fixture actually produces.  `rho = 0.8` is a strong but plausible
    correlation; the innovation is scaled by `sqrt(1 - rho^2)` so the marginal
    standard deviation stays exactly `sigma` and the scenario is directly
    comparable with CLEAN at the same sigma.

    Expected consequence: coverage below nominal at a chi squared that does not
    flag it.  If measured coverage here matches CLEAN, the independence
    assumption is not actually load-bearing and that is worth knowing too.
    """
    rows = []
    offsets = gen._generate_loaded_offsets(n_rounds)
    resolution = kwargs.get("resolution", 0.001)
    innovation_scale = math.sqrt(max(1.0 - rho * rho, 0.0))
    carried = [0.0, 0.0, 0.0, 0.0]

    for offset in offsets:
        loaded = {
            "TZ": truth["TZ"] + offset,
            "AY": truth["AY"] + offset * 0.5,
            "AZ": truth["AZ"] - offset * 0.3,
        }
        predicted = predict_readings(truth, loaded)

        carried = [
            rho * previous + gen.rng.gauss(0, sigma) * innovation_scale
            for previous in carried
        ]

        readings = {
            "A1": quantise(predicted["A1"] + carried[0], resolution),
            "A2": quantise(predicted["A2"] + carried[1], resolution),
            "B1": quantise(predicted["B1"] + carried[2], resolution),
            "B2": quantise(predicted["B2"] + carried[3], resolution),
        }

        rows.append((
            loaded["TZ"],
            loaded["AY"],
            loaded["AZ"],
            kwargs.get("tool_r", 127.0),
            readings["A1"],
            readings["A2"],
            readings["B1"],
            readings["B2"],
        ))

    return rows


SCENARIOS = {
    "CLEAN": scenario_clean,
    "ONE_OUTLIER": scenario_one_outlier,
    "TWO_OUTLIERS": scenario_two_outliers,
    "DRIFTING_TRUTH": scenario_drifting_truth,
    "SIGN_FLIPPED": scenario_sign_flipped,
    "TOOL_DRIFT": scenario_tool_drift,
    "POOR_REPEATABILITY": scenario_poor_repeatability,
    "IDENTICAL_LOADED": scenario_identical_loaded,
    # Grounded in the real 2014 shop log rather than in an assumption.
    "THERMAL_RAMP": scenario_thermal_ramp,
    "CORRELATED_NOISE": scenario_correlated_noise,
}


# --------------------------------------------------------------------------- #
# Monte Carlo runner
# --------------------------------------------------------------------------- #

def run_monte_carlo(
    scenario_name: str,
    truth: Dict[str, float],
    n_rounds: int,
    sigma: float,
    n_trials: int = 100,
    seed: int = 42,
    **scenario_kwargs
) -> Dict[str, Any]:
    """Run a scenario M times and aggregate the results.
    
    Args:
        scenario_name: One of SCENARIOS keys
        truth: Ground truth {"TZ": ..., "AY": ..., "AZ": ...}
        n_rounds: Rounds per trial
        sigma: Measurement noise std dev, mm
        n_trials: Number of Monte Carlo trials
        seed: Base random seed (each trial gets seed + trial_index)
        **scenario_kwargs: Passed to scenario builder (e.g. outlier_magnitude)
        
    Returns:
        Dict with keys:
            - bias: {param: mean(fitted - truth)}
            - rms_error: {param: sqrt(mean((fitted - truth)^2))}
            - coverage_internal: {param: fraction where truth in 95% interval}
            - coverage_external: {param: fraction where truth in Birge-inflated interval}
            - mean_se: {param: mean reported standard error}
            - empirical_spread: {param: std dev of fitted values across trials}
            - verdict_distribution: {grade: count}
            - outlier_detection: {"true_positives": ..., "false_positives": ..., ...}
            - failed_trials: number that raised ValidationError
            - n_trials: number attempted
    """
    scenario_fn = SCENARIOS[scenario_name]
    
    biases = {p: [] for p in PARAMETERS}
    sq_errors = {p: [] for p in PARAMETERS}
    coverage_int = {p: [] for p in PARAMETERS}
    coverage_ext = {p: [] for p in PARAMETERS}
    reported_se = {p: [] for p in PARAMETERS}
    fitted_values = {p: [] for p in PARAMETERS}
    
    verdicts = {}
    outlier_stats = {
        "true_positives": 0,
        "false_positives": 0,
        "true_negatives": 0,
        "false_negatives": 0,
    }
    
    failed = 0
    
    for trial_idx in range(n_trials):
        trial_seed = seed + trial_idx
        gen = SyntheticGenerator(trial_seed)
        
        try:
            rows = scenario_fn(gen, truth, n_rounds, sigma, **scenario_kwargs)
            trials = build_trials(rows)
            estimate = estimate_master_data(trials)
            
            # Bias and error
            for param in PARAMETERS:
                fitted = estimate.master[param]
                error = fitted - truth[param]
                biases[param].append(error)
                sq_errors[param].append(error * error)
                reported_se[param].append(estimate.standard_error[param])
                fitted_values[param].append(fitted)
                
                # Coverage
                low_int, high_int = estimate.interval95[param]
                coverage_int[param].append(1 if low_int <= truth[param] <= high_int else 0)
                
                low_ext, high_ext = estimate.interval95_external[param]
                coverage_ext[param].append(1 if low_ext <= truth[param] <= high_ext else 0)
            
            # Verdict
            grade = estimate.validation["verdict"]["grade"]
            verdicts[grade] = verdicts.get(grade, 0) + 1
            
            # Outlier detection (simplified: check if any outliers were flagged)
            flagged_any = len(estimate.outliers) > 0
            has_defect = scenario_name in ["ONE_OUTLIER", "TWO_OUTLIERS"]
            
            if has_defect and flagged_any:
                outlier_stats["true_positives"] += 1
            elif has_defect and not flagged_any:
                outlier_stats["false_negatives"] += 1
            elif not has_defect and flagged_any:
                outlier_stats["false_positives"] += 1
            else:
                outlier_stats["true_negatives"] += 1
                
        except Exception:
            failed += 1
    
    successful = n_trials - failed
    
    if successful == 0:
        return {
            "failed_trials": failed,
            "n_trials": n_trials,
            "bias": {p: float("nan") for p in PARAMETERS},
            "rms_error": {p: float("nan") for p in PARAMETERS},
            "coverage_internal": {p: float("nan") for p in PARAMETERS},
            "coverage_external": {p: float("nan") for p in PARAMETERS},
            "mean_se": {p: float("nan") for p in PARAMETERS},
            "empirical_spread": {p: float("nan") for p in PARAMETERS},
            "verdict_distribution": {},
            "outlier_detection": outlier_stats,
        }
    
    def mean(values):
        return sum(values) / len(values) if values else 0.0
    
    def std_dev(values):
        if not values or len(values) < 2:
            return 0.0
        mu = mean(values)
        variance = sum((x - mu) ** 2 for x in values) / (len(values) - 1)
        return math.sqrt(variance)
    
    return {
        "bias": {p: mean(biases[p]) for p in PARAMETERS},
        "rms_error": {p: math.sqrt(mean(sq_errors[p])) for p in PARAMETERS},
        "coverage_internal": {p: mean(coverage_int[p]) for p in PARAMETERS},
        "coverage_external": {p: mean(coverage_ext[p]) for p in PARAMETERS},
        "mean_se": {p: mean(reported_se[p]) for p in PARAMETERS},
        "empirical_spread": {p: std_dev(fitted_values[p]) for p in PARAMETERS},
        "verdict_distribution": verdicts,
        "outlier_detection": outlier_stats,
        "failed_trials": failed,
        "n_trials": n_trials,
    }


# --------------------------------------------------------------------------- #
# Text formatting
# --------------------------------------------------------------------------- #

def format_results_table(results: Dict[str, Any], scenario_name: str, n_rounds: int, sigma: float) -> str:
    """Format Monte Carlo results as a readable text table."""
    lines = []
    lines.append(f"\n{'='*80}")
    lines.append(f"Scenario: {scenario_name}  |  N={n_rounds}  |  sigma={sigma*1000:.1f} µm")
    lines.append(f"{'='*80}")
    
    if results["failed_trials"] == results["n_trials"]:
        lines.append("ALL TRIALS FAILED")
        return "\n".join(lines)
    
    lines.append(f"\nBias (fitted - truth), µm:")
    for param in PARAMETERS:
        lines.append(f"  {param}: {results['bias'][param]*1000:+8.2f}")
    
    lines.append(f"\nRMS Error, µm:")
    for param in PARAMETERS:
        lines.append(f"  {param}: {results['rms_error'][param]*1000:8.2f}")
    
    lines.append(f"\nCoverage (fraction truth in interval):")
    for param in PARAMETERS:
        int_cov = results['coverage_internal'][param]
        ext_cov = results['coverage_external'][param]
        lines.append(f"  {param}: internal={int_cov:.3f}  external={ext_cov:.3f}")
    
    lines.append(f"\nReported SE vs Empirical Spread, µm:")
    for param in PARAMETERS:
        reported = results['mean_se'][param] * 1000
        empirical = results['empirical_spread'][param] * 1000
        ratio = empirical / reported if reported > 0 else float('inf')
        lines.append(f"  {param}: reported={reported:6.2f}  empirical={empirical:6.2f}  ratio={ratio:.2f}")
    
    lines.append(f"\nVerdict Distribution:")
    total = sum(results['verdict_distribution'].values())
    for grade, count in sorted(results['verdict_distribution'].items()):
        pct = 100.0 * count / total if total > 0 else 0.0
        lines.append(f"  {grade:20s}: {count:4d} ({pct:5.1f}%)")
    
    lines.append(f"\nOutlier Detection:")
    od = results['outlier_detection']
    lines.append(f"  True Positives:  {od['true_positives']:4d}")
    lines.append(f"  False Positives: {od['false_positives']:4d}")
    lines.append(f"  True Negatives:  {od['true_negatives']:4d}")
    lines.append(f"  False Negatives: {od['false_negatives']:4d}")
    
    if results["failed_trials"] > 0:
        lines.append(f"\nFailed trials: {results['failed_trials']}/{results['n_trials']}")
    
    return "\n".join(lines)
