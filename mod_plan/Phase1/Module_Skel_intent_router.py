"""Module Skeleton – intent_router.py

Defines the IntentRouter responsible for interpreting user utterances and routing to
appropriate tools or fallback chat. Only interfaces and docstrings for now.
"""

from __future__ import annotations
from typing import Dict, Any, Callable, Awaitable
import asyncio

class IntentRouter:
    """High-level intent router.

    1. Fast local model → returns intent + confidence.
    2. If confidence too low, falls back to LLM classification.
    3. Executes the mapped tool or returns a chat response.
    """

    def __init__(self, local_model_path: str | None = None):
        """Load ONNX/BERT model if provided; otherwise use heuristic regex fallback."""
        ...

    async def classify(self, text: str) -> Dict[str, Any]:
        """Return {"intent": str, "score": float}. Does **not** call external tools."""
        ...

    async def route(self, text: str, tools: Dict[str, Callable[[str], Awaitable[Any]]]) -> Any:
        """Run the tool mapped to intent or return str chat reply.

        Args:
            text: user utterance
            tools: mapping intent → coroutine function
        """
        ...

    # internal helpers
    async def _fast_model(self, text: str) -> tuple[str, float]: ...
    async def _llm_fallback(self, text: str) -> tuple[str, float]: ...
