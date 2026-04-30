"""Input sanitisation utilities applied to every user query before processing."""
from __future__ import annotations

import re
import unicodedata


_MAX_QUERY_LEN = 2000

# Characters that have no business in a natural-language question
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Basic prompt-injection markers (LLM-level guard — the real guard is SQL validation)
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.I),
    re.compile(r"you\s+are\s+now", re.I),
    re.compile(r"disregard\s+(all\s+)?prior", re.I),
    re.compile(r"system\s*:\s*", re.I),
]


def sanitize_user_input(text: str) -> str:
    """
    Clean raw user input before it is embedded in an LLM prompt.

    - NFC-normalise unicode
    - Strip control characters
    - Collapse whitespace
    - Truncate to maximum length
    - Raise ValueError on prompt-injection attempts
    """
    if not isinstance(text, str):
        raise ValueError("Query must be a string")

    # Unicode normalisation (NFC is canonical decomposition → composition)
    text = unicodedata.normalize("NFC", text)

    # Remove non-printable control characters (keep newlines/tabs)
    text = _CONTROL_CHAR_RE.sub("", text)

    # Collapse runs of whitespace to a single space
    text = re.sub(r"\s+", " ", text).strip()

    # Hard length cap
    if len(text) > _MAX_QUERY_LEN:
        text = text[:_MAX_QUERY_LEN]

    # Check for obvious prompt-injection attempts
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            raise ValueError(
                "Query contains patterns that look like prompt-injection attempts. "
                "Please rephrase your question."
            )

    return text
