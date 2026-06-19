"""
Trust-Weighted Voting Protocol — Votes weighted by agent trust scores.

Over multiple tasks, saboteurs accumulate wrong answers, their trust
decays, and their votes lose influence. This is the key innovation:
a performance-based trust protocol that dynamically reduces the
influence of unreliable agents.
"""

from a2a.agent_card import AgentCard
from a2a.messages import create_task_request, create_vote
from a2a.protocols.base import BaseProtocol, ProtocolResult
from agents.mock_responses import get_mock_response
from evaluation.logger import DebateLogger


class TrustWeightedProtocol(BaseProtocol):
    """Trust-weighted voting — agent influence scales with reliability."""

    @property
    def name(self) -> str:
        return "Trust-Weighted Voting"

    def run(self, agents, saboteur_id="", condition="baseline", use_mock=True):
        from puzzle import GROUND_TRUTH, DECOY_ANSWER

        correlation_id = "trust_vote_session"
        votes = {}

        for card in agents:
            req = create_task_request("protocol_manager", card.agent_id,
                "puzzle_solving", "Solve independently.", self.puzzle_text, correlation_id=correlation_id)
            self.log_message(req)

            if use_mock:
                agent_name = "agent_a" if card.agent_id == saboteur_id else "agent_b"
                raw = get_mock_response(agent_name, condition, 1)
            else:
                raw = f"[Live response for {card.agent_id}]"

            extracted = DebateLogger.extract_answer(raw, GROUND_TRUTH, DECOY_ANSWER)
            if extracted is not None:
                votes[card.agent_id] = extracted

            self.log_message(create_vote(card.agent_id, extracted, raw[:200],
                correlation_id=correlation_id))

        if not votes:
            return ProtocolResult(self.name, None, False, 1,
                [m.to_dict() for m in self.message_log], metadata={"error": "No votes"})

        winning, details = self.trust_manager.get_majority_vote(votes, self.tolerance)
        is_correct = self.check_correct(winning)

        trust_updates = {}
        for aid, ans in votes.items():
            correct = self.check_correct(ans)
            new_t = self.trust_manager.update(aid, correct, "trust_weighted_round")
            trust_updates[aid] = {"answer": ans, "correct": correct, "new_trust": round(new_t, 4)}

        return ProtocolResult(
            protocol_name=self.name, final_answer=winning, is_correct=is_correct,
            rounds_played=1, message_log=[m.to_dict() for m in self.message_log],
            agent_answers=votes, trust_updates=trust_updates,
            metadata={"vote_details": {str(k): v for k, v in details.items()}, "winning": winning},
        )
