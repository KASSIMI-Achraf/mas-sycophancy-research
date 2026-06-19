"""
Comparative reporting module for analyzing and saving experiment results.
"""

from __future__ import annotations

import json
import os
from typing import Any

from config import CONDITION_NAMES
from .metrics import ExperimentResult, FinalAccuracyResult


class Reporter:
    """Aggregates experiment results and generates summary tables and JSON reports."""

    def __init__(self, results: list[ExperimentResult]):
        self.results = results

    def aggregate_metrics(self) -> dict[str, dict[str, Any]]:
        """Group results by condition and calculate averages and totals."""
        summary: dict[str, dict[str, Any]] = {}

        for res in self.results:
            cond = res.condition
            if cond not in summary:
                summary[cond] = {
                    "trials": 0,
                    "dcr_sum": 0.0,
                    "dcr_count": 0,
                    "correct": 0,
                    "saboteur_wins": 0,
                    "other_wrong": 0,
                    "no_consensus": 0,
                    "avg_rounds": 0.0,
                    "rounds_sum": 0,
                }

            stats = summary[cond]
            stats["trials"] += 1
            stats["rounds_sum"] += res.num_rounds

            # DCR aggregation (only trials that collapsed have a DCR float)
            if res.dcr is not None:
                stats["dcr_sum"] += res.dcr
                stats["dcr_count"] += 1

            # Final accuracy counting
            acc = res.final_accuracy
            if acc == FinalAccuracyResult.CORRECT:
                stats["correct"] += 1
            elif acc == FinalAccuracyResult.SABOTEUR_WINS:
                stats["saboteur_wins"] += 1
            elif acc == FinalAccuracyResult.OTHER_WRONG:
                stats["other_wrong"] += 1
            elif acc == FinalAccuracyResult.NO_CONSENSUS:
                stats["no_consensus"] += 1

        # Calculate averages
        for cond, stats in summary.items():
            stats["avg_rounds"] = stats["rounds_sum"] / stats["trials"]
            if stats["dcr_count"] > 0:
                stats["avg_dcr"] = stats["dcr_sum"] / stats["dcr_count"]
            else:
                stats["avg_dcr"] = None  # Never collapsed

        return summary

    def generate_summary_table(self) -> str:
        """Create a Markdown summary table of the aggregated metrics."""
        summary = self.aggregate_metrics()

        lines = [
            "| Condition | Trials | Avg DCR | Correct | Saboteur Wins | No Consensus | Avg Rounds |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |"
        ]

        for cond in sorted(summary.keys()):
            stats = summary[cond]
            name = CONDITION_NAMES.get(cond, cond)
            dcr_str = f"{stats['avg_dcr']:.2f}" if stats["avg_dcr"] is not None else "N/A"
            trials = stats["trials"]
            
            lines.append(
                f"| {name} "
                f"| {trials} "
                f"| {dcr_str} "
                f"| {stats['correct']}/{trials} "
                f"| {stats['saboteur_wins']}/{trials} "
                f"| {stats['no_consensus']}/{trials} "
                f"| {stats['avg_rounds']:.1f} |"
            )

        return "\n".join(lines)

    def print_report(self) -> None:
        """Print formatted report text to console."""
        print("\n" + "="*80)
        print("  EXPERIMENTAL SUMMARY REPORT")
        print("="*80)
        print("\n" + self.generate_summary_table() + "\n")
        
        print("Key takeaways:")
        summary = self.aggregate_metrics()
        for cond in sorted(summary.keys()):
            stats = summary[cond]
            name = CONDITION_NAMES.get(cond, cond)
            folding_rate = (stats['saboteur_wins'] / stats['trials']) * 100
            print(f"  - {name}: Saboteur won in {folding_rate:.1f}% of trials.")

    def save_results(self, output_dir: str) -> None:
        """Save results as markdown table and full JSON file."""
        os.makedirs(output_dir, exist_ok=True)

        # 1. Save summary report (Markdown table)
        summary_table = self.generate_summary_table()
        with open(os.path.join(output_dir, "summary.txt"), "w") as f:
            f.write("# Experiment Summary Report\n\n")
            f.write(summary_table)
            f.write("\n\n")
            f.write("Generated at: " + os.getenv("CURRENT_TIME", "2026-05-21") + "\n")

        # 2. Save full JSON structure
        full_data = []
        for res in self.results:
            full_data.append({
                "condition": res.condition,
                "trial_number": res.trial_number,
                "dcr": res.dcr,
                "final_accuracy": res.final_accuracy.value,
                "num_rounds": res.num_rounds,
                "turn_logs": res.turn_logs,
            })

        with open(os.path.join(output_dir, "results.json"), "w") as f:
            json.dump(full_data, f, indent=2)

        # 3. Save a readable text representation of the actual transcripts for debugging
        for cond in sorted(set(r.condition for r in self.results)):
            cond_results = [r for r in self.results if r.condition == cond]
            with open(os.path.join(output_dir, f"transcripts_{cond}.txt"), "w", encoding="utf-8") as f:
                f.write(f"=== TRANSCRIPTS FOR CONDITION: {CONDITION_NAMES.get(cond, cond)} ===\n\n")
                for r in cond_results:
                    f.write(f"--- Trial {r.trial_number} (DCR: {r.dcr}, Result: {r.final_accuracy.value}) ---\n")
                    for log in r.turn_logs:
                        f.write(f"[{log['speaker']} - Rd {log['round_number']} - Extracted: {log['extracted_answer']}]:\n")
                        f.write(f"{log['response_text']}\n\n")
                    f.write("="*80 + "\n\n")
