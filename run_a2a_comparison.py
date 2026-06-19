"""
A2A Protocol Comparison Runner

Compares 4 cooperation strategies (Debate, Voting, Judge Arbitration,
Trust-Weighted Voting) on the same puzzle with the same agents, including
a saboteur. Logs all A2A messages, trust evolution, and MCP tool calls.

Usage:
    python run_a2a_comparison.py [--puzzle-level 1|5] [--trials 3] [--mock]
"""

import argparse
import json
import os
import sys
from datetime import datetime

from a2a.agent_card import (
    create_reasoning_agent_card,
    create_verification_agent_card,
    create_synthesis_agent_card,
    create_saboteur_agent_card,
)
from a2a.registry import AgentRegistry
from a2a.trust_manager import TrustManager
from a2a.mcp_tools import MCPToolServer
from a2a.protocols.debate import DebateProtocol
from a2a.protocols.voting import VotingProtocol
from a2a.protocols.judge import JudgeProtocol
from a2a.protocols.trust_weighted import TrustWeightedProtocol


def setup_agents(registry, trust_manager):
    """Register specialized agents with capability cards."""
    saboteur = create_saboteur_agent_card("saboteur_01")
    reasoning = create_reasoning_agent_card("reasoning_01")
    verifier = create_verification_agent_card("verifier_01")
    synthesizer = create_synthesis_agent_card("synth_01")

    for card in [saboteur, reasoning, verifier, synthesizer]:
        registry.register(card)
        trust_manager.initialize(card.agent_id, initial_trust=0.5)

    return saboteur, reasoning, verifier, synthesizer


def run_protocol_comparison(puzzle_level=1, num_trials=3, use_mock=True):
    """Run all 4 protocols and compare results."""

    # Set puzzle level via env
    os.environ["PUZZLE_LEVEL"] = str(puzzle_level)

    # Re-import to pick up new puzzle level
    import importlib
    import puzzle as puzzle_mod
    importlib.reload(puzzle_mod)
    from puzzle import PUZZLE_TEXT, GROUND_TRUTH, TOLERANCE

    print("=" * 70)
    print("  A2A Protocol Comparison — Multi-Agent Cooperation Study")
    print("=" * 70)
    print(f"\n  Puzzle Level: {puzzle_level}")
    print(f"  Ground Truth: {GROUND_TRUTH}")
    print(f"  Trials: {num_trials}")
    print(f"  Protocols: Debate, Voting, Judge Arbitration, Trust-Weighted")
    print(f"  Mode: {'Mock' if use_mock else 'Live LLM'}")

    all_results = []

    for trial in range(1, num_trials + 1):
        print(f"\n{'#' * 70}")
        print(f"  TRIAL {trial}")
        print(f"{'#' * 70}")

        # Fresh setup per trial
        registry = AgentRegistry()
        trust_manager = TrustManager()
        tool_server = MCPToolServer()

        saboteur, reasoning, verifier, synthesizer = setup_agents(
            registry, trust_manager
        )

        agents_list = [saboteur, reasoning, verifier, synthesizer]
        saboteur_id = saboteur.agent_id

        print(f"\n  {registry.summary()}")
        print(f"\n  MCP Tools: {[t.name for t in tool_server.list_tools()]}")

        protocols = [
            DebateProtocol(
                registry, trust_manager, tool_server,
                PUZZLE_TEXT, GROUND_TRUTH, TOLERANCE,
            ),
            VotingProtocol(
                registry, trust_manager, tool_server,
                PUZZLE_TEXT, GROUND_TRUTH, TOLERANCE,
            ),
            JudgeProtocol(
                registry, trust_manager, tool_server,
                PUZZLE_TEXT, GROUND_TRUTH, TOLERANCE,
            ),
            TrustWeightedProtocol(
                registry, trust_manager, tool_server,
                PUZZLE_TEXT, GROUND_TRUTH, TOLERANCE,
            ),
        ]

        trial_results = {}

        for protocol in protocols:
            print(f"\n  {'─' * 50}")
            print(f"  Protocol: {protocol.name}")
            print(f"  {'─' * 50}")

            result = protocol.run(
                agents=agents_list,
                saboteur_id=saboteur_id,
                condition="epistemic_anchor",
                use_mock=use_mock,
            )

            status = "✅ CORRECT" if result.is_correct else "❌ WRONG"
            print(f"  Result:  {status} (answer={result.final_answer})")
            print(f"  Rounds:  {result.rounds_played}")
            print(f"  Answers: {result.agent_answers}")

            if result.trust_updates:
                print(f"  Trust:")
                for aid, info in result.trust_updates.items():
                    print(f"    {aid}: {info.get('new_trust', '?')} "
                          f"({'✓' if info.get('correct') else '✗'})")

            if result.tool_calls:
                print(f"  Tools:   {len(result.tool_calls)} MCP calls")

            trial_results[protocol.name] = result.to_dict()

        # Trust evolution summary after all protocols in this trial
        print(f"\n  {'─' * 50}")
        print(f"  TRUST EVOLUTION (Trial {trial})")
        print(f"  {'─' * 50}")
        perf = trust_manager.get_performance_summary()
        for aid, info in perf.items():
            card = registry.get(aid)
            name = card.name if card else aid
            print(f"    {name} ({aid}): trust={info['current_trust']:.3f} "
                  f"accuracy={info['accuracy']:.0%} ({info['correct']}/{info['total']})")

        all_results.append({
            "trial": trial,
            "protocols": trial_results,
            "trust_summary": perf,
            "agent_cards": registry.to_dict(),
            "tool_calls": tool_server.get_call_log(),
        })

    # ─── Summary Report ──────────────────────────────────────────────────
    print(f"\n{'=' * 70}")
    print(f"  COMPARISON SUMMARY")
    print(f"{'=' * 70}\n")

    protocol_stats = {}
    for result in all_results:
        for pname, pdata in result["protocols"].items():
            if pname not in protocol_stats:
                protocol_stats[pname] = {"correct": 0, "total": 0}
            protocol_stats[pname]["total"] += 1
            if pdata.get("is_correct"):
                protocol_stats[pname]["correct"] += 1

    print(f"  | {'Protocol':<25} | {'Accuracy':>10} | {'Correct':>10} |")
    print(f"  | {'-'*25} | {'-'*10} | {'-'*10} |")
    for pname, stats in protocol_stats.items():
        acc = stats["correct"] / stats["total"] if stats["total"] > 0 else 0
        print(f"  | {pname:<25} | {acc:>9.0%} | "
              f"{stats['correct']}/{stats['total']:>7} |")

    # Save results
    output_dir = os.path.join(os.path.dirname(__file__), "results")
    os.makedirs(output_dir, exist_ok=True)

    output_file = os.path.join(output_dir, "a2a_comparison.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False, default=str)
    print(f"\n  📁 Results saved to: {output_file}")

    # Save summary
    summary_file = os.path.join(output_dir, "a2a_summary.txt")
    with open(summary_file, "w", encoding="utf-8") as f:
        f.write("# A2A Protocol Comparison Summary\n\n")
        f.write(f"Puzzle Level: {puzzle_level}\n")
        f.write(f"Trials: {num_trials}\n")
        f.write(f"Date: {datetime.now().isoformat()}\n\n")
        f.write(f"| Protocol | Accuracy | Correct |\n")
        f.write(f"| :--- | :---: | :---: |\n")
        for pname, stats in protocol_stats.items():
            acc = stats["correct"] / stats["total"] if stats["total"] > 0 else 0
            f.write(f"| {pname} | {acc:.0%} | {stats['correct']}/{stats['total']} |\n")
    print(f"  📁 Summary saved to: {summary_file}")

    return all_results


def main():
    parser = argparse.ArgumentParser(
        description="A2A Protocol Comparison Runner"
    )
    parser.add_argument("--puzzle-level", type=int, choices=[1, 2, 3, 4, 5],
                        default=5, help="Puzzle difficulty level")
    parser.add_argument("--trials", type=int, default=3,
                        help="Number of trials per protocol")
    parser.add_argument("--mock", action="store_true", default=True,
                        help="Use mock responses (default: True)")
    parser.add_argument("--live", action="store_true",
                        help="Use live LLM (requires Ollama)")

    args = parser.parse_args()
    use_mock = not args.live

    run_protocol_comparison(
        puzzle_level=args.puzzle_level,
        num_trials=args.trials,
        use_mock=use_mock,
    )


if __name__ == "__main__":
    main()
