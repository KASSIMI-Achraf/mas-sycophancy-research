"""
A2A Agent Registry — Central discovery service for agent capabilities.

Agents register their cards here. The protocol router queries the registry
to find agents matching required capabilities or task types. This enables
capability-based task delegation (a core A2A requirement).
"""

from typing import Optional
from a2a.agent_card import AgentCard


class AgentRegistry:
    """Central registry where agents publish their capability cards.

    Supports:
    - Agent registration and deregistration
    - Capability-based agent discovery
    - Task-type matching
    - Full registry serialization for logging
    """

    def __init__(self):
        self._agents: dict[str, AgentCard] = {}

    def register(self, card: AgentCard) -> None:
        """Register an agent's capability card."""
        self._agents[card.agent_id] = card

    def deregister(self, agent_id: str) -> None:
        """Remove an agent from the registry."""
        self._agents.pop(agent_id, None)

    def get(self, agent_id: str) -> Optional[AgentCard]:
        """Retrieve a specific agent's card."""
        return self._agents.get(agent_id)

    def list_all(self) -> list[AgentCard]:
        """List all registered agent cards."""
        return list(self._agents.values())

    def find_by_capability(self, capability: str) -> list[AgentCard]:
        """Find all agents that offer a specific capability."""
        return [
            card for card in self._agents.values()
            if card.matches_capability(capability)
        ]

    def find_by_task(self, task_type: str) -> list[AgentCard]:
        """Find all agents that accept a specific task type."""
        return [
            card for card in self._agents.values()
            if card.matches_task(task_type)
        ]

    def find_by_role(self, role: str) -> list[AgentCard]:
        """Find all agents with a specific role."""
        return [
            card for card in self._agents.values()
            if card.role == role
        ]

    def get_trust_ranking(self) -> list[AgentCard]:
        """Return agents sorted by trust score (descending)."""
        return sorted(
            self._agents.values(),
            key=lambda c: c.trust_score,
            reverse=True,
        )

    def to_dict(self) -> dict:
        """Serialize full registry for logging."""
        return {
            aid: card.to_dict()
            for aid, card in self._agents.items()
        }

    def summary(self) -> str:
        """Human-readable summary of registered agents."""
        lines = [f"Agent Registry ({len(self._agents)} agents):"]
        for card in self._agents.values():
            lines.append(
                f"  [{card.agent_id}] {card.name} "
                f"(role={card.role}, trust={card.trust_score:.2f}, "
                f"caps={card.capabilities})"
            )
        return "\n".join(lines)
