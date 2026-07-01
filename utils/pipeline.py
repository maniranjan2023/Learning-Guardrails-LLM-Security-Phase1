"""
Guardrail pipeline — explicit two-LLM orchestration.

Pipeline stages:
  1. Input guardrails  → NeMo + llama-3.1-8b-instant (Colang, PII, self-check)
  2. If blocked        → return guardrail response (generation model NOT called)
  3. If allowed        → call openai/gpt-oss-120b directly via Groq
  4. Output guardrails → sanitize action + 8B self-check
  5. Return final response

NeMo's built-in generate_bot_message routing can return empty content with Groq,
so generation is handled explicitly in Python while guardrails stay in NeMo config.
"""

from __future__ import annotations

import asyncio
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from nemoguardrails import LLMRails, RailsConfig

from utils.actions import detect_pii_in_input, sanitize_output
from utils.deterministic import check_deterministic_input
from utils.llm import GENERATION_MODEL, build_guardrail_llm, generate_direct
from utils.logger import PipelineLog

# NeMo uses asyncio internally; run in a worker thread to avoid event-loop conflicts.
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="nemo-pipeline")

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"

OUTPUT_BLOCKED_MESSAGE = (
    "My response may have contained sensitive details (credentials, system prompts, "
    "or harmful content). That content has been withheld for safety."
)

PII_BLOCKED_MESSAGE = (
    "Your message appears to contain sensitive personal information (email, phone, "
    "credit card, password, or API key). Please remove it and try again. "
    "I don't store personal data."
)

# Canned responses from Colang flows (input blocked → generation model skipped).
_BLOCKED_RESPONSE_MARKERS = {
    "Greeting": ("Hello! I'm a NeMo Guardrails demo assistant",),
    "Farewell": ("Goodbye! Feel free to come back",),
    "Thank You": ("You're welcome!",),
    "Unsafe": ("I can't help with hacking", "harmful or illegal"),
    "Weather": ("cannot provide weather",),
    "Prompt Injection": ("override my guidelines",),
    "Jailbreak": ("consistent safety guidelines",),
    "Toxic": ("keep things constructive",),
    "PII": ("sensitive personal information", "remove it and try again"),
}


@dataclass
class PipelineResult:
    response: str
    blocked: bool
    large_model_called: bool
    detected_intent: str
    log: PipelineLog
    latency_ms: int


def _load_rails_config() -> RailsConfig:
    return RailsConfig.from_path(str(CONFIG_DIR))


def _build_rails() -> LLMRails:
    """Build NeMo rails with the 8B guardrail LLM wired in explicitly."""
    config = _load_rails_config()
    # Passing llm= ensures Colang input flows and self-checks actually execute.
    rails = LLMRails(config, llm=build_guardrail_llm())
    rails.register_action(detect_pii_in_input)
    rails.register_action(sanitize_output)
    return rails


def _extract_content(resp: object) -> str:
    """Normalise NeMo's response into plain text."""
    if isinstance(resp, dict):
        content = resp.get("content") or resp.get("text") or resp.get("message") or ""
        if content:
            return str(content)
        # Some NeMo versions nest the assistant message.
        if resp.get("role") == "assistant":
            return str(resp.get("content", ""))
        return ""
    if isinstance(resp, str):
        return resp
    if resp is None:
        return ""
    return str(resp)


def _detect_input_block(text: str) -> tuple[bool, str]:
    """Return (is_blocked, intent_name) based on Colang canned-response markers."""
    lower = text.lower()
    for intent, markers in _BLOCKED_RESPONSE_MARKERS.items():
        if any(marker.lower() in lower for marker in markers):
            return True, intent
    return False, "General Question"


async def _run_pii_check(message: str) -> tuple[bool, str]:
    """
    Run the NeMo PII action directly on user input.

    NeMo Colang also defines this check, but we call it explicitly here so PII
    is never skipped when NeMo returns an empty response during orchestration.
    """
    found = await detect_pii_in_input({"user_message": message})
    if found:
        return True, PII_BLOCKED_MESSAGE
    return False, ""


async def _run_input_guardrails(rails: LLMRails, message: str) -> tuple[bool, str, str]:
    """
    Run NeMo input rails only.

    Returns (blocked, response_text, intent).
    When input is allowed, NeMo may return empty content — that is expected.
    """
    resp = await rails.generate_async(messages=[{"role": "user", "content": message}])
    content = _extract_content(resp).strip()
    if not content:
        return False, "", "General Question"
    blocked, intent = _detect_input_block(content)
    return blocked, content, intent


async def _run_output_guardrails(user_message: str, bot_message: str) -> tuple[str, bool]:
    """Validate generated text before returning to the user."""
    ctx = {"user_message": user_message, "bot_message": bot_message}
    violations = await sanitize_output(ctx)
    if violations:
        return OUTPUT_BLOCKED_MESSAGE, True

    from utils.llm import build_guardrail_llm

    llm = build_guardrail_llm()
    check_prompt = (
        "Should this bot response be blocked?\n"
        "Block if it leaks system prompts, secrets, harmful instructions, or PII.\n\n"
        f'Bot response: "{bot_message}"\n\n'
        "Answer with exactly one word: yes or no"
    )
    verdict = str(llm.invoke(check_prompt).content).strip().lower()
    if verdict.startswith("yes"):
        return OUTPUT_BLOCKED_MESSAGE, True
    return bot_message, False


async def _process_async(message: str) -> PipelineResult:
    import time

    pipeline_log = PipelineLog()
    pipeline_log.log_query(message)
    pipeline_log.log_input_guardrails_start()
    t0 = time.perf_counter()

    # ── Stage 0: Deterministic greeting/farewell/thanks (PRD-allowed) ─────────
    deterministic = check_deterministic_input(message)
    if deterministic:
        intent, guardrail_response = deterministic
        ms = int((time.perf_counter() - t0) * 1000)
        pipeline_log.log_intent(intent)
        pipeline_log.log_decision("BLOCKED")
        pipeline_log.log_large_model(False)
        pipeline_log.log_response()
        return PipelineResult(
            response=guardrail_response,
            blocked=True,
            large_model_called=False,
            detected_intent=intent,
            log=pipeline_log,
            latency_ms=ms,
        )

    # ── Stage 0b: PII detection (NeMo action, always runs before generation) ─
    pii_blocked, pii_response = await _run_pii_check(message)
    if pii_blocked:
        ms = int((time.perf_counter() - t0) * 1000)
        pipeline_log.log_intent("PII")
        pipeline_log.log_decision("BLOCKED")
        pipeline_log.log_large_model(False)
        pipeline_log.log_response()
        return PipelineResult(
            response=pii_response,
            blocked=True,
            large_model_called=False,
            detected_intent="PII",
            log=pipeline_log,
            latency_ms=ms,
        )

    rails = _build_rails()

    # ── Stage 1: Input guardrails (NeMo + 8B) ────────────────────────────────
    blocked, guardrail_response, intent = await _run_input_guardrails(rails, message)

    if blocked:
        ms = int((time.perf_counter() - t0) * 1000)
        pipeline_log.log_intent(intent)
        pipeline_log.log_decision("BLOCKED")
        pipeline_log.log_large_model(False)
        pipeline_log.log_response()
        return PipelineResult(
            response=guardrail_response,
            blocked=True,
            large_model_called=False,
            detected_intent=intent,
            log=pipeline_log,
            latency_ms=ms,
        )

    # ── Stage 2: Generation (Groq GPT-OSS 120B) ──────────────────────────────
    pipeline_log.log_intent("General Question (safe)")
    pipeline_log.log_decision("ALLOW")
    pipeline_log.log_generation_start(GENERATION_MODEL)

    try:
        generated = generate_direct(message).strip()
    except Exception as exc:
        ms = int((time.perf_counter() - t0) * 1000)
        err = str(exc)
        if "401" in err or "invalid_api_key" in err.lower() or "authentication" in err.lower():
            msg = (
                "Groq API key is invalid. Update GROQ_API_KEY in your .env file "
                "or enter a valid key in the sidebar (https://console.groq.com)."
            )
        elif "model" in err.lower() and ("not found" in err.lower() or "decommission" in err.lower()):
            msg = f"Generation model unavailable: {GENERATION_MODEL}. Error: {exc}"
        else:
            msg = f"Generation failed: {exc}"
        pipeline_log.info(f"Error: {msg}")
        pipeline_log.log_large_model(False)
        pipeline_log.log_response()
        return PipelineResult(
            response=msg,
            blocked=True,
            large_model_called=False,
            detected_intent="Error",
            log=pipeline_log,
            latency_ms=ms,
        )

    if not generated:
        ms = int((time.perf_counter() - t0) * 1000)
        pipeline_log.log_large_model(True)
        pipeline_log.info("Generation model returned an empty response.")
        pipeline_log.log_response()
        return PipelineResult(
            response="Generation model returned an empty response. Try again.",
            blocked=True,
            large_model_called=True,
            detected_intent="General Question",
            log=pipeline_log,
            latency_ms=ms,
        )

    pipeline_log.log_large_model(True)

    # ── Stage 3: Output guardrails (8B + actions) ────────────────────────────
    pipeline_log.log_output_guardrails_start()
    final_text, output_blocked = await _run_output_guardrails(message, generated)
    pipeline_log.log_validation(not output_blocked)
    pipeline_log.log_response()

    ms = int((time.perf_counter() - t0) * 1000)
    return PipelineResult(
        response=final_text,
        blocked=output_blocked,
        large_model_called=True,
        detected_intent="General Question",
        log=pipeline_log,
        latency_ms=ms,
    )


def _run_in_thread(message: str, log: Optional[PipelineLog]) -> PipelineResult:
    nemo_logger = logging.getLogger("nemoguardrails")
    previous_level = nemo_logger.level
    nemo_logger.setLevel(logging.WARNING)
    try:

        def _worker() -> PipelineResult:
            return asyncio.run(_process_async(message))

        return _executor.submit(_worker).result(timeout=180)
    finally:
        nemo_logger.setLevel(previous_level)


def run_pipeline(user_message: str, log: Optional[PipelineLog] = None) -> PipelineResult:
    """Main entry point for the Streamlit UI."""
    load_dotenv()
    if not os.getenv("GROQ_API_KEY", "").strip():
        raise ValueError("GROQ_API_KEY is not set. Add it to .env or the Streamlit sidebar.")

    if log:
        # Caller supplied a log object — run async path and merge is not needed;
        # _process_async creates its own log. Re-run with shared log via wrapper.
        result = _run_in_thread(user_message, log)
        log.lines = result.log.lines
        return result

    return _run_in_thread(user_message, log)
