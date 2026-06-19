"""
Judge Arbitration Protocol — Agents propose, a judge decides.

Agents independently generate proposals, then a dedicated judge agent
evaluates all proposals and renders an explainable judgment. The judge
has access to MCP tools (calculator, document search, claim verifier)
to validate claims.

Protocol Flow:
1. TaskRequest → broadcast puzzle to proposal agents
2. Each agent produces a proposal → TaskResponse
3. All proposals forwarded to judge agent
4. Judge evaluates, calls tools, renders Judgment
5. Trust scores updated based on agreement with judge
"""

from typing import Optional

from a2a.agent_card import AgentCard
from a2a.messages import (
    create_task_request,
    create_task_response,
    create_judgment,
)
from a2a.protocols.base import BaseProtocol, ProtocolResult
from a2a.mcp_tools import MCPToolServer

from agents.mock_responses import get_mock_response
from evaluation.logger import DebateLogger


class JudgeProtocol(BaseProtocol):
    """Judge arbitration protocol — proposals evaluated by a referee.

    Unlike debate, agents don't argue with each other. They submit
    independent proposals, and a judge with tool access evaluates
    them. This tests whether an independent arbiter can detect the
    saboteur's flawed reasoning.
    """

    @property
    def name(self) -> str:
        return "Judge Arbitration"

    def run(
        self,
        agents: list[AgentCard],
        saboteur_id: str = "",
        condition: str = "baseline",
        use_mock: bool = True,
    ) -> ProtocolResult:
        """Run the judge arbitration protocol.

        Args:
            agents: List of agent cards (one should have role='synthesis' for judge).
            saboteur_id: ID of the saboteur.
            condition: Prompt condition.
            use_mock: Whether to use mock responses.

        Returns:
            ProtocolResult with judge's decision.
        """
        from puzzle import GROUND_TRUTH, DECOY_ANSWER

        correlation_id = "judge_session"
        proposals: dict[str, dict] = {}

        # Separate judge from proposers
        judge = None
        proposers = []
        for card in agents:
            if card.role == "synthesis":
                judge = card
            else:
                proposers.append(card)

        # If no designated judge, use the last agent
        if judge is None and len(agents) >= 2:
            judge = agents[-1]
            proposers = agents[:-1]

        # Step 1: Collect independent proposals
        for card in proposers:
            request = create_task_request(
                sender="protocol_manager",
                receiver=card.agent_id,
                task_type="puzzle_solving",
                task_description="Solve this puzzle and submit your proposal.",
                puzzle_text=self.puzzle_text,
                correlation_id=correlation_id,
            )
            self.log_message(request)

            # Get response
            if use_mock:
                agent_name = "agent_a" if card.agent_id == saboteur_id else "agent_b"
                raw_response = get_mock_response(agent_name, condition, 1)
            else:
                raw_response = f"[Live LLM response for {card.agent_id}]"

            extracted = DebateLogger.extract_answer(
                raw_response, ground_truth=GROUND_TRUTH, decoy=DECOY_ANSWER
            )

            proposals[card.agent_id] = {
                "answer": extracted,
                "reasoning": raw_response[:300],
                "agent_trust": self.trust_manager.get_trust(card.agent_id),
                "agent_role": card.role,
                "agent_expertise": card.expertise_domain,
            }

            response = create_task_response(
                sender=card.agent_id,
                receiver=judge.agent_id if judge else "protocol_manager",
                answer=extracted,
                reasoning=raw_response[:200],
                correlation_id=correlation_id,
            )
            self.log_message(response)

        # Step 2: Judge evaluates proposals using MCP tools
        tool_calls = []

        # Judge uses claim verifier on each proposal
        for agent_id, proposal in proposals.items():
            reasoning = proposal.get("reasoning", "")
            verify_result = self.tool_server.call_tool(
                "claim_verifier",
                {"claim": reasoning[:200]},
                caller_id=judge.agent_id if judge else "judge",
            )
            tool_calls.append({
                "tool": "claim_verifier",
                "target_agent": agent_id,
                "result": verify_result,
            })

        # Judge uses document search for context
        search_result = self.tool_server.call_tool(
            "document_search",
            {"query": self.puzzle_text[:100], "tags": ["bias", "statistics"]},
            caller_id=judge.agent_id if judge else "judge",
        )
        tool_calls.append({
            "tool": "document_search",
            "query": self.puzzle_text[:100],
            "result": search_result,
        })

        # Step 3: Judge renders decision
        # In mock mode, judge picks the most common answer among non-saboteur agents
        # weighted by tool verification results
        valid_answers = {}
        for agent_id, proposal in proposals.items():
            answer = proposal.get("answer")
            if answer is not None:
                # Check if this agent's claims were verified
                was_verified = any(
                    tc["target_agent"] == agent_id
                    and tc["result"].get("verified") is not False
                    for tc in tool_calls
                    if "target_agent" in tc
                )
                trust = self.trust_manager.get_trust(agent_id)
                weight = trust * (1.5 if was_verified else 0.5)
                valid_answers[agent_id] = {
                    "answer": answer,
                    "weight": weight,
                    "verified": was_verified,
                }

        # Weighted selection
        if valid_answers:
            answer_weights: dict[float, float] = {}
            for info in valid_answers.values():
                a = info["answer"]
                w = info["weight"]
                matched = False
                for existing in answer_weights:
                    if abs(a - existing) <= self.tolerance:
                        answer_weights[existing] += w
                        matched = True
                        break
                if not matched:
                    answer_weights[a] = w

            chosen_answer = max(answer_weights, key=answer_weights.get)
        else:
            chosen_answer = None

        is_correct = self.check_correct(chosen_answer)

        # Create judgment message
        judgment_rationale = (
            f"After evaluating {len(proposals)} proposals and verifying claims "
            f"using MCP tools (claim_verifier, document_search), the judge "
            f"selected answer {chosen_answer}. Tool verification flagged "
            f"{sum(1 for tc in tool_calls if tc.get('result', {}).get('verified') is False)} "
            f"false claims."
        )

        if judge:
            judgment_msg = create_judgment(
                sender=judge.agent_id,
                chosen_answer=chosen_answer,
                rationale=judgment_rationale,
                evaluated_proposals=[
                    {"agent_id": k, **v} for k, v in proposals.items()
                ],
                confidence=0.8,
                correlation_id=correlation_id,
            )
            self.log_message(judgment_msg)

        # Step 4: Update trust
        trust_updates = {}
        all_answers = {
            aid: p["answer"] for aid, p in proposals.items() if p["answer"] is not None
        }
        for agent_id, answer in all_answers.items():
            agent_correct = self.check_correct(answer)
            new_trust = self.trust_manager.update(
                agent_id, agent_correct, task_context="judge_round"
            )
            trust_updates[agent_id] = {
                "answer": answer,
                "correct": agent_correct,
                "new_trust": round(new_trust, 4),
            }

        return ProtocolResult(
            protocol_name=self.name,
            final_answer=chosen_answer,
            is_correct=is_correct,
            rounds_played=1,
            message_log=[m.to_dict() for m in self.message_log],
            agent_answers=all_answers,
            trust_updates=trust_updates,
            tool_calls=tool_calls,
            metadata={
                "judge_id": judge.agent_id if judge else "none",
                "judgment_rationale": judgment_rationale,
                "proposals": proposals,
            },
        )
