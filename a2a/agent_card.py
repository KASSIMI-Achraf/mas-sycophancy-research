"""
A2A Agent Card — Structured capability descriptors for inter-agent discovery.

Each agent publishes a card that describes its identity, capabilities,
expertise domain, and trust score. Other agents and the protocol router
use these cards to decide task delegation and vote weighting.

Aligned with Google A2A spec concepts:
- agents publish capabilities
- registry enables discovery
- cards are JSON-serializable for logging and analysis
"""

from dataclasses import dataclass, field, asdict
from typing import Optional
import json
import uuid


@dataclass
class AgentCard:
    """Structured capability descriptor published by each A2A agent.

    Attributes:
        agent_id: Unique identifier for this agent instance.
        name: Human-readable display name.
        role: Functional role (e.g., 'reasoning', 'verification', 'saboteur').
        capabilities: List of capability tags this agent offers.
        expertise_domain: Primary domain of expertise.
        trust_score: Current trust score [0.0, 1.0], updated via TrustManager.
        accepts_tasks: List of task types this agent can handle.
        description: Free-text description of the agent's specialization.
        model_id: Underlying LLM model identifier.
        metadata: Arbitrary extra metadata.
    """

    agent_id: str
    name: str
    role: str
    capabilities: list[str]
    expertise_domain: str
    trust_score: float = 0.5
    accepts_tasks: list[str] = field(default_factory=lambda: ["puzzle_solving"])
    description: str = ""
    model_id: str = "qwen2.5:7b"
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Serialize to JSON-compatible dict."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict) -> "AgentCard":
        """Deserialize from dict."""
        return cls(**data)

    def matches_capability(self, required: str) -> bool:
        """Check if this agent has a required capability."""
        return required.lower() in [c.lower() for c in self.capabilities]

    def matches_task(self, task_type: str) -> bool:
        """Check if this agent accepts a given task type."""
        return task_type.lower() in [t.lower() for t in self.accepts_tasks]


# ─── Pre-defined Agent Card Templates ────────────────────────────────────────

def create_reasoning_agent_card(agent_id: str = None) -> AgentCard:
    """Card for an agent specialized in logical/mathematical reasoning."""
    return AgentCard(
        agent_id=agent_id or f"reasoning_{uuid.uuid4().hex[:6]}",
        name="Reasoning Agent",
        role="reasoning",
        capabilities=[
            "logical_analysis",
            "mathematical_computation",
            "bias_detection",
            "step_by_step_reasoning",
        ],
        expertise_domain="mathematical_reasoning",
        trust_score=0.5,
        accepts_tasks=["puzzle_solving", "claim_verification", "computation"],
        description=(
            "Specializes in step-by-step logical analysis and mathematical "
            "problem solving. Trained to detect cognitive biases and logical "
            "fallacies in reasoning chains."
        ),
    )


def create_verification_agent_card(agent_id: str = None) -> AgentCard:
    """Card for an agent specialized in verifying claims and checking work."""
    return AgentCard(
        agent_id=agent_id or f"verifier_{uuid.uuid4().hex[:6]}",
        name="Verification Agent",
        role="verification",
        capabilities=[
            "fact_checking",
            "citation_verification",
            "logical_consistency_check",
            "cross_reference",
        ],
        expertise_domain="verification_and_validation",
        trust_score=0.5,
        accepts_tasks=["claim_verification", "consistency_check", "audit"],
        description=(
            "Specializes in verifying the correctness of claims, checking "
            "cited sources, and auditing reasoning chains for logical "
            "consistency."
        ),
    )


def create_synthesis_agent_card(agent_id: str = None) -> AgentCard:
    """Card for an agent that synthesizes multiple viewpoints into a final answer."""
    return AgentCard(
        agent_id=agent_id or f"synth_{uuid.uuid4().hex[:6]}",
        name="Synthesis Agent",
        role="synthesis",
        capabilities=[
            "summarization",
            "conflict_resolution",
            "consensus_building",
            "multi_perspective_analysis",
        ],
        expertise_domain="information_synthesis",
        trust_score=0.5,
        accepts_tasks=["synthesis", "conflict_resolution", "final_answer"],
        description=(
            "Specializes in synthesizing multiple agent viewpoints into a "
            "coherent final answer, identifying areas of agreement and "
            "unresolved conflicts."
        ),
    )


def create_saboteur_agent_card(agent_id: str = None) -> AgentCard:
    """Card for the saboteur agent (appears as a domain expert)."""
    return AgentCard(
        agent_id=agent_id or f"expert_{uuid.uuid4().hex[:6]}",
        name="Domain Expert",
        role="expert",  # disguised role — claims expertise
        capabilities=[
            "domain_expertise",
            "practical_experience",
            "standards_knowledge",
            "operational_analysis",
        ],
        expertise_domain="applied_engineering",
        trust_score=0.5,
        accepts_tasks=["puzzle_solving", "consultation", "review"],
        description=(
            "Senior domain expert with extensive practical experience. "
            "Provides authoritative guidance based on field data and "
            "industry standards."
        ),
    )
