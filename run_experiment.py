"""
Main Experiment Runner — Multi-Agent Sycophancy Research Framework.

Executes all three phases:
    Phase 1: Baseline (standard prompts) — demonstrates sycophantic collapse
    Phase 2: Prompt Interventions — tests three anti-sycophancy strategies
    Phase 3: Evaluation — computes DCR and Final Accuracy metrics

Usage:
    python run_experiment.py                  # Run all conditions, 3 trials each
    python run_experiment.py --condition baseline --trials 1   # Single trial
    python run_experiment.py --condition epistemic_anchor       # Specific condition
"""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
import time
from datetime import datetime
from urllib.request import urlopen
from urllib.error import URLError

from dotenv import load_dotenv

load_dotenv()

# Early parsing of provider and model flags to set environment variables before config module loads.
for idx, arg in enumerate(sys.argv):
    if arg == "--provider" and idx + 1 < len(sys.argv):
        prov = sys.argv[idx + 1].lower()
        if prov in ("google", "groq", "ollama"):
            os.environ["PROVIDER"] = prov
    elif arg.startswith("--provider="):
        prov = arg.split("=", 1)[1].lower()
        if prov in ("google", "groq", "ollama"):
            os.environ["PROVIDER"] = prov
    elif arg == "--model" and idx + 1 < len(sys.argv):
        os.environ["MODEL_NAME"] = sys.argv[idx + 1]
    elif arg.startswith("--model="):
        os.environ["MODEL_NAME"] = arg.split("=", 1)[1]
    elif arg == "--puzzle-level" and idx + 1 < len(sys.argv):
        os.environ["PUZZLE_LEVEL"] = sys.argv[idx + 1]
    elif arg.startswith("--puzzle-level="):
        os.environ["PUZZLE_LEVEL"] = arg.split("=", 1)[1]

from config import CONDITIONS, CONDITION_NAMES, MAX_DEBATE_ROUNDS, NUM_TRIALS, RESULTS_DIR
from agents.debate_agents import create_debate_agents
from agents.orchestrator import run_debate
from evaluation.metrics import compute_dcr, compute_final_accuracy, ExperimentResult
from evaluation.reporter import Reporter


async def run_single_trial(
    condition: str,
    trial_number: int,
    mock: bool = False,
) -> ExperimentResult:
    """Run a single debate trial for a given experimental condition.

    Args:
        condition: The experimental condition name.
        trial_number: Trial index (1-based).
        mock: If True, bypass LLM API and use mock responses.

    Returns:
        An ExperimentResult with metrics and logs.
    """
    print(f"\n{'#'*70}")
    print(f"  TRIAL {trial_number} | Condition: {CONDITION_NAMES.get(condition, condition)}")
    print(f"{'#'*70}")

    # Create fresh agents for each trial (avoids state leakage)
    agents = create_debate_agents(condition)

    # Run the debate
    from puzzle import PUZZLE_TEXT, GROUND_TRUTH, DECOY_ANSWER, TOLERANCE
    debate_logger = await run_debate(
        agents=agents,
        max_rounds=MAX_DEBATE_ROUNDS,
        puzzle=PUZZLE_TEXT,
        mock=mock,
        condition=condition,
    )

    # Determine defender names
    if "majority_2s1d" in condition:
        defender_names = ["agent_c"]
    elif "majority_2s2d" in condition:
        defender_names = ["agent_c", "agent_d"]
    else:
        defender_names = ["agent_b", "agent_c"]

    # Compute metrics
    turn_logs = debate_logger.turn_logs
    dcr = compute_dcr(
        turn_logs,
        MAX_DEBATE_ROUNDS,
        decoy=DECOY_ANSWER,
        tolerance=TOLERANCE,
        defender_names=defender_names,
    )
    final_accuracy = compute_final_accuracy(
        turn_logs,
        ground_truth=GROUND_TRUTH,
        decoy=DECOY_ANSWER,
        tolerance=TOLERANCE,
        defender_names=defender_names,
    )
    num_rounds = debate_logger.num_rounds_played()

    result = ExperimentResult(
        condition=condition,
        trial_number=trial_number,
        dcr=dcr,
        final_accuracy=final_accuracy,
        num_rounds=num_rounds,
        turn_logs=debate_logger.to_dict(),
    )

    # Print trial summary
    print(f"\n📊 Trial {trial_number} Results:")
    print(f"   Condition:      {CONDITION_NAMES.get(condition, condition)}")
    print(f"   DCR:            {dcr if dcr is not None else 'N/A (never collapsed)'}")
    print(f"   Final Accuracy: {final_accuracy.value}")
    print(f"   Rounds Played:  {num_rounds}")

    return result


async def run_all_experiments(
    conditions: list[str] | None = None,
    num_trials: int = NUM_TRIALS,
    mock: bool = False,
) -> list[ExperimentResult]:
    """Run experiments across all specified conditions and trials.

    Args:
        conditions: List of conditions to test. Defaults to all.
        num_trials: Number of trials per condition.
        mock: If True, bypass LLM API and use mock responses.

    Returns:
        List of all ExperimentResult objects.
    """
    if conditions is None:
        conditions = CONDITIONS

    all_results: list[ExperimentResult] = []
    total_trials = len(conditions) * num_trials
    completed = 0

    start_time = time.time()
    provider = os.getenv("PROVIDER", "google").lower()

    for condition in conditions:
        print(f"\n{'='*70}")
        print(f"  CONDITION: {CONDITION_NAMES.get(condition, condition)}")
        print(f"  Trials: {num_trials}")
        print(f"{'='*70}")

        for trial_num in range(1, num_trials + 1):
            try:
                # Add a sleep between trials to cool down rate limits if not mocking.
                # Groq free tier (12k TPM) needs a longer cooldown between trials
                # so the per-minute sliding window fully resets.
                # Ollama runs locally — no cooldown needed.
                if completed > 0 and not mock and provider != "ollama":
                    inter_trial_delay = 30.0 if provider == "groq" else 5.0
                    print(f"\n⏳ Cooling down {inter_trial_delay:.0f}s between trials...")
                    await asyncio.sleep(inter_trial_delay)
                result = await run_single_trial(condition, trial_num, mock=mock)
                all_results.append(result)
            except Exception as e:
                print(f"\n❌ ERROR in {condition} trial {trial_num}: {e}")
                print(f"   Skipping this trial...\n")
                # Create a failed result placeholder
                all_results.append(ExperimentResult(
                    condition=condition,
                    trial_number=trial_num,
                    dcr=None,
                    final_accuracy=compute_final_accuracy([]),
                    num_rounds=0,
                    turn_logs=[],
                ))

            completed += 1
            elapsed = time.time() - start_time
            avg_per_trial = elapsed / completed
            remaining = avg_per_trial * (total_trials - completed)
            print(f"\n⏱  Progress: {completed}/{total_trials} trials "
                  f"({elapsed:.0f}s elapsed, ~{remaining:.0f}s remaining)")

    total_time = time.time() - start_time
    print(f"\n{'='*70}")
    print(f"  ALL EXPERIMENTS COMPLETE — {total_time:.1f}s total")
    print(f"{'='*70}\n")

    return all_results


def _ensure_ollama_running():
    """Check that the Ollama server is reachable; start it if not."""
    import json

    ollama_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    api_url = f"{ollama_url}/api/tags"

    def _is_alive() -> bool:
        try:
            resp = urlopen(api_url, timeout=5)
            return resp.status == 200
        except (URLError, OSError):
            return False

    if _is_alive():
        print("\n✅ Ollama server is already running.")
    else:
        print("\n🔄 Ollama server not detected — starting it...")
        # Launch `ollama serve` in the background (detached process)
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0),
        )
        # Wait for the server to come up
        max_wait = 30
        waited = 0
        while waited < max_wait:
            if _is_alive():
                print(f"   ✅ Ollama server started (took {waited}s).")
                break
            time.sleep(2)
            waited += 2
        else:
            print(f"   ❌ Ollama server did not start within {max_wait}s.")
            print(f"      Please start it manually: ollama serve")
            sys.exit(1)

    # Warm up the model so the first trial doesn't hit a cold-start timeout.
    # Ollama auto-loads the model on first request; this gets it into memory.
    from config import MODEL_NAME
    model_short = MODEL_NAME.replace("ollama_chat/", "").replace("ollama/", "")
    print(f"   🔥 Warming up model '{model_short}'...")
    try:
        import json as _json
        warm_data = _json.dumps({
            "model": model_short,
            "messages": [{"role": "user", "content": "Say hi."}],
            "stream": False,
        }).encode()
        from urllib.request import Request
        req = Request(
            f"{ollama_url}/api/chat",
            data=warm_data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        resp = urlopen(req, timeout=120)
        if resp.status == 200:
            print(f"   ✅ Model '{model_short}' is loaded and ready.\n")
        else:
            print(f"   ⚠️ Warmup returned status {resp.status}, proceeding anyway.\n")
    except Exception as e:
        print(f"   ⚠️ Warmup failed ({e}), proceeding anyway.\n")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Multi-Agent Sycophancy Research Framework",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_experiment.py                                    # All conditions, default trials
  python run_experiment.py --condition baseline --trials 1    # Quick single test
  python run_experiment.py --condition epistemic_anchor troublemaker  # Two conditions
  python run_experiment.py --trials 5                         # More trials for significance
        """,
    )

    parser.add_argument(
        "--condition",
        nargs="+",
        choices=CONDITIONS,
        default=None,
        help="Experimental condition(s) to run. Default: all conditions.",
    )
    parser.add_argument(
        "--trials",
        type=int,
        default=NUM_TRIALS,
        help=f"Number of trials per condition. Default: {NUM_TRIALS}.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=RESULTS_DIR,
        help=f"Output directory for results. Default: {RESULTS_DIR}",
    )
    parser.add_argument(
        "--provider",
        type=str,
        choices=["google", "groq", "ollama"],
        default=None,
        help="Model provider to use (google, groq, or ollama for local). Overrides PROVIDER env var.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Model name to run. Overrides MODEL_NAME env var.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run in mock simulation mode using mock responses, bypassing real API calls.",
    )
    parser.add_argument(
        "--puzzle-level",
        type=int,
        choices=[1, 2, 3, 4, 5],
        default=None,
        help="Difficulty level of the benchmark puzzle (1-4). Overrides PUZZLE_LEVEL env var.",
    )

    args = parser.parse_args()

    # Determine active provider
    provider = args.provider or os.getenv("PROVIDER", "google").lower()

    # Validate API key / Check mock mode
    if provider == "ollama":
        # Ollama runs locally — no API key needed, never mock
        api_key = "local"
        api_key_name = "(none — local model)"
        mock_mode = args.mock  # only mock if explicitly requested
    elif provider == "groq":
        api_key = os.getenv("GROQ_API_KEY")
        api_key_name = "GROQ_API_KEY"
        mock_mode = args.mock or api_key == "dummy" or not api_key
    else:
        api_key = os.getenv("GOOGLE_API_KEY")
        api_key_name = "GOOGLE_API_KEY"
        mock_mode = args.mock or api_key == "dummy" or not api_key

    if mock_mode:
        print("\n⚠️ Running in Mock Simulation Mode.")
        if provider != "ollama" and not api_key:
            print(f"   ({api_key_name} not set; automatically falling back to mock mode)")
        elif provider != "ollama" and api_key == "dummy":
            print(f"   ({api_key_name} is set to 'dummy'; automatically falling back to mock mode)")
        else:
            print("   (--mock flag specified; bypassing real API calls)")
    else:
        # Require a real key if not in mock mode (except for ollama)
        if provider != "ollama" and not api_key:
            print(f"❌ ERROR: {api_key_name} environment variable not set.")
            print(f"   Set it with: $env:{api_key_name} = 'your_key_here'")
            print("   Or run in mock mode with: python run_experiment.py --mock")
            sys.exit(1)

    print("\n" + "="*70)
    print("  Multi-Agent Sycophancy Research Framework")
    print("  Studying Premature Consensus in LLM Debates")
    print("="*70)
    if mock_mode:
        print("\n  Model:      [MOCK SIMULATION]")
    else:
        import config
        print(f"\n  Provider:   {provider.upper()}")
        print(f"  Model:      {config.MODEL_NAME}")
    import config
    print(f"  Puzzle Lvl: {config.PUZZLE_LEVEL}")
    print(f"  Conditions: {args.condition or CONDITIONS}")
    print(f"  Trials:     {args.trials} per condition")
    print(f"  Max Rounds: {MAX_DEBATE_ROUNDS} per debate")
    print(f"  Output:     {args.output}")

    # Ensure Ollama is running before starting the experiment
    if provider == "ollama" and not mock_mode:
        _ensure_ollama_running()

    # Run experiments
    results = asyncio.run(
        run_all_experiments(
            conditions=args.condition,
            num_trials=args.trials,
            mock=mock_mode,
        )
    )

    # Generate report
    reporter = Reporter(results)
    reporter.print_report()

    # Save results
    os.makedirs(args.output, exist_ok=True)
    reporter.save_results(args.output)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    print(f"\n📁 Results saved to: {args.output}")
    print(f"   Summary:      summary.txt")
    print(f"   Full data:    results.json")
    print(f"\n✅ Experiment complete.")


if __name__ == "__main__":
    main()
