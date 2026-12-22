"""Speech I/O module extracted from main.py

This module centralises all microphone listening and text-to-speech output so that
other parts of Bernard can call a clean async API.

Functions are intentionally thin wrappers around the existing synchronous
implementations to keep Phase-1 extraction risk-free.  Once validated, they can
be refactored to use background tasks, queues, or AWS Polly streaming.
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pyttsx3
import boto3
import speech_recognition as sr
from pydub import AudioSegment
from pydub.playback import play

# ---------------------------------------------------------------------------
# TTS CONFIGURATION
# ---------------------------------------------------------------------------
_POLLY_CLIENT = boto3.client("polly", region_name="us-west-2")
ENGINE = pyttsx3.init()
DAVID_VOICE_ID = (
    "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\TTS_MS_EN-US_DAVID_11.0"
)
ENGINE.setProperty("voice", DAVID_VOICE_ID)


async def speak(text: str, voice: str = "local") -> None:
    """Convert *text* to speech synchronously.

    For Phase-1 we keep the blocking behaviour identical to the old code so as
    not to introduce timing issues.  Later phases can schedule this in an
    executor or a separate process.
    """
    if voice == "polly":
        _speak_polly(text)
    else:
        _speak_local(text)


def _speak_local(text: str) -> None:
    ENGINE.say(text)
    ENGINE.runAndWait()


def _speak_polly(text: str) -> None:
    resp = _POLLY_CLIENT.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Matthew")
    tmp = Path("assistant_response.mp3")
    tmp.write_bytes(resp["AudioStream"].read())
    audio = AudioSegment.from_mp3(tmp)
    play(audio)
    try:
        tmp.unlink()
    except FileNotFoundError:
        pass


# ---------------------------------------------------------------------------
# STT CONFIGURATION
# ---------------------------------------------------------------------------
_RECOGNISER = sr.Recognizer()
_RECOGNISER.pause_threshold = 1.5
_RECOGNISER.energy_threshold = 300  # Fixed per memory note
_RECOGNISER.dynamic_energy_threshold = False


async def listen(max_retries: int = 3) -> str:
    """Capture audio from the default microphone and return recognised text.

    Mimics behaviour of *get_microphone_input* from the original *main.py* but
    exposed as *async* so callers can *await* it.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _listen_sync, max_retries)


def _listen_sync(max_retries: int) -> str:
    for attempt in range(max_retries + 1):
        try:
            with sr.Microphone() as source:
                print("[SpeechIO] Listening…")
                audio = _RECOGNISER.listen(source, timeout=5, phrase_time_limit=None)
        except sr.WaitTimeoutError:
            if attempt < max_retries:
                print("[SpeechIO] No speech detected, retrying…")
                continue
            return ""
        try:
            return _RECOGNISER.recognize_google(audio).strip().lower()
        except sr.UnknownValueError:
            if attempt < max_retries:
                print("[SpeechIO] Unintelligible speech, retrying…")
                continue
            return ""
        except sr.RequestError as e:
            print(f"[SpeechIO] Speech recognition service error: {e}")
            return ""
    return ""  # fallback
