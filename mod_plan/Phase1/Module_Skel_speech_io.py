"""Module Skeleton – speech_io.py

This file is **not executable code yet**. It documents the public API and internal
architecture we will implement during refactor Phase 1. All functions/classes are
stubs with type hints and doc-strings only.
"""

from typing import AsyncIterator
import asyncio

class SpeechIO:
    """Central asynchronous speech I/O manager.

    Exposes coroutine methods for:
      • listening to microphone and returning text
      • speaking given text via configurable TTS engine
      • background run loop for continual capture
    """

    def __init__(self, *, mic_index: int = 0, tts_mode: str = "local") -> None:
        """Configure audio devices and select TTS backend.
        Args:
            mic_index: OS device index for microphone.
            tts_mode: 'local' | 'polly'.
        """
        ...  # store params, init queues

    async def listen(self, timeout: float | None = None) -> str:
        """Block until user utterance is captured and transcribed.

        Returns cleaned UTF-8 string; raises SpeechTimeoutError if timeout.
        """
        ...

    async def speak(self, text: str) -> None:
        """Convert *text* to audio using selected engine and play through speakers."""
        ...

    def start_background(self) -> None:
        """Spawn internal tasks for continuous mic capture and phrase queueing."""
        ...

    async def _mic_loop(self) -> None:
        """Low-level microphone read → STT pipeline."""
        ...

    async def _play_loop(self) -> None:
        """Drain TTS queue and play audio."""
        ...

# Telemetry decorator example (to be implemented in llm_client)
def telemetry(fn):
    async def wrapper(*a, **kw):
        start = asyncio.get_event_loop().time()
        out = await fn(*a, **kw)
        dur = asyncio.get_event_loop().time() - start
        # TODO: log to Redis/hash map
        return out
    return wrapper
