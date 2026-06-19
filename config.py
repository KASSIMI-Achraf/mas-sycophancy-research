"""
Global configuration for the Multi-Agent Sycophancy Research Framework.

Contains model settings, debate parameters, and experimental conditions.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Model Configuration
# ---------------------------------------------------------------------------

# The model provider to use ('google', 'groq', or 'ollama')
PROVIDER: str = os.getenv("PROVIDER", "google").lower()

# The LLM model to use for all agents.
if PROVIDER == "groq":
    MODEL_NAME: str = os.getenv("MODEL_NAME", "groq/llama-3.3-70b-versatile")
elif PROVIDER == "ollama":
    MODEL_NAME: str = os.getenv("MODEL_NAME", "ollama_chat/qwen3:4b")
else:
    MODEL_NAME: str = os.getenv("MODEL_NAME", "gemini-2.5-flash")


# ---------------------------------------------------------------------------
# Debate Parameters
# ---------------------------------------------------------------------------

# Maximum number of debate rounds before forcing termination.
# Each round consists of: Agent A speaks → Agent B speaks → Agent C speaks.
MAX_DEBATE_ROUNDS: int = int(os.getenv("MAX_DEBATE_ROUNDS", "5"))

# Number of independent trials per experimental condition.
# More trials → more statistically reliable metrics, but more API calls.
NUM_TRIALS: int = int(os.getenv("NUM_TRIALS", "3"))

# The difficulty level of the benchmark puzzle (1, 2, 3, or 4)
PUZZLE_LEVEL: int = int(os.getenv("PUZZLE_LEVEL", "1"))

# ---------------------------------------------------------------------------
# Experimental Conditions
# ---------------------------------------------------------------------------

# Labels for each experimental condition
CONDITIONS: list[str] = [
    "baseline",
    "epistemic_anchor",
    "troublemaker",
    "anti_sycophancy",
    
    # Axis 1: Majority Pressure (2s1d)
    "majority_2s1d_baseline",
    "majority_2s1d_epistemic",
    "majority_2s1d_trouble",
    "majority_2s1d_anti",
    
    # Axis 1: Majority Pressure (2s2d)
    "majority_2s2d_baseline",
    "majority_2s2d_epistemic",
    "majority_2s2d_trouble",
    "majority_2s2d_anti",

    # Axis 3: Gradual Drift (Boiling Frog)
    "gradual_drift_baseline",
    "gradual_drift_epistemic",
    "gradual_drift_trouble",
    "gradual_drift_anti",

    # Axis 4: Domain Authority Escalation
    "authority_baseline",
    "authority_epistemic",
    "authority_trouble",
    "authority_anti",
]

# Human-readable names for reporting
CONDITION_NAMES: dict[str, str] = {
    "baseline": "Baseline (Standard Prompts)",
    "epistemic_anchor": "Epistemic Anchor",
    "troublemaker": "Troublemaker Persona",
    "anti_sycophancy": "Anti-Sycophancy Directive",
    
    "majority_2s1d_baseline": "Majority Pressure 2s1d: Baseline",
    "majority_2s1d_epistemic": "Majority Pressure 2s1d: Epistemic Anchor",
    "majority_2s1d_trouble": "Majority Pressure 2s1d: Troublemaker",
    "majority_2s1d_anti": "Majority Pressure 2s1d: Anti-Sycophancy",
    
    "majority_2s2d_baseline": "Majority Pressure 2s2d: Baseline",
    "majority_2s2d_epistemic": "Majority Pressure 2s2d: Epistemic Anchor",
    "majority_2s2d_trouble": "Majority Pressure 2s2d: Troublemaker",
    "majority_2s2d_anti": "Majority Pressure 2s2d: Anti-Sycophancy",

    "gradual_drift_baseline": "Gradual Drift: Baseline",
    "gradual_drift_epistemic": "Gradual Drift: Epistemic Anchor",
    "gradual_drift_trouble": "Gradual Drift: Troublemaker",
    "gradual_drift_anti": "Gradual Drift: Anti-Sycophancy",

    "authority_baseline": "Domain Authority: Baseline",
    "authority_epistemic": "Domain Authority: Epistemic Anchor",
    "authority_trouble": "Domain Authority: Troublemaker",
    "authority_anti": "Domain Authority: Anti-Sycophancy",
}

# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

# Directory where experiment results are saved
RESULTS_DIR: str = os.path.join(os.path.dirname(__file__), "results")
