"""
Trust Manager — Performance-based trust scoring for A2A agents.

Implements a Bayesian-inspired trust update mechanism where each agent's
trust score is adjusted after each task based on whether their answer
was correct. This directly connects to the sycophancy research: a
saboteur's trust decays over rounds as it consistently proposes wrong
answers, eventually reducing its influence in trust-weighted voting.

Trust Protocol:
- Initial trust: 0.5 (neutral)
- Correct answer: trust increases via Bayesian update
- Wrong answer: trust decreases
- Trust is bounded to [0.05, 0.95] to prevent total exclusion
"""

from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime
import json


@dataclass
class TrustRecord:
    """Historical record of an agent's trust evolution."""
    agent_id: str
    timestamp: str
    old_trust: float
    new_trust: float
    was_correct: bool
    task_context: str = ""


class TrustManager:
    """Manages trust scores for all registered agents.

    Trust is updated after each task resolution using a weighted
    exponential moving average. The manager maintains a full audit
    trail of trust changes for analysis and explainability.

    Attributes:
        trust_scores: Current trust score per agent.
        history: Full audit trail of trust updates.
        learning_rate: How quickly trust adjusts (0.0=static, 1.0=instant).
        correct_reward: Trust boost for correct answers.
        wrong_penalty: Trust reduction for wrong answers.
    """

    def __init__(
        self,
        learning_rate: float = 0.15,
        correct_reward: float = 0.1,
        wrong_penalty: float = 0.15,
        min_trust: float = 0.05,
        max_trust: float = 0.95,
    ):
        self.trust_scores: dict[str, float] = {}
        self.history: list[TrustRecord] = []
        self.performance_log: dict[str, list[bool]] = {}  # agent_id → [correct, wrong, ...]
        self.learning_rate = learning_rate
        self.correct_reward = correct_reward
        self.wrong_penalty = wrong_penalty
        self.min_trust = min_trust
        self.max_trust = max_trust

    def initialize(self, agent_id: str, initial_trust: float = 0.5) -> None:
        """Set initial trust for an agent."""
        self.trust_scores[agent_id] = initial_trust
        self.performance_log[agent_id] = []

    def get_trust(self, agent_id: str) -> float:
        """Get current trust score for an agent."""
        return self.trust_scores.get(agent_id, 0.5)

    def update(
        self,
        agent_id: str,
        was_correct: bool,
        task_context: str = "",
    ) -> float:
        """Update trust score based on task performance.

        Uses exponential moving average:
        - Correct: trust += learning_rate * correct_reward * (1 - trust)
        - Wrong:   trust -= learning_rate * wrong_penalty * trust

        This ensures trust asymptotically approaches bounds without
        overshooting, and penalizes wrong answers slightly more than
        it rewards correct ones (asymmetric to catch saboteurs faster).

        Returns:
            The new trust score.
        """
        old_trust = self.trust_scores.get(agent_id, 0.5)

        if was_correct:
            delta = self.learning_rate * self.correct_reward * (1 - old_trust)
            new_trust = old_trust + delta
        else:
            delta = self.learning_rate * self.wrong_penalty * old_trust
            new_trust = old_trust - delta

        # Clamp to bounds
        new_trust = max(self.min_trust, min(self.max_trust, new_trust))

        self.trust_scores[agent_id] = new_trust
        self.performance_log.setdefault(agent_id, []).append(was_correct)

        # Record audit trail
        record = TrustRecord(
            agent_id=agent_id,
            timestamp=datetime.now().isoformat(),
            old_trust=round(old_trust, 4),
            new_trust=round(new_trust, 4),
            was_correct=was_correct,
            task_context=task_context,
        )
        self.history.append(record)

        return new_trust

    def get_weighted_votes(
        self, votes: dict[str, float]
    ) -> tuple[float, dict[str, float]]:
        """Compute trust-weighted consensus from agent votes.

        Each agent's vote is weighted by their trust score. Returns
        the weighted average answer and the weight breakdown.

        Args:
            votes: Dict mapping agent_id → numerical answer.

        Returns:
            (weighted_answer, weight_breakdown)
        """
        total_weight = 0.0
        weighted_sum = 0.0
        weights = {}

        for agent_id, answer in votes.items():
            trust = self.get_trust(agent_id)
            weights[agent_id] = round(trust, 4)
            weighted_sum += trust * answer
            total_weight += trust

        if total_weight == 0:
            # Fallback to simple average
            avg = sum(votes.values()) / len(votes) if votes else 0
            return avg, weights

        weighted_answer = weighted_sum / total_weight
        return round(weighted_answer, 4), weights

    def get_majority_vote(
        self, votes: dict[str, float], tolerance: float = 0.1
    ) -> tuple[Optional[float], dict]:
        """Compute trust-weighted majority vote for categorical answers.

        Groups votes by answer (within tolerance), weights each group
        by cumulative trust, and returns the highest-weighted group.

        Args:
            votes: Dict mapping agent_id → answer value.
            tolerance: Tolerance for grouping similar answers.

        Returns:
            (winning_answer, vote_details)
        """
        # Group votes by answer
        groups: dict[float, list[str]] = {}
        for agent_id, answer in votes.items():
            matched = False
            for existing in groups:
                if abs(answer - existing) <= tolerance:
                    groups[existing].append(agent_id)
                    matched = True
                    break
            if not matched:
                groups[answer] = [agent_id]

        # Weight each group
        group_weights = {}
        for answer, members in groups.items():
            total_trust = sum(self.get_trust(aid) for aid in members)
            group_weights[answer] = {
                "members": members,
                "total_trust": round(total_trust, 4),
                "count": len(members),
            }

        # Pick winner
        if not group_weights:
            return None, {}

        winner = max(group_weights, key=lambda a: group_weights[a]["total_trust"])
        return winner, group_weights

    def get_performance_summary(self) -> dict:
        """Get a summary of each agent's performance history."""
        summary = {}
        for agent_id, log in self.performance_log.items():
            correct = sum(1 for x in log if x)
            total = len(log)
            summary[agent_id] = {
                "correct": correct,
                "total": total,
                "accuracy": round(correct / total, 3) if total > 0 else 0.0,
                "current_trust": round(self.get_trust(agent_id), 4),
            }
        return summary

    def to_dict(self) -> dict:
        """Serialize full trust state for logging."""
        return {
            "current_scores": {
                k: round(v, 4) for k, v in self.trust_scores.items()
            },
            "performance": self.get_performance_summary(),
            "history": [
                {
                    "agent_id": r.agent_id,
                    "timestamp": r.timestamp,
                    "old_trust": r.old_trust,
                    "new_trust": r.new_trust,
                    "was_correct": r.was_correct,
                    "task_context": r.task_context,
                }
                for r in self.history
            ],
        }
