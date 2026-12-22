# Phase 4 – Prompt Integration Strategy

Describes how `main.py` (post-refactor) assembles the chat context with PerceptionHub’s summary and structured state while keeping token usage predictable.

---
## 1. Turn Assembly Helper (inside llm_client.py)
```python
from perception_hub import hub  # singleton created at startup
from state_manager import BernardState

async def build_turn(history: list[dict], user_msg: str) -> list[dict]:
    persona_block = {"role": "system", "content": BERNARD_PERSONA}

    # Dynamic perception summary (may be empty string)
    senses = hub.summarize()
    senses_block = {"role": "system", "name": "senses", "content": senses} if senses else None

    # Internal state
    state_block = {
        "role": "system", "name": "bernard_state", "content": json.dumps(BernardState().to_json())
    }

    turn = [persona_block]
    if senses_block:
        turn.append(senses_block)
    turn.append(state_block)
    turn.extend(history)
    turn.append({"role": "user", "content": user_msg})
    return turn
```

## 2. Sliding-Window & Token Cap
* `llm_client` counts tokens for each block.
* History truncated first; persona block never trimmed.
* If still over the 8 k limit, drop `senses_block` but log metric.

## 3. Function Call Injection
If `IntentRouter.route()` decides to supply tools, the `tools` array and corresponding JSON schema are passed alongside `turn` to `openai.ChatCompletion`.

## 4. Example Turn
```jsonc
[
  {"role":"system","content":"You are Bernard..."},
  {"role":"system","name":"senses","content":"Rod typing at desk; room 23 °C."},
  {"role":"system","name":"bernard_state","content":"{\"mood\":0.2,...}"},
  {"role":"assistant","content":"Hi, how can I help?"},
  {"role":"user","content":"What time is it?"}
]
```

## 5. Telemetry
* `llm_client` logs tokens in/out, cost, presence/absence of senses block.
