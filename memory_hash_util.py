"""
Lightweight hash and similarity utilities for modular memory ingestion (vision/sensory).
Can be extended for image hashing if Pillow/imagehash is installed.
"""
import hashlib
import difflib
from typing import Optional

def scene_text_hash(text: str) -> str:
    """Return a simple SHA1 hash of a scene description."""
    return hashlib.sha1(text.strip().encode('utf-8')).hexdigest()

def scene_text_similarity(a: str, b: str) -> float:
    """Return a similarity ratio between two scene descriptions (0.0-1.0)."""
    return difflib.SequenceMatcher(None, a, b).ratio()

def is_scene_different(new_text: str, last_text: Optional[str], hash_threshold: float = 0.7) -> bool:
    """
    Decide if the new scene description is 'different enough' from the last.
    Uses both hash and similarity ratio for robustness.
    """
    if not last_text:
        return True
    if scene_text_hash(new_text) == scene_text_hash(last_text):
        return False
    sim = scene_text_similarity(new_text, last_text)
    return sim < hash_threshold
