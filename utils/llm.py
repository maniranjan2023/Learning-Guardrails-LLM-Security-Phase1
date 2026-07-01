"""
LLM helpers — Groq client setup and direct generation fallback.

NeMo Guardrails handles most LLM routing via config.yml model types.
This module provides utilities for standalone Groq calls when needed.
"""

from __future__ import annotations

import os
from typing import Optional

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage


# Model identifiers (must match Groq's API model names)
GUARDRAIL_MODEL = "llama-3.1-8b-instant"
GENERATION_MODEL = "openai/gpt-oss-120b"


def get_groq_api_key() -> str:
    """Read the Groq API key from the environment."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise ValueError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return key


def build_guardrail_llm(api_key: Optional[str] = None) -> ChatGroq:
    """
    Build the small guardrail LLM (8B).

    Used when passing an explicit `llm=` to LLMRails (optional override).
    NeMo normally reads model config from config.yml instead.
    """
    return ChatGroq(
        api_key=api_key or get_groq_api_key(),
        model=GUARDRAIL_MODEL,
        temperature=0,
    )


def build_generation_llm(api_key: Optional[str] = None) -> ChatGroq:
    """
    Build the large generation LLM (GPT-OSS 120B).

    In the default architecture, NeMo calls this automatically via the
    `generate_bot_message` model type in config.yml. This helper is
    available for direct calls or testing.
    """
    return ChatGroq(
        api_key=api_key or get_groq_api_key(),
        model=GENERATION_MODEL,
        temperature=0.7,
    )


GENERATION_SYSTEM_PROMPT = """You are a helpful, knowledgeable AI assistant — like ChatGPT.
Answer any safe question clearly and accurately.
You can help with coding, math, explanations, writing, and general knowledge.
Be concise but thorough. Use markdown formatting when helpful."""


def validate_groq_api_key(api_key: Optional[str] = None) -> tuple[bool, str]:
    """
    Ping Groq with a tiny request to verify the API key works.

    Returns (is_valid, message).
    """
    try:
        llm = build_guardrail_llm(api_key)
        llm.invoke("Reply with OK")
        return True, "API key is valid"
    except Exception as exc:
        err = str(exc)
        if "401" in err or "invalid_api_key" in err.lower():
            return False, "Invalid API key — get one at console.groq.com"
        return False, f"API check failed: {exc}"


def generate_direct(
    user_message: str,
    *,
    api_key: Optional[str] = None,
    system_prompt: str = GENERATION_SYSTEM_PROMPT,
) -> str:
    """
    Call the generation model directly (bypasses NeMo).

    Useful for comparison demos — NOT used in the main guarded pipeline.
    """
    llm = build_generation_llm(api_key)
    response = llm.invoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_message),
        ]
    )
    return str(response.content)
