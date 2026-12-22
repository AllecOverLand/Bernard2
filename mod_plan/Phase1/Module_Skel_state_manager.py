"""Module Skeleton – state_manager.py

Maintains Bernard's internal and session state: mood, energy, conversation IDs,
face identity cache, etc. Pure interface + docstrings only.
"""

from __future__ import annotations
from typing import Dict, Any
import asyncio

class BernardState:
    """Singleton-like state container accessible across modules."""

    _instance = None
    _lock = asyncio.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.reset()

    def reset(self):
        """Reset all scalar feelings and caches to defaults."""
        self.mood: float = 0.0            # -1 … +1
        self.energy: float = 1.0          # 0 … 1
        self.social_bond: Dict[str, float] = {}
        self.conversation_id: str | None = None
        self.face_cache: Dict[str, str] = {}  # face_id -> display_name
        # add more as needed

    def to_json(self) -> Dict[str, Any]:
        """Return structured state for logs or PerceptionHub."""
        return {
            "mood": self.mood,
            "energy": self.energy,
            "social_bond": self.social_bond,
            "conversation_id": self.conversation_id,
        }

    # Example mutator helpers (to be implemented)
    def nudge_mood(self, delta: float): ...
    def set_face_name(self, face_id: str, name: str): ...
