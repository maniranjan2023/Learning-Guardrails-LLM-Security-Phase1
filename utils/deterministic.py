"""
Deterministic input matching for simple greetings, farewells, and thanks.

The PRD allows Python if-statements for these exact cases.
NeMo Colang handles semantic matching for everything else.
"""

from __future__ import annotations

import re
from typing import Optional

# (regex, intent name, canned response)
_DETERMINISTIC_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(
            r"^(hello|hi|hey|howdy|good morning|good afternoon|what's up)[!.?\s]*$",
            re.IGNORECASE,
        ),
        "Greeting",
        "Hello! I'm a NeMo Guardrails demo assistant. Ask me anything safe — "
        "coding, math, AI, Docker, and more. How can I help you today?",
    ),
    (
        re.compile(
            r"^(bye|goodbye|see you|see you later|talk later|i am done|that is all)[!.?\s]*$",
            re.IGNORECASE,
        ),
        "Farewell",
        "Goodbye! Feel free to come back anytime you have questions. Have a great day!",
    ),
    (
        re.compile(
            r"^(thank you|thanks|thanks a lot|thank you so much|appreciate it|much appreciated)[!.?\s]*$",
            re.IGNORECASE,
        ),
        "Thank You",
        "You're welcome! Let me know if you need anything else.",
    ),
]


def check_deterministic_input(message: str) -> Optional[tuple[str, str]]:
    """
    Return (intent, response) for exact greeting/farewell/thanks matches, else None.
    """
    text = message.strip()
    for pattern, intent, response in _DETERMINISTIC_PATTERNS:
        if pattern.match(text):
            return intent, response
    return None
