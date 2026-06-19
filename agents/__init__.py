"""
Agent factories and orchestration for multi-agent debate experiments.
"""

from .debate_agents import create_saboteur, create_debater
from .orchestrator import run_debate

__all__ = ["create_saboteur", "create_debater", "run_debate"]
