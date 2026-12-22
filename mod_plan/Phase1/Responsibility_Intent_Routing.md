# Responsibility Audit – Intent Routing

## Overview
Maps parsed user text (from STT or typed) to tool/function calls, including fallback chat responses.  
Current design uses an LLM “intent classifier” prompt every turn.

## Current Implementation
* In `main.py`: builds a classification prompt → calls OpenAI → selects tool.
* Tool execution code interleaved with decision logic.
* High latency (LLM call) on every utterance.

## Pain Points
1. Latency for voice: user waits ~2 s before Bernard reacts.
2. No confidence threshold → false‐positives trigger wrong tools.
3. Hard-coded `if/elif` branches scattered through `main.py`.
4. No unit tests around routing accuracy.

## Extraction Tasks
1. Copy routing logic into `intent_router.py` exposing:
   ```python
   class IntentRouter:
       async def classify(text: str) -> dict:  # {"intent": str, "score": float}
       async def route(text: str) -> str | ToolCallResult
   ```
2. Introduce fast local Intent model (mini-BERT ONNX) and only fall back to LLM when `score < 0.8`.
3. Centralize tool metadata (`tools.json`) so new tools auto-register.
4. Add retry & timeout strategy for external LLM call.
5. Unit-test matrix: (input, expected_intent) to achieve ≥90 % accuracy.

## Acceptance Criteria
* Average latency ≤ 300 ms for high-confidence intents.
* Mis-route rate ≤ 5 % on regression suite.
* Adding a tool requires only editing `tools.json`, not code.
