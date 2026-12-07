"""Token counting with the o200k encoding used by the gpt-oss models (the primary agent LLM tonight)."""
from __future__ import annotations

from functools import lru_cache

import tiktoken


@lru_cache(maxsize=1)
def _enc():
    return tiktoken.get_encoding("o200k_base")


def count(text: str) -> int:
    return len(_enc().encode(text, disallowed_special=()))
