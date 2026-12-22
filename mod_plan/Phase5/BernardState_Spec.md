# Phase 5 – BernardState Specification

Defines the canonical schema, lifecycle, and mutator API for Bernard’s internal state object. This state is injected into each LLM turn (see Phase 4 Prompt Integration) and provides continuity across sessions and front-ends.

---
## 1. Scalar Fields
| Field | Type | Range / Notes |
|-------|------|---------------|
| `mood` | float | ‑1.0 (very negative) … +1.0 (very positive) |
| `energy` | float | 0.0 (exhausted) … 1.0 (fully alert) |
| `stress` | float | 0.0 … 1.0 – derived from error frequency / user tone |
| `conversation_id` | str | GUID assigned per active chat front-end |
| `last_active_ts` | float | Unix seconds – updated every turn |

### Future Extensible Fields
* `focus_topic` – optional string summarising current task.
* `social_bond.{person}` – dynamic dict mapping names to rapport score.

---
## 2. Mutator API (state_manager.py)
```python
class BernardState:
    def nudge_mood(self, delta: float):
        self.mood = clamp(self.mood + delta, -1, 1)

    def set_energy(self, value: float):
        self.energy = clamp(value, 0, 1)

    def register_conversation(self, conv_id: str):
        self.conversation_id = conv_id
```
All mutators must:
1. Clamp values into valid range.
2. Record change in an internal `history` deque (length 50) for analytics.

---
## 3. Persistence
* **Short-term**: live in-memory singleton.
* **Long-term**: serialize to SQLite table `state_snapshots(id, ts, json)` once per minute.
* On startup, load latest snapshot; if none, start with defaults.

---
## 4. Multi-Front-End Handling
* Each front-end passes its `conversation_id` when initiating.
* BernardState is shared; mood/energy evolve globally, not per device.
* UI may filter state fields it cares about.

---
## 5. Privacy Considerations
* PII (face IDs) live only in RAM; snapshots hash face IDs before persistence.
