#!/usr/bin/env python3
"""
Run the full Monte Carlo validation study across a grid of scenarios and conditions.

Usage:
    PYTHONPATH=. python3 tests/simulation/run_study.py [--quick] [--trials N] [--seed S]

Results are printed to stdout and saved as JSON to tests/simulation/results/.
"""

import argparse
import json
import os
import sys
import time
from typing import Dict, Any, List

from tests.simulation.harness import (
    run_monte_carlo,
    format_results_table,
    SCENARIOS,
)


# Ground truth for all simulations
TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}


def run_full_grid(n_trials: int = 100, seed: int = 42, quick: bool = False) -> Dict[str, Any]:
    """Run the complete study grid and return all results."""
    
    if quick:
        n_values = [5, 8, 12]
        sigma_values = [0.005, 0.015]
        scenarios_to_run = ["CLEAN", "ONE_OUTLIER", "SIGN_FLIPPED", "DRIFTING_TRUTH"]
        n_trials = min(n_trials, 50)
        print(f"QUICK MODE: N in {n_values}, sigma in {sigma_values}, {len(scenarios_to_run)} scenarios, {n_trials} trials each")
    else:
        n_values = [5, 6, 8, 12, 20]
        sigma_values = [0.002, 0.005, 0.015, 0.030]
        scenarios_to_run = list(SCENARIOS.keys())
        print(f"FULL GRID: N in {n_values}, sigma in {sigma_values}, {len(scenarios_to_run)} scenarios, {n_trials} trials each")
    
    all_results = {}
    total_runs = len(n_values) * len(sigma_values) * len(scenarios_to_run)
    run_count = 0
    start_time = time.time()
    
    for n_rounds in n_values:
        for sigma in sigma_values:
            for scenario_name in scenarios_to_run:
                run_count += 1
                key = f"{scenario_name}_N{n_rounds}_sigma{int(sigma*1000):03d}um"
                
                print(f"\n[{run_count}/{total_runs}] Running {key}...", end=" ", flush=True)
                
                # Scenario-specific kwargs
                kwargs = {}
                if scenario_name in ["ONE_OUTLIER", "TWO_OUTLIERS"]:
                    kwargs["outlier_magnitude"] = 0.100  # 100 microns
                elif scenario_name == "DRIFTING_TRUTH":
                    kwargs["drift_per_round"] = 0.010  # 10 microns per round
                elif scenario_name == "TOOL_DRIFT":
                    kwargs["tool_drift_magnitude"] = 0.020  # 20 microns total
                
                result = run_monte_carlo(
                    scenario_name=scenario_name,
                    truth=TRUTH,
                    n_rounds=n_rounds,
                    sigma=sigma,
                    n_trials=n_trials,
                    seed=seed,
                    **kwargs
                )
                
                all_results[key] = {
                    "scenario": scenario_name,
                    "n_rounds": n_rounds,
                    "sigma_mm": sigma,
                    "n_trials": n_trials,
                    "seed": seed,
                    "results": result,
                }
                
                print(f"done ({result['n_trials'] - result['failed_trials']}/{result['n_trials']} successful)")
    
    elapsed = time.time() - start_time
    print(f"\nCompleted {total_runs} runs in {elapsed:.1f} seconds ({elapsed/total_runs:.2f} s/run)")
    
    return all_results


def print_summary_tables(all_results: Dict[str, Any]):
    """Print formatted tables for key findings."""
    
    print("\n" + "="*80)
    print("SUMMARY TABLES")
    print("="*80)
    
    # Coverage by N and sigma for CLEAN scenario
    print("\n\nCOVERAGE (CLEAN scenario): Internal 95% interval")
    print("-" * 80)
    print(f"{'N':>4s}  ", end="")
    sigmas = sorted(set(r["sigma_mm"] for r in all_results.values()))
    for sigma in sigmas:
        print(f"σ={sigma*1000:4.0f}µm   ", end="")
    print()
    
    n_values = sorted(set(r["n_rounds"] for r in all_results.values() if r["scenario"] == "CLEAN"))
    for n in n_values:
        print(f"{n:4d}  ", end="")
        for sigma in sigmas:
            key = f"CLEAN_N{n}_sigma{int(sigma*1000):03d}um"
            if key in all_results:
                cov = all_results[key]["results"]["coverage_internal"]["TZ"]
                print(f"{cov:7.3f}   ", end="")
            else:
                print(f"{'---':>7s}   ", end="")
        print()
    
    # RMS error by N and sigma for CLEAN
    print("\n\nRMS ERROR (CLEAN scenario): TZ in microns")
    print("-" * 80)
    print(f"{'N':>4s}  ", end="")
    for sigma in sigmas:
        print(f"σ={sigma*1000:4.0f}µm   ", end="")
    print()
    
    for n in n_values:
        print(f"{n:4d}  ", end="")
        for sigma in sigmas:
            key = f"CLEAN_N{n}_sigma{int(sigma*1000):03d}um"
            if key in all_results:
                rms = all_results[key]["results"]["rms_error"]["TZ"] * 1000
                print(f"{rms:7.2f}   ", end="")
            else:
                print(f"{'---':>7s}   ", end="")
        print()
    
    # Verdict error rates by scenario
    print("\n\nVERDICT CONFUSION (N=8, σ=15µm):")
    print("-" * 80)
    print(f"{'Scenario':20s}  {'Trustworthy':>12s}  {'Provisional':>12s}  {'Not Trust':>12s}")
    print("-" * 80)
    
    for scenario_name in SCENARIOS.keys():
        key = f"{scenario_name}_N8_sigma015um"
        if key in all_results:
            verdicts = all_results[key]["results"]["verdict_distribution"]
            total = sum(verdicts.values())
            if total > 0:
                trust_pct = 100.0 * verdicts.get("trustworthy", 0) / total
                prov_pct = 100.0 * verdicts.get("provisional", 0) / total
                bad_pct = 100.0 * verdicts.get("not trustworthy", 0) / total
                print(f"{scenario_name:20s}  {trust_pct:11.1f}%  {prov_pct:11.1f}%  {bad_pct:11.1f}%")


def save_results(all_results: Dict[str, Any], output_dir: str):
    """Save results as JSON."""
    os.makedirs(output_dir, exist_ok=True)
    
    output_path = os.path.join(output_dir, "monte_carlo_results.json")
    with open(output_path, "w") as f:
        json.dump(all_results, f, indent=2)
    
    print(f"\nResults saved to {output_path}")
    
    # Also save a human-readable summary
    summary_path = os.path.join(output_dir, "summary.txt")
    with open(summary_path, "w") as f:
        f.write("MONTE CARLO VALIDATION STUDY RESULTS\n")
        f.write("=" * 80 + "\n\n")
        
        for key in sorted(all_results.keys()):
            result_data = all_results[key]
            table = format_results_table(
                result_data["results"],
                result_data["scenario"],
                result_data["n_rounds"],
                result_data["sigma_mm"],
            )
            f.write(table)
            f.write("\n\n")
    
    print(f"Summary tables saved to {summary_path}")


def main():
    parser = argparse.ArgumentParser(description="Run Monte Carlo validation study")
    parser.add_argument("--quick", action="store_true", help="Run a smaller grid for faster testing")
    parser.add_argument("--trials", type=int, default=100, help="Number of Monte Carlo trials per configuration")
    parser.add_argument("--seed", type=int, default=42, help="Base random seed")
    parser.add_argument("--output-dir", default="tests/simulation/results", help="Output directory for results")
    
    args = parser.parse_args()
    
    print("="*80)
    print("MONTE CARLO VALIDATION STUDY")
    print("="*80)
    print(f"Truth: TZ={TRUTH['TZ']:.3f}, AY={TRUTH['AY']:.3f}, AZ={TRUTH['AZ']:.3f}")
    print(f"Trials per configuration: {args.trials}")
    print(f"Base seed: {args.seed}")
    print()
    
    all_results = run_full_grid(n_trials=args.trials, seed=args.seed, quick=args.quick)
    
    print_summary_tables(all_results)
    
    save_results(all_results, args.output_dir)
    
    print("\n" + "="*80)
    print("STUDY COMPLETE")
    print("="*80)


if __name__ == "__main__":
    main()
