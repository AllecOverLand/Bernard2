# Phase 5 – LLM Telemetry

Captures detailed metrics for every LLM request to monitor latency, token usage, and cost.

---
## 1. Decorator Design
```python
from functools import wraps
import time, tiktoken, openai

async def tracked_chat(fn):
    @wraps(fn)
    async def wrapper(*args, **kwargs):
        start = time.perf_counter()
        prompt_tokens = tiktoken.count_tokens(kwargs["messages"])
        resp = await fn(*args, **kwargs)
        dur = time.perf_counter() - start
        completion_tokens = resp.usage.total_tokens - prompt_tokens
        cost = (prompt_tokens * PRICE_IN + completion_tokens * PRICE_OUT) / 1000
        await publish_metrics(prompt_tokens, completion_tokens, dur, cost)
        return resp
    return wrapper
```
*Applied to* `llm_client.chat` and `chat_with_tools`.

---
## 2. Metrics Keys (Prometheus style)
| Metric | Type | Description |
|--------|------|-------------|
| `llm_prompt_tokens_total` | counter | Sum of prompt tokens |
| `llm_completion_tokens_total` | counter | Sum of completion tokens |
| `llm_request_latency_seconds` | summary | P50, P95 latency |
| `llm_cost_usd_total` | counter | Estimated USD spend |

---
## 3. Alert Thresholds
* **Latency**: p95 > 8 s over 5 min → warn.
* **Daily Cost**: > $0.50 → alert.
* **Token Leak**: single request >12k tokens → critical.

---
## 4. Exporter
* Metrics pushed to Redis hash `agi:stats` and scraped by `/metrics` HTTP endpoint (aiohttp mini server).

---
## 5. Testing
* `tests/test_telemetry.py` mocks OpenAI response; asserts counters increment.
