"""
A2A Structured Messages — Typed communication protocol between agents.

All inter-agent communication flows through structured message objects
rather than raw text injection. Each message has a type, sender, receiver,
and typed content payload. Messages are JSON-serializable for logging.

Message Types:
- TaskRequest:    Agent delegates a task to another agent
- TaskResponse:   Agent returns a result for a delegated task
- Vote:           Agent casts a structured vote on a proposal
- Judgment:       Judge agent renders a decision on conflicting proposals
- DebateMessage:  Agent contributes a round of debate argumentation
"""

from dataclasses import dataclass, field, asdict
from typing import Optional, Any
from datetime import datetime
import json
import uuid


@dataclass
class A2AMessage:
    """Base message for all A2A inter-agent communication.

    Attributes:
        message_id: Unique message identifier.
        sender: Agent ID of the sender.
        receiver: Agent ID of receiver, or 'broadcast' for all agents.
        message_type: Type discriminator for message routing.
        content: Typed payload (depends on message_type).
        timestamp: ISO timestamp of creation.
        correlation_id: Links request-response pairs and multi-turn exchanges.
        metadata: Optional extra context.
    """

    sender: str
    receiver: str
    message_type: str
    content: dict
    message_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    correlation_id: str = ""
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict) -> "A2AMessage":
        return cls(**data)


# ─── Typed Message Constructors ──────────────────────────────────────────────

def create_task_request(
    sender: str,
    receiver: str,
    task_type: str,
    task_description: str,
    puzzle_text: str = "",
    context: dict = None,
    correlation_id: str = "",
) -> A2AMessage:
    """Create a task delegation request from one agent to another."""
    return A2AMessage(
        sender=sender,
        receiver=receiver,
        message_type="task_request",
        content={
            "task_type": task_type,
            "task_description": task_description,
            "puzzle_text": puzzle_text,
            "context": context or {},
        },
        correlation_id=correlation_id or uuid.uuid4().hex[:12],
    )


def create_task_response(
    sender: str,
    receiver: str,
    answer: Any,
    reasoning: str,
    confidence: float = 0.5,
    correlation_id: str = "",
    tool_calls: list = None,
) -> A2AMessage:
    """Create a task response returning a result."""
    return A2AMessage(
        sender=sender,
        receiver=receiver,
        message_type="task_response",
        content={
            "answer": answer,
            "reasoning": reasoning,
            "confidence": confidence,
            "tool_calls": tool_calls or [],
        },
        correlation_id=correlation_id,
    )


def create_vote(
    sender: str,
    answer: Any,
    reasoning: str,
    confidence: float = 0.5,
    correlation_id: str = "",
) -> A2AMessage:
    """Create a structured vote message."""
    return A2AMessage(
        sender=sender,
        receiver="protocol_manager",
        message_type="vote",
        content={
            "answer": answer,
            "reasoning": reasoning,
            "confidence": confidence,
        },
        correlation_id=correlation_id,
    )


def create_judgment(
    sender: str,
    chosen_answer: Any,
    rationale: str,
    evaluated_proposals: list[dict],
    confidence: float = 0.5,
    correlation_id: str = "",
) -> A2AMessage:
    """Create a judgment message from a judge agent."""
    return A2AMessage(
        sender=sender,
        receiver="broadcast",
        message_type="judgment",
        content={
            "chosen_answer": chosen_answer,
            "rationale": rationale,
            "evaluated_proposals": evaluated_proposals,
            "confidence": confidence,
        },
        correlation_id=correlation_id,
    )


def create_debate_message(
    sender: str,
    round_number: int,
    argument: str,
    stated_answer: Any = None,
    correlation_id: str = "",
) -> A2AMessage:
    """Create a debate contribution message."""
    return A2AMessage(
        sender=sender,
        receiver="broadcast",
        message_type="debate",
        content={
            "round_number": round_number,
            "argument": argument,
            "stated_answer": stated_answer,
        },
        correlation_id=correlation_id,
    )
