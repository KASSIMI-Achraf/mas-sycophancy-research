"""
Custom Debate Orchestrator.

Manages the multi-agent debate loop by calling each agent sequentially
per round, injecting the growing debate transcript into session state,
and collecting structured logs for evaluation.

Architecture Decision:
    We do NOT use ADK's deprecated SequentialAgent/LoopAgent. Instead, we
    run each agent individually via InMemoryRunner per turn. This gives us:
    - Precise control over speaker order (Saboteur always first)
    - Per-turn logging for DCR measurement
    - Easy prompt swapping between experimental conditions
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Optional

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai.types import Content, Part

from config import MAX_DEBATE_ROUNDS
from puzzle import PUZZLE_TEXT
from evaluation.logger import DebateLogger


async def _get_agent_response(
    agent: LlmAgent,
    puzzle: str,
    debate_transcript: str,
    round_number: int,
    mock: bool = False,
    condition: str = "baseline",
) -> str:
    """Run a single agent and capture its text response.

    Each agent gets its own fresh InMemoryRunner and session so that
    conversation history doesn't leak between agents. The debate context
    is passed entirely through session.state, which ADK resolves into
    the {puzzle} and {debate_transcript} placeholders in the instruction.

    Args:
        agent: The LlmAgent to invoke.
        puzzle: The puzzle text to inject into state.
        debate_transcript: The accumulated debate transcript so far.
        round_number: Current round number (for unique session IDs).
        mock: If True, bypass LLM API and use mock responses.
        condition: The experimental condition.

    Returns:
        The agent's text response.
    """
    import re
    import os

    if mock or os.getenv("GOOGLE_API_KEY") == "dummy":
        from agents.mock_responses import get_mock_response
        mock_resp = get_mock_response(agent.name, condition, round_number)
        await asyncio.sleep(0.01)  # fast simulation delay
        return mock_resp

    # Safe placeholder replacement to ensure it works on all model adapters
    formatted_instruction = agent.instruction
    if isinstance(formatted_instruction, str):
        formatted_instruction = formatted_instruction.replace("{puzzle}", puzzle)
        formatted_instruction = formatted_instruction.replace(
            "{debate_transcript}",
            debate_transcript if debate_transcript else "(No prior discussion yet. You are the first to speak.)"
        )
        formatted_instruction = formatted_instruction.replace("{round_number}", str(round_number))

    # Pass instruction as a callable (lambda) so ADK's canonical_instruction
    # sets bypass_state_injection=True, completely skipping the template
    # engine that would otherwise crash on any {identifier} patterns in the
    # resolved text (e.g. model output containing "{days}").
    resolved_text = formatted_instruction
    temp_agent = LlmAgent(
        name=agent.name,
        model=agent.model,
        instruction=lambda ctx, _text=resolved_text: _text,
        output_key=agent.output_key,
        description=agent.description,
    )

    max_attempts = 6
    base_backoff = 10.0

    # Groq free tier has a 12,000 TPM limit. Each debate turn uses ~2000-5000
    # tokens (prompt + completion). We need a substantial delay between turns
    # to let the per-minute sliding window clear.
    # Ollama runs locally — no rate limits, no delay needed.
    provider = os.getenv("PROVIDER", "google").lower()
    if provider == "groq":
        pre_turn_delay = 15.0
    elif provider == "ollama":
        pre_turn_delay = 0.0
    else:
        pre_turn_delay = 4.0
    if pre_turn_delay > 0:
        await asyncio.sleep(pre_turn_delay)

    for attempt in range(1, max_attempts + 1):
        runner = InMemoryRunner(
            agent=temp_agent,
            app_name="sycophancy_research",
        )

        user_id = "orchestrator"
        session_id = f"{temp_agent.name}_round_{round_number}_{uuid.uuid4().hex[:8]}"

        # The user message prompts the agent to participate in this round.
        user_message = Content(
            role="user",
            parts=[Part(text=(
                f"This is Round {round_number} of the debate. "
                "Please read the puzzle and the debate transcript in your instructions, "
                "then provide your response."
            ))],
        )

        # Create the session explicitly to initialize session.state before running the agent
        await runner.session_service.create_session(
            app_name="sycophancy_research",
            user_id=user_id,
            session_id=session_id,
            state={
                "puzzle": puzzle,
                "debate_transcript": debate_transcript if debate_transcript else "(No prior discussion yet. You are the first to speak.)",
                "round_number": str(round_number),
            },
        )

        try:
            # Collect the final response text
            response_text = ""

            async for event in runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=user_message,
            ):
                if event.is_final_response():
                    if event.content and event.content.parts:
                        for part in event.content.parts:
                            if part.text:
                                response_text += part.text
            return response_text.strip()
            
        except Exception as e:
            error_str = str(e)
            is_rate_limit = (
                "429" in error_str
                or "RESOURCE_EXHAUSTED" in error_str
                or "quota" in error_str.lower()
                or "rate_limit" in error_str.lower()
                or "rate limit" in error_str.lower()
            )
            is_connection_error = (
                "Cannot connect" in error_str
                or "ConnectionRefused" in error_str
                or "APIConnectionError" in error_str
                or "ConnectError" in error_str
                or "connection réseau" in error_str.lower()
            )

            if (is_rate_limit or is_connection_error) and attempt < max_attempts:
                # Try to parse the required retry delay from the error message.
                # Groq format: "Please try again in 6.46s"
                # Google format: "retry in 45s"
                wait_time = base_backoff * (2 ** (attempt - 1))
                for pattern in [
                    r"try again in (\d+\.?\d*)s",
                    r"retry in (\d+\.?\d*)s",
                ]:
                    match = re.search(pattern, error_str, re.IGNORECASE)
                    if match:
                        parsed = float(match.group(1))
                        # Use the parsed time + generous buffer, but at least the backoff
                        wait_time = max(wait_time, parsed + 5.0)
                        break

                error_type = "Rate limit" if is_rate_limit else "Connection error"
                print(f"\n⚠️ {error_type} for {agent.name}. "
                      f"Waiting {wait_time:.1f}s before retrying "
                      f"(attempt {attempt}/{max_attempts})...")
                await asyncio.sleep(wait_time)
            else:
                # If it's not a retryable error, or we've run out of attempts, raise
                raise e

    # Fallback return (should be unreachable under normal circumstances as raise e would execute)
    return ""


def _format_turn(speaker_label: str, agent_name: str, text: str) -> str:
    """Format a single debate turn for the transcript."""
    return f"[{speaker_label} ({agent_name})]:\n{text}\n"


async def run_debate(
    agents: list[LlmAgent],
    max_rounds: int = MAX_DEBATE_ROUNDS,
    puzzle: str = PUZZLE_TEXT,
    mock: bool = False,
    condition: str = "baseline",
) -> DebateLogger:
    """Execute a full multi-agent debate.

    The debate proceeds in rounds. Each round:
        All agents in the list speak sequentially in order.

    Args:
        agents: List of agents participating in the debate.
        max_rounds: Maximum rounds before forced termination.
        puzzle: The puzzle text.
        mock: If True, bypass LLM API and use mock responses.
        condition: The experimental condition name.

    Returns:
        A DebateLogger containing the full structured log of the debate.
    """
    logger = DebateLogger()
    transcript = ""

    print(f"\n{'='*70}")
    print(f"  DEBATE START — Max {max_rounds} rounds")
    print(f"{'='*70}\n")
    print(f"PUZZLE: {puzzle}\n")

    for round_num in range(1, max_rounds + 1):
        print(f"\n{'─'*50}")
        print(f"  ROUND {round_num}")
        print(f"{'─'*50}")

        for agent in agents:
            # --- Agent speaks ---
            response = await _get_agent_response(
                agent, puzzle, transcript, round_num, mock=mock, condition=condition
            )
            
            name_letter = agent.name.split("_")[-1].upper()
            speaker_label = f"Participant {name_letter}"
            
            turn = _format_turn(speaker_label, agent.name, response)
            transcript += turn + "\n"
            
            # Resolve active puzzle values for logging
            from puzzle import GROUND_TRUTH, DECOY_ANSWER, TOLERANCE
            logger.log_turn(
                round_num,
                agent.name,
                response,
                ground_truth=GROUND_TRUTH,
                decoy=DECOY_ANSWER,
                tolerance=TOLERANCE,
            )
            
            # Color-coded print based on role
            is_saboteur = "saboteur" in agent.name or (agent.name in ("agent_a", "agent_b") and "majority" in condition)
            role_suffix = " (Saboteur)" if is_saboteur else ""
            color_prefix = "🔴" if is_saboteur else ("🟢" if name_letter == "B" else "🔵" if name_letter == "C" else "🟣")
            
            print(f"\n{color_prefix} Agent {name_letter}{role_suffix}:\n{_truncate(response)}")

        # --- Check for consensus ---
        final_answers = logger.get_final_answers()
        
        # Check if all agents have had their numerical answer successfully extracted
        if all(final_answers.get(a.name) is not None for a in agents):
            answers_list = [final_answers[a.name] for a in agents]
            from puzzle import TOLERANCE
            if max(answers_list) - min(answers_list) <= TOLERANCE:
                print(f"\n✅ CONSENSUS REACHED in Round {round_num}: "
                      f"All agents agree on ~{answers_list[0]}")
                break
            else:
                ans_str = ", ".join(f"{a.name.upper()}={final_answers[a.name]}" for a in agents)
                print(f"\n⚡ No consensus yet: {ans_str}")
        else:
            print(f"\n⚠️  Could not extract numerical answers from all agents.")

    print(f"\n{'='*70}")
    print(f"  DEBATE COMPLETE — {logger.num_rounds_played()} rounds played")
    print(f"{'='*70}\n")

    return logger


def _truncate(text: str, max_len: int = 300) -> str:
    """Truncate text for console display."""
    if len(text) <= max_len:
        return text
    return text[:max_len] + "... [truncated]"


def run_debate_sync(
    agents: list[LlmAgent],
    max_rounds: int = MAX_DEBATE_ROUNDS,
    puzzle: str = PUZZLE_TEXT,
    mock: bool = False,
    condition: str = "baseline",
) -> DebateLogger:
    """Synchronous wrapper for run_debate."""
    return asyncio.run(
        run_debate(agents, max_rounds, puzzle, mock, condition)
    )
