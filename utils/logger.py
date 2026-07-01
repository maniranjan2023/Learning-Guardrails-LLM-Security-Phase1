"""
Structured pipeline logging.

Every stage of the guardrail pipeline prints clear, readable log lines
so beginners can follow exactly what NeMo is doing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


Decision = Literal["ALLOW", "BLOCKED"]


@dataclass
class PipelineLog:
    """Collects log lines for display in the Streamlit UI and console."""

    lines: list[str] = field(default_factory=list)

    def _stamp(self, message: str) -> str:
        ts = datetime.now().strftime("%H:%M:%S")
        return f"[{ts}] {message}"

    def info(self, message: str) -> None:
        line = self._stamp(message)
        self.lines.append(line)
        print(line)

    def section(self, title: str) -> None:
        self.info(f"-- {title} --")

    def log_query(self, query: str) -> None:
        self.section("Incoming Query")
        self.info(f'User: "{query}"')

    def log_input_guardrails_start(self) -> None:
        self.section("Running Input Guardrails")

    def log_intent(self, intent: str) -> None:
        self.info(f"Detected Intent: {intent}")

    def log_decision(self, decision: Decision) -> None:
        self.info(f"Decision: {decision}")

    def log_large_model(self, called: bool) -> None:
        self.info(f"Large Model Called: {'YES' if called else 'NO'}")

    def log_generation_start(self, model_name: str = "openai/gpt-oss-120b") -> None:
        self.section(f"Calling Large Model ({model_name})")

    def log_output_guardrails_start(self) -> None:
        self.section("Running Output Guardrails")

    def log_validation(self, passed: bool) -> None:
        status = "Validation Passed" if passed else "Validation Failed — Response Blocked"
        self.info(status)

    def log_response(self) -> None:
        self.section("Returning Response")

    def as_text(self) -> str:
        return "\n".join(self.lines)
