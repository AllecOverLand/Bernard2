# Phase 5 – Token Budget Strategy

Ensures Bernard stays within model context limits and cost targets while preserving conversational quality.

---
## 1. Limits
* **Model**: o4-mini / gpt-4o mini ‑ 128k hard cap, but cost rises sharply.  
* **Target cap**: 8k tokens per request (configurable; default 6k).  
* **Senses summary**: ≤ 60 tokens.  
* **Internal state JSON**: ≤ 40 tokens.

---
## 2. Block Pruning Order
1. Assistant/system messages beyond sliding window.  
2. Raw user messages beyond window.  
3. `senses` block if history still > cap (rare).  
4. Internal state block (as last resort; avoid if possible).  
5. Hard fail with warning if still > cap.

Sliding window size is auto-scaled: `window_tokens = cap * 0.6`.

---
## 3. Hash Cache
* Compute SHA1 of `senses` and `internal_state`.  
* If unchanged from previous turn, do **not** re-insert → model context identical tokens drop.

---
## 4. Cost Telemetry & Alerting
* `llm_tokens_in_total`, `llm_tokens_out_total`, `llm_cost_usd_total` counters.
* Budget alert when daily cost > USD 0.50; Bernard warns operator.

---
## 5. Implementation Hooks
* `llm_client.chat()` counts tokens via tiktoken before call.  
* Moves older history into `MemoryManager.add()` when pruned; recalls via semantic search.

---
## 6. Testing
* `tests/test_token_budget.py` constructs synthetic history to exceed cap, asserts pruning sequence.
