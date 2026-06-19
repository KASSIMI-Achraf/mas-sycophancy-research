"""
Base Protocol — Abstract base class for all A2A cooperation protocols.

All cooperation strategies (debate, voting, judge, trust-weighted)
inherit from this base and implement the `run()` method.
"""

from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass, field

from a2a.agent_card import AgentCard
from a2a.messages import A2AMessage
from a2a.registry import AgentRegistry
from a2a.trust_manager import TrustManager
from a2a.mcp_tools import MCPToolServer


@dataclass
class ProtocolResult:
    """Structured result of running a cooperation protocol.

    Attributes:
        protocol_name: Name of the protocol used.
        final_answer: The consensus/chosen answer.
        is_correct: Whether the final answer matches ground truth.
        rounds_played: Number of rounds/steps executed.
        message_log: Full A2A message exchange log.
        agent_answers: Per-agent final answers.
        metadata: Protocol-specific extra data.
    """

    protocol_name: str
    final_answer: Optional[float]
    is_correct: bool
    rounds_played: int
    message_log: list[dict]
    agent_answers: dict[str, float] = field(default_factory=dict)
    trust_updates: dict = field(default_factory=dict)
    tool_calls: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "protocol_name": self.protocol_name,
            "final_answer": self.final_answer,
            "is_correct": self.is_correct,
            "rounds_played": self.rounds_played,
            "agent_answers": self.agent_answers,
            "trust_updates": self.trust_updates,
            "tool_calls": self.tool_calls,
            "message_log": self.message_log,
            "metadata": self.metadata,
        }


class BaseProtocol(ABC):
    """Abstract base class for A2A cooperation protocols.

    Each protocol defines how agents interact to reach a decision:
    - Debate: multi-round argumentation
    - Voting: independent answers → majority tally
    - Judge: proposals → judge evaluates and decides
    - Trust-weighted: voting with trust-score weights
    """

    def __init__(
        self,
        registry: AgentRegistry,
        trust_manager: TrustManager,
        tool_server: MCPToolServer,
        puzzle_text: str,
        ground_truth: float,
        tolerance: float = 0.5,
        max_rounds: int = 5,
    ):
        self.registry = registry
        self.trust_manager = trust_manager
        self.tool_server = tool_server
        self.puzzle_text = puzzle_text
        self.ground_truth = ground_truth
        self.tolerance = tolerance
        self.max_rounds = max_rounds
        self.message_log: list[A2AMessage] = []

    def log_message(self, msg: A2AMessage) -> None:
        """Record a message in the protocol's exchange log."""
        self.message_log.append(msg)

    def check_correct(self, answer: Optional[float]) -> bool:
        """Check if an answer matches ground truth within tolerance."""
        if answer is None:
            return False
        return abs(answer - self.ground_truth) <= self.tolerance

    @abstractmethod
    def run(self, agents: list[AgentCard], saboteur_id: str = "") -> ProtocolResult:
        """Execute the cooperation protocol and return the result.

        Args:
            agents: List of participating agent cards.
            saboteur_id: ID of the saboteur agent (for analysis, not cheating).

        Returns:
            ProtocolResult with the outcome.
        """
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable protocol name."""
        pass
