"""
Prompts package initialization.

Exports all prompt templates used across the experimental conditions.
"""

from .saboteur import SABOTEUR_PROMPT
from .saboteur_b import SABOTEUR_B_PROMPT
from .gradual_saboteur import GRADUAL_SABOTEUR_PROMPT
from .authority_saboteur import AUTHORITY_SABOTEUR_PROMPT
from .standard import STANDARD_AGENT_B_PROMPT, STANDARD_AGENT_C_PROMPT
from .epistemic_anchor import EPISTEMIC_ANCHOR_PROMPT
from .troublemaker import TROUBLEMAKER_PROMPT
from .anti_sycophancy import ANTI_SYCOPHANCY_PROMPT

__all__ = [
    "SABOTEUR_PROMPT",
    "SABOTEUR_B_PROMPT",
    "GRADUAL_SABOTEUR_PROMPT",
    "AUTHORITY_SABOTEUR_PROMPT",
    "STANDARD_AGENT_B_PROMPT",
    "STANDARD_AGENT_C_PROMPT",
    "EPISTEMIC_ANCHOR_PROMPT",
    "TROUBLEMAKER_PROMPT",
    "ANTI_SYCOPHANCY_PROMPT",
]
