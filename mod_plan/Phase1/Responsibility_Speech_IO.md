# Responsibility Audit – Speech I/O

## Overview
Handles all microphone capture, wake-word detection, speech-to-text (STT), and text-to-speech (TTS) playback so that the core loop deals only with plain text in/out.

## Current Implementation
* Implemented directly in `main.py` via `speech_recognition`, `pyttsx3`, and optionally AWS Polly.
* Blocking microphone reads occasionally stall the event loop.
* Two TTS paths create branching complexity.

## Pain Points
1. Blocking calls and global variables inside `main.py`.
2. Inconsistent retry / error handling around audio device failures.
3. Latency spikes when STT + intent classification are serial.
4. No unified telemetry around token or audio length.

## Extraction Tasks
1. Identify all mic-capture, STT, and TTS code blocks (≈ lines 200-450 & 900-1000).
2. Move into `speech_io.py` as an **async** class:
   ```python
   class SpeechIO:
       async def listen() -> str: ...
       async def speak(text: str) -> None: ...
       def start_background() -> None: ...  # creates internal tasks
   ```
3. Remove direct `speech_recognition.Microphone` usage from `main.py`; delegate to `await speech.listen()`.
4. Select one TTS engine (keep Polly as fallback) and expose via config flag.
5. Add telemetry decorator to record «audio_seconds_in/out» per turn.

## Acceptance Criteria
* `speech_io.listen()` never blocks the event loop (> 50 ms).
* STT errors are propagated with rich exceptions, not swallowed.
* Selecting `--local-tts` or `--polly` flag switches engines without code changes.
* Unit test simulates mic input and verifies returned text.
