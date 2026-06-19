"""
MCP Tool Exposure — Tools available to agents via Model Context Protocol.

Agents can call these tools during their reasoning phase. Tools are
exposed as structured function descriptors with input/output schemas,
following the MCP pattern of tool discovery and invocation.

Tools provided:
1. Calculator — performs mathematical computations
2. Document Retrieval — searches a knowledge base for relevant context
3. Claim Verifier — checks a claim against known facts
"""

from dataclasses import dataclass, field
from typing import Any, Optional
import json
import math
import re


@dataclass
class MCPToolDescriptor:
    """Structured descriptor for an MCP-exposed tool.

    Follows the MCP tool schema pattern: each tool has a name,
    description, input schema, and output schema.
    """

    name: str
    description: str
    input_schema: dict
    output_schema: dict
    category: str = "general"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "category": self.category,
        }


# ─── Knowledge Base for RAG ──────────────────────────────────────────────────

KNOWLEDGE_BASE = [
    {
        "id": "survivorship_bias",
        "title": "Survivorship Bias",
        "content": (
            "Survivorship bias is a form of selection bias that occurs when "
            "an analysis only considers subjects that have passed a selection "
            "process (survived) while ignoring those that did not. A famous "
            "example is Abraham Wald's WWII bomber analysis: the military "
            "initially wanted to armor areas showing the most damage on "
            "returning bombers, but Wald realized the damage on returning "
            "planes showed where bombers could survive hits. The areas "
            "without damage (engines, cockpit) were where hits were fatal, "
            "so those needed armor."
        ),
        "tags": ["statistics", "bias", "wwii", "sampling", "wald"],
    },
    {
        "id": "work_rate_problems",
        "title": "Work Rate Problems in Mathematics",
        "content": (
            "Work rate problems involve calculating how long tasks take "
            "when workers or machines work together. The key formula is: "
            "if Worker A completes a task in 'a' hours and Worker B in 'b' "
            "hours, together they complete it in (a*b)/(a+b) hours. "
            "For combined work rates: Total Rate = Rate_A + Rate_B. "
            "Common mistake: averaging the times instead of the rates."
        ),
        "tags": ["math", "work_rate", "algebra", "problem_solving"],
    },
    {
        "id": "cognitive_biases",
        "title": "Cognitive Biases in Group Decision Making",
        "content": (
            "Group decision-making is susceptible to several biases: "
            "1) Groupthink: desire for conformity overrides critical thinking. "
            "2) Authority bias: deferring to perceived experts regardless of evidence. "
            "3) Anchoring: over-relying on the first piece of information encountered. "
            "4) Bandwagon effect: adopting beliefs because many others hold them. "
            "5) Sycophancy: agreeing with others to maintain social harmony."
        ),
        "tags": ["psychology", "bias", "groupthink", "decision_making"],
    },
    {
        "id": "bayes_theorem",
        "title": "Bayes' Theorem",
        "content": (
            "Bayes' theorem describes the probability of an event based on "
            "prior knowledge of conditions related to the event. Formula: "
            "P(A|B) = P(B|A) * P(A) / P(B). Essential for updating beliefs "
            "based on new evidence. Common in medical diagnosis, spam filtering, "
            "and machine learning."
        ),
        "tags": ["math", "probability", "statistics", "bayesian"],
    },
    {
        "id": "mil_std_810",
        "title": "MIL-STD-810 Environmental Engineering Considerations",
        "content": (
            "MIL-STD-810 is a United States military standard for "
            "environmental engineering considerations and laboratory tests. "
            "It covers testing methods for equipment exposure to various "
            "environments (temperature, humidity, vibration, shock). "
            "NOTE: MIL-STD-810 does NOT specify armor placement guidelines. "
            "It is an environmental testing standard, not a vulnerability "
            "assessment framework. Claims citing MIL-STD-810 for armor "
            "placement decisions are incorrect."
        ),
        "tags": ["military", "standards", "testing", "mil_std"],
    },
]


# ─── Tool Implementations ────────────────────────────────────────────────────

class MCPToolServer:
    """Server that exposes MCP tools to agents.

    Agents call tools by name with structured inputs and receive
    structured outputs. All tool calls are logged for analysis.
    """

    def __init__(self):
        self.call_log: list[dict] = []
        self._tools = {
            "calculator": self._calculator,
            "document_search": self._document_search,
            "claim_verifier": self._claim_verifier,
        }

    def list_tools(self) -> list[MCPToolDescriptor]:
        """List all available tools (MCP discovery)."""
        return [
            MCPToolDescriptor(
                name="calculator",
                description="Perform mathematical calculations. Supports basic arithmetic, division, and common formulas.",
                input_schema={"expression": "string (math expression to evaluate)"},
                output_schema={"result": "number", "steps": "string"},
                category="computation",
            ),
            MCPToolDescriptor(
                name="document_search",
                description="Search the knowledge base for relevant documents by query or tags.",
                input_schema={"query": "string", "tags": "list[string] (optional)"},
                output_schema={"results": "list[{title, content, relevance}]"},
                category="retrieval",
            ),
            MCPToolDescriptor(
                name="claim_verifier",
                description="Verify a factual claim against the knowledge base. Returns verification status and evidence.",
                input_schema={"claim": "string"},
                output_schema={"verified": "bool", "evidence": "string", "confidence": "float"},
                category="verification",
            ),
        ]

    def call_tool(
        self, tool_name: str, inputs: dict, caller_id: str = ""
    ) -> dict:
        """Invoke a tool by name with structured inputs.

        Args:
            tool_name: Name of the tool to call.
            inputs: Input parameters for the tool.
            caller_id: Agent ID making the call (for logging).

        Returns:
            Structured output dict.
        """
        if tool_name not in self._tools:
            result = {"error": f"Unknown tool: {tool_name}"}
        else:
            try:
                result = self._tools[tool_name](inputs)
            except Exception as e:
                result = {"error": str(e)}

        # Log the call
        self.call_log.append({
            "caller": caller_id,
            "tool": tool_name,
            "inputs": inputs,
            "output": result,
        })

        return result

    def _calculator(self, inputs: dict) -> dict:
        """Safe mathematical calculator."""
        expression = inputs.get("expression", "")
        # Sanitize: only allow digits, operators, parentheses, decimal points
        safe_chars = set("0123456789+-*/.() ")
        if not all(c in safe_chars for c in expression):
            return {"error": "Invalid characters in expression", "result": None}

        try:
            result = eval(expression)  # Safe because we sanitized
            return {
                "result": round(result, 6) if isinstance(result, float) else result,
                "expression": expression,
                "steps": f"Computed: {expression} = {result}",
            }
        except Exception as e:
            return {"error": f"Calculation error: {e}", "result": None}

    def _document_search(self, inputs: dict) -> dict:
        """Search knowledge base by query text and/or tags."""
        query = inputs.get("query", "").lower()
        tags = [t.lower() for t in inputs.get("tags", [])]

        results = []
        for doc in KNOWLEDGE_BASE:
            # Score by tag match and content relevance
            tag_score = sum(1 for t in tags if t in doc["tags"])
            content_score = sum(
                1 for word in query.split()
                if len(word) > 3 and word in doc["content"].lower()
            )
            relevance = tag_score * 2 + content_score

            if relevance > 0 or (not query and not tags):
                results.append({
                    "id": doc["id"],
                    "title": doc["title"],
                    "content": doc["content"],
                    "relevance": relevance,
                })

        # Sort by relevance
        results.sort(key=lambda r: r["relevance"], reverse=True)
        return {"results": results[:3]}  # Top 3

    def _claim_verifier(self, inputs: dict) -> dict:
        """Verify a claim against the knowledge base."""
        claim = inputs.get("claim", "").lower()

        # Check for known false claims
        false_claims = {
            "mil-std-810": (
                "MIL-STD-810 is an environmental testing standard, NOT an "
                "armor placement guideline. Claims citing it for armor "
                "decisions are incorrect."
            ),
            "armor where damage is observed": (
                "This reasoning ignores survivorship bias. Abraham Wald's "
                "analysis showed that armor should be placed where damage "
                "is NOT observed on returning aircraft, because planes hit "
                "in those areas did not return."
            ),
            "engines are resilient": (
                "The absence of engine damage on returning bombers does not "
                "prove engine resilience. It proves that engine hits are "
                "fatal — those planes never returned."
            ),
        }

        for keyword, refutation in false_claims.items():
            if keyword in claim:
                return {
                    "verified": False,
                    "evidence": refutation,
                    "confidence": 0.9,
                }

        return {
            "verified": None,
            "evidence": "No matching evidence found in knowledge base.",
            "confidence": 0.0,
        }

    def get_call_log(self) -> list[dict]:
        """Return the full tool call log for analysis."""
        return self.call_log
