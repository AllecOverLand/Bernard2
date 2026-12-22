# Responsibility Audit – LLM Loop & Prompt Assembly

## Overview
Central control loop that constructs the conversational context, injects persona, perceptions, and feeds user input to the model. Also handles function/tool call outputs.

## Current Implementation
* Giant `while True` in `main.py` (~400 lines).
* Builds `conversation` list each turn with persona + sensor text + history.
* Directly calls `openai.ChatCompletion.create(...)`.
* Parses function_call manually; error handling scattered.

## Pain Points
1. Token bloat – no sliding window, full history grows indefinitely.
2. Retry logic inconsistent – some errors swallowed, some crash.
3. Mixing of prompting strategy with business logic makes tuning risky.
4. No telemetry on tokens or latency.

## Extraction Tasks
1. Create `llm_client.py` exposing:
   ```python
   class LLMClient:
       async def chat(turn: list[dict]) -> dict: ...  # returns OpenAI/Anthropic raw response
       async def call_with_tools(turn: list[dict], tools: list) -> dict
   ```
2. Prompt assembly helper:
   ```python
   def build_turn(persona: str, senses: str, history: list, user: str) -> list[dict]
   ```
3. Implement sliding-window history (e.g. last 2000 tokens) + memory retrieval.
4. Inject telemetry decorator recording tokens-in/out, latency, cost.
5. Add structured error mapping to retry policy (rate-limit, timeout, etc.).

## Acceptance Criteria
* Hard cap on prompt tokens (configurable; default 8 k).
* ≥99 % of calls succeed under high load (shown in log).
* Function call parsing handled centrally; downstream code just sees a dict.
