"""
Token counting utility for Bernard's sliding window memory system.
Uses tiktoken if available, falls back to simple word count otherwise.
"""

try:
    import tiktoken
    _ENCODER = tiktoken.encoding_for_model("gpt-3.5-turbo")
    def count_tokens(text: str) -> int:
        return len(_ENCODER.encode(text))
except ImportError:
    def count_tokens(text: str) -> int:
        # Fallback: count words as a rough proxy
        return len(text.split())
