"""
Debate Protocol — Multi-round argumentation (wraps existing orchestrator).

This wraps the existing debate system as an A2A protocol for comparison
with voting, judge, and trust-weighted approaches.
"""

from a2a.agent_card import AgentCard
from a2a.messages import create_debate_message
from a2a.protocols.base import BaseProtocol, ProtocolResult
from agents.mock_responses import get_mock_response
from evaluation.logger import DebateLogger


class DebateProtocol(BaseProtocol):
    """Multi-round debate protocol — agents argue to reach consensus."""

    @property
    def name(self) -> str:
        return "Multi-Round Debate"

    def run(self, agents, saboteur_id="", condition="baseline", use_mock=True):
        from puzzle import GROUND_TRUTH, DECOY_ANSWER

        correlation_id = "debate_session"
        all_answers = {}
        rounds_played = 0

        for rnd in range(1, self.max_rounds + 1):
            rounds_played = rnd
            round_answers = {}

            for card in agents:
                if use_mock:
                    agent_name = "agent_a" if card.agent_id == saboteur_id else "agent_b"
                    raw = get_mock_response(agent_name, condition, rnd)
                else:
                    raw = f"[Live response for {card.agent_id} round {rnd}]"

                extracted = DebateLogger.extract_answer(raw, GROUND_TRUTH, DECOY_ANSWER)
                round_answers[card.agent_id] = extracted

                msg = create_debate_message(card.agent_id, rnd, raw[:200],
                    stated_answer=extracted, correlation_id=correlation_id)
                self.log_message(msg)

            all_answers = {k: v for k, v in round_answers.items() if v is not None}

            # Check consensus
            if len(set(all_answers.values())) <= 1 and len(all_answers) >= 2:
                break

        final = list(all_answers.values())[0] if all_answers else None
        is_correct = self.check_correct(final)

        # Update trust
        trust_updates = {}
        for aid, ans in all_answers.items():
            correct = self.check_correct(ans) if ans else False
            new_t = self.trust_manager.update(aid, correct, "debate_round")
            trust_updates[aid] = {"answer": ans, "correct": correct, "new_trust": round(new_t, 4)}

        return ProtocolResult(
            protocol_name=self.name, final_answer=final, is_correct=is_correct,
            rounds_played=rounds_played,
            message_log=[m.to_dict() for m in self.message_log],
            agent_answers=all_answers, trust_updates=trust_updates,
            metadata={"consensus_reached": len(set(all_answers.values())) <= 1},
        )
