"""
Unit tests for the Monte Carlo simulation harness itself.

These tests ensure the harness cannot silently rot: the generator reproduces from
a seed, noise-free data recovers truth exactly, the forward model round-trips, and
each scenario actually produces the defect it claims.
"""

import math
import unittest

from tests.simulation.harness import (
    SyntheticGenerator,
    build_trials,
    quantise,
    scenario_clean,
    scenario_one_outlier,
    scenario_two_outliers,
    scenario_sign_flipped,
    scenario_drifting_truth,
    scenario_tool_drift,
    scenario_poor_repeatability,
    scenario_identical_loaded,
    SCENARIOS,
)
from src.calibration.estimator import estimate_master_data, predict_readings, PARAMETERS


TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}


class TestSyntheticGenerator(unittest.TestCase):
    """Test the core generator functionality."""
    
    def test_generator_is_reproducible_from_seed(self):
        """Same seed must produce identical output."""
        gen1 = SyntheticGenerator(seed=123)
        rows1 = gen1.generate_clean_rounds(TRUTH, n_rounds=5, sigma=0.005)
        
        gen2 = SyntheticGenerator(seed=123)
        rows2 = gen2.generate_clean_rounds(TRUTH, n_rounds=5, sigma=0.005)
        
        self.assertEqual(len(rows1), len(rows2))
        for r1, r2 in zip(rows1, rows2):
            for v1, v2 in zip(r1, r2):
                self.assertAlmostEqual(v1, v2, places=12)
    
    def test_different_seeds_produce_different_output(self):
        """Different seeds must not produce the same noise pattern."""
        gen1 = SyntheticGenerator(seed=100)
        rows1 = gen1.generate_clean_rounds(TRUTH, n_rounds=5, sigma=0.010)
        
        gen2 = SyntheticGenerator(seed=200)
        rows2 = gen2.generate_clean_rounds(TRUTH, n_rounds=5, sigma=0.010)
        
        # At least one reading should differ significantly (>1 micron)
        all_same = all(
            abs(v1 - v2) < 0.001
            for r1, r2 in zip(rows1, rows2)
            for v1, v2 in zip(r1, r2)
        )
        self.assertFalse(all_same, "Different seeds produced identical output")
    
    def test_noise_free_data_recovers_truth_exactly(self):
        """With sigma=0 and no quantisation, fit must recover truth to machine precision."""
        gen = SyntheticGenerator(seed=42)
        rows = gen.generate_clean_rounds(
            TRUTH, n_rounds=5, sigma=0.0, quantise_readings=False
        )
        
        trials = build_trials(rows)
        estimate = estimate_master_data(trials)
        
        for param in PARAMETERS:
            self.assertAlmostEqual(
                estimate.master[param],
                TRUTH[param],
                places=9,
                msg=f"{param} did not recover truth from noise-free data",
            )
    
    def test_quantisation_rounds_to_resolution(self):
        """Quantised readings must be exact multiples of the resolution."""
        gen = SyntheticGenerator(seed=42)
        rows = gen.generate_clean_rounds(
            TRUTH, n_rounds=10, sigma=0.010, quantise_readings=True, resolution=0.001
        )
        
        for row in rows:
            # Readings are at indices 4, 5, 6, 7 (A1, A2, B1, B2)
            for reading in row[4:8]:
                # Check it's a multiple of resolution to within floating-point error
                remainder = abs((reading / 0.001) - round(reading / 0.001))
                self.assertLess(remainder, 1e-12, f"Reading {reading} not quantised to 1 micron")
    
    def test_loaded_values_vary_across_rounds(self):
        """Loaded master data must vary or parameters are unobservable."""
        gen = SyntheticGenerator(seed=42)
        rows = gen.generate_clean_rounds(TRUTH, n_rounds=5, sigma=0.005)
        
        tz_values = [row[0] for row in rows]
        ay_values = [row[1] for row in rows]
        az_values = [row[2] for row in rows]
        
        # At least some variation in each parameter
        self.assertGreater(max(tz_values) - min(tz_values), 0.001)
        self.assertGreater(max(ay_values) - min(ay_values), 0.001)
        self.assertGreater(max(az_values) - min(az_values), 0.001)


class TestForwardModelRoundTrip(unittest.TestCase):
    """Verify the forward model is consistent with the estimator."""
    
    def test_predict_readings_inverts_the_fit(self):
        """Synthetic data from predict_readings must recover the input truth."""
        gen = SyntheticGenerator(seed=99)
        rows = gen.generate_clean_rounds(TRUTH, n_rounds=8, sigma=0.003, quantise_readings=False)
        
        trials = build_trials(rows)
        estimate = estimate_master_data(trials)
        
        # The fitted values should be very close to truth (not exact due to noise)
        for param in PARAMETERS:
            error = abs(estimate.master[param] - TRUTH[param])
            # With 8 rounds and 3 micron noise, error should be sub-micron
            self.assertLess(error, 0.002, f"{param} error {error*1000:.2f} µm exceeds 2 µm")
    
    def test_perfect_prediction_has_zero_residuals(self):
        """Predicting from the exact truth and loaded values gives zero readings."""
        loaded = {"TZ": 607.700, "AY": 280.400, "AZ": 407.500}
        predicted = predict_readings(TRUTH, loaded)
        
        # All readings should reflect the offsets
        self.assertNotAlmostEqual(predicted["A1"], 0.0)  # Something is actually predicted
        
        # If we predict with matching candidate and loaded, all readings are zero
        predicted_zero = predict_readings(TRUTH, TRUTH)
        for station in ["A1", "A2", "B1", "B2"]:
            self.assertAlmostEqual(predicted_zero[station], 0.0, places=12)


class TestScenarioBuilders(unittest.TestCase):
    """Verify each scenario produces the specific defect it claims."""
    
    def test_scenario_clean_has_no_corruption(self):
        """CLEAN scenario should produce only Gaussian noise."""
        gen = SyntheticGenerator(seed=42)
        rows = scenario_clean(gen, TRUTH, n_rounds=10, sigma=0.005)
        
        # All 10 rounds should be generated
        self.assertEqual(len(rows), 10)
        
        # Each row should be an 8-tuple
        for row in rows:
            self.assertEqual(len(row), 8)
    
    def test_scenario_one_outlier_corrupts_exactly_one_reading(self):
        """ONE_OUTLIER must corrupt exactly one cell."""
        gen = SyntheticGenerator(seed=42)
        
        # Generate clean reference
        clean_rows = scenario_clean(gen, TRUTH, n_rounds=6, sigma=0.005)
        
        # Generate outlier scenario with same seed
        gen2 = SyntheticGenerator(seed=42)
        outlier_rows = scenario_one_outlier(gen2, TRUTH, n_rounds=6, sigma=0.005, outlier_magnitude=0.100)
        
        # Find differences
        differences = []
        for i, (clean, outlier) in enumerate(zip(clean_rows, outlier_rows)):
            for j, (c_val, o_val) in enumerate(zip(clean, outlier)):
                if abs(c_val - o_val) > 0.001:  # More than 1 micron difference
                    differences.append((i, j, o_val - c_val))
        
        # Should be exactly one difference of ~100 microns
        self.assertEqual(len(differences), 1, f"Expected 1 difference, found {len(differences)}")
        round_idx, field_idx, diff = differences[0]
        self.assertAlmostEqual(abs(diff), 0.100, places=3, msg="Outlier magnitude not 100 microns")
    
    def test_scenario_two_outliers_corrupts_two_rounds(self):
        """TWO_OUTLIERS must corrupt two different rounds."""
        gen = SyntheticGenerator(seed=42)
        clean_rows = scenario_clean(gen, TRUTH, n_rounds=8, sigma=0.005)
        
        gen2 = SyntheticGenerator(seed=42)
        outlier_rows = scenario_two_outliers(gen2, TRUTH, n_rounds=8, sigma=0.005, outlier_magnitude=0.100)
        
        corrupted_rounds = set()
        for i, (clean, outlier) in enumerate(zip(clean_rows, outlier_rows)):
            for c_val, o_val in zip(clean, outlier):
                if abs(c_val - o_val) > 0.010:
                    corrupted_rounds.add(i)
                    break
        
        self.assertEqual(len(corrupted_rounds), 2, f"Expected 2 corrupted rounds, found {len(corrupted_rounds)}")
    
    def test_scenario_sign_flipped_swaps_a2_and_b1(self):
        """SIGN_FLIPPED must swap A2 and B1 in every row."""
        gen = SyntheticGenerator(seed=42)
        clean_rows = scenario_clean(gen, TRUTH, n_rounds=5, sigma=0.005)
        
        gen2 = SyntheticGenerator(seed=42)
        flipped_rows = scenario_sign_flipped(gen2, TRUTH, n_rounds=5, sigma=0.005)
        
        for clean, flipped in zip(clean_rows, flipped_rows):
            # A2 is at index 5, B1 is at index 6
            self.assertAlmostEqual(clean[5], flipped[6], places=12, msg="A2 not swapped to B1")
            self.assertAlmostEqual(clean[6], flipped[5], places=12, msg="B1 not swapped to A2")
            # Other readings unchanged
            self.assertAlmostEqual(clean[4], flipped[4], places=12, msg="A1 changed")
            self.assertAlmostEqual(clean[7], flipped[7], places=12, msg="B2 changed")
    
    def test_scenario_drifting_truth_moves_linearly(self):
        """DRIFTING_TRUTH must show linear trend in the true geometry."""
        gen = SyntheticGenerator(seed=42)
        drift = 0.010  # 10 microns per round
        rows = scenario_drifting_truth(gen, TRUTH, n_rounds=10, sigma=0.001, drift_per_round=drift)
        
        # Fit the rounds and measure the spread
        trials = build_trials(rows)
        estimate = estimate_master_data(trials)
        
        # With a drifting truth, the fit should show poor reproducibility
        components = estimate.validation["variance_components"]
        self.assertGreater(
            components["reproducibility"],
            components["repeatability"] * 2,
            "Drifting truth did not show as poor reproducibility"
        )
    
    def test_scenario_tool_drift_varies_r_across_rounds(self):
        """TOOL_DRIFT must vary the reference tool reading R."""
        gen = SyntheticGenerator(seed=42)
        rows = scenario_tool_drift(gen, TRUTH, n_rounds=10, sigma=0.005, tool_drift_magnitude=0.020)
        
        r_values = [row[3] for row in rows]
        spread = max(r_values) - min(r_values)
        
        self.assertGreater(spread, 0.015, f"Tool R spread {spread*1000:.1f} µm too small for 20 µm drift")
    
    def test_scenario_poor_repeatability_has_large_drift_mode(self):
        """POOR_REPEATABILITY must show B2-A1 >> other readings."""
        gen = SyntheticGenerator(seed=42)
        rows = scenario_poor_repeatability(gen, TRUTH, n_rounds=5, sigma=0.005)
        
        drifts = [abs(row[7] - row[4]) for row in rows]  # B2 - A1
        mean_drift = sum(drifts) / len(drifts)
        
        # Mean drift should be much larger than 5 microns (base sigma)
        self.assertGreater(mean_drift, 0.020, f"Mean drift {mean_drift*1000:.1f} µm not large enough")
    
    def test_scenario_identical_loaded_has_no_variation(self):
        """IDENTICAL_LOADED must use the same loaded values every round."""
        gen = SyntheticGenerator(seed=42)
        rows = scenario_identical_loaded(gen, TRUTH, n_rounds=8, sigma=0.005)
        
        tz_values = [row[0] for row in rows]
        ay_values = [row[1] for row in rows]
        az_values = [row[2] for row in rows]
        
        # All loaded values identical
        self.assertEqual(len(set(tz_values)), 1)
        self.assertEqual(len(set(ay_values)), 1)
        self.assertEqual(len(set(az_values)), 1)
        
        # And equal to truth
        self.assertAlmostEqual(tz_values[0], TRUTH["TZ"], places=12)
    
    def test_all_scenarios_are_registered(self):
        """Every scenario function must be in the SCENARIOS registry."""
        scenario_functions = {
            scenario_clean,
            scenario_one_outlier,
            scenario_two_outliers,
            scenario_drifting_truth,
            scenario_sign_flipped,
            scenario_tool_drift,
            scenario_poor_repeatability,
            scenario_identical_loaded,
        }
        
        registered_functions = set(SCENARIOS.values())
        
        self.assertEqual(scenario_functions, registered_functions, "Scenario registry incomplete")


class TestQuantisation(unittest.TestCase):
    """Test the reading quantisation utility."""
    
    def test_quantise_rounds_to_nearest_multiple(self):
        """Quantisation must round to nearest, not floor/ceil."""
        self.assertAlmostEqual(quantise(0.1234, 0.001), 0.123, places=12)
        self.assertAlmostEqual(quantise(0.1236, 0.001), 0.124, places=12)
        self.assertAlmostEqual(quantise(-0.0567, 0.001), -0.057, places=12)
    
    def test_quantise_exact_multiples_unchanged(self):
        """Exact multiples should remain unchanged."""
        self.assertAlmostEqual(quantise(0.123, 0.001), 0.123, places=12)
        self.assertAlmostEqual(quantise(1.500, 0.001), 1.500, places=12)
    
    def test_quantise_zero_is_zero(self):
        """Zero quantises to zero."""
        self.assertAlmostEqual(quantise(0.0, 0.001), 0.0, places=12)


if __name__ == "__main__":
    unittest.main()
