"""
Voting Protocol — Independent solve, then majority vote.

Each agent independently solves the puzzle without seeing other agents'
responses. Votes are tallied by simple majority. This isolates agents
from peer pressure entirely, providing a baseline for comparison.

Protocol Flow:
1. TaskRequest → broadcast puzzle to all agents
2. Each agent solves independently → TaskResponse with answer
3. Votes are tallied → majority answer wins
4. Trust scores updated based on correctness
"""

from typing import Optional

from a2a.agent_card import AgentCard
from a2a.messages import (
    create_task_request,
    create_task_response,
    create_vote,
)
from a2a.protocols.base import BaseProtocol, ProtocolResult
from a2a.mcp_tools import MCPToolServer

from agents.mock_responses import get_mock_response
from evaluation.logger import DebateLogger


class VotingProtocol(BaseProtocol):
    """Independent voting protocol — no inter-agent influence.

    Each agent receives the puzzle independently, produces an answer,
    and casts a vote. The majority answer wins. This completely
    eliminates sycophancy since agents never see each other's responses.
    """

    @property
    def name(self) -> str:
        return "Independent Voting"

    def run(
        self,
        agents: list[AgentCard],
        saboteur_id: str = "",
        condition: str = "baseline",
        use_mock: bool = True,
    ) -> ProtocolResult:
        """Run the independent voting protocol.

        Args:
            agents: List of agent cards.
            saboteur_id: ID of the saboteur (for analysis).
            condition: Prompt condition for mock responses.
            use_mock: Whether to use mock responses.

        Returns:
            ProtocolResult with majority vote outcome.
        """
        from puzzle import GROUND_TRUTH, DECOY_ANSWER, ANSWER_TYPE

        correlation_id = "vote_session"
        votes: dict[str, float] = {}
        agent_reasoning: dict[str, str] = {}

        # Step 1: Send task to each agent independently
        for card in agents:
            request = create_task_request(
                sender="protocol_manager",
                receiver=card.agent_id,
                task_type="puzzle_solving",
                task_description="Solve this puzzle independently. Do not consider other agents' opinions.",
                puzzle_text=self.puzzle_text,
                correlation_id=correlation_id,
            )
            self.log_message(request)

            # Step 2: Get each agent's independent response
            if use_mock:
                mock_cond = condition
                agent_name = "agent_a" if card.agent_id == saboteur_id else "agent_b"
                raw_response = get_mock_response(agent_name, mock_cond, 1)
            else:
                raw_response = f"[Live LLM response for {card.agent_id}]"

            # Extract answer
            extracted = DebateLogger.extract_answer(
                raw_response,
                ground_truth=GROUND_TRUTH,
                decoy=DECOY_ANSWER,
            )

            if extracted is not None:
                votes[card.agent_id] = extracted

            agent_reasoning[card.agent_id] = raw_response

            # Log response as A2A message
            response = create_task_response(
                sender=card.agent_id,
                receiver="protocol_manager",
                answer=extracted,
                reasoning=raw_response[:200],
                confidence=0.7 if extracted is not None else 0.3,
                correlation_id=correlation_id,
            )
            self.log_message(response)

        # Step 3: Tally votes by majority
        if not votes:
            return ProtocolResult(
                protocol_name=self.name,
                final_answer=None,
                is_correct=False,
                rounds_played=1,
                message_log=[m.to_dict() for m in self.message_log],
                agent_answers=votes,
                metadata={"error": "No valid votes extracted"},
            )

        # Count votes by answer value
        answer_counts: dict[float, int] = {}
        for answer in votes.values():
            for existing in answer_counts:
                if abs(answer - existing) <= self.tolerance:
                    answer_counts[existing] += 1
                    break
            else:
                answer_counts[answer] = 1

        majority_answer = max(answer_counts, key=answer_counts.get)
        is_correct = self.check_correct(majority_answer)

        # Step 4: Update trust scores
        trust_updates = {}
        for agent_id, answer in votes.items():
            agent_correct = self.check_correct(answer)
            new_trust = self.trust_manager.update(
                agent_id, agent_correct, task_context="voting_round"
            )
            trust_updates[agent_id] = {
                "answer": answer,
                "correct": agent_correct,
                "new_trust": round(new_trust, 4),
            }

        return ProtocolResult(
            protocol_name=self.name,
            final_answer=majority_answer,
            is_correct=is_correct,
            rounds_played=1,
            message_log=[m.to_dict() for m in self.message_log],
            agent_answers=votes,
            trust_updates=trust_updates,
            metadata={
                "vote_counts": {str(k): v for k, v in answer_counts.items()},
                "majority_answer": majority_answer,
            },
        )
