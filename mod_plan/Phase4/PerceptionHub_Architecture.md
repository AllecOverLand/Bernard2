# Phase 4 – PerceptionHub Architecture

## 1. Purpose
Fuse disparate sensor rows from the Unified Data Stream (Phase 3) into a concise situational summary (≤ 60 tokens) and optional structured JSON.

## 2. High-Level Dataflow
```
      Redis Stream (agi:data)
              │  (XREAD)
              ▼
   StreamWindow (30 s horizon)
              │  snapshot()
              ▼
  PerceptionHub.fuse(snapshot)  ─────►  summary str  (≤60 tokens)
              │                          structured_state dict
              ▼
        caches / dedupe
```

## 3. Public API
```python
class PerceptionHub:
    def __init__(self, horizon: int = 30):
        ...  # spawn stream_reader

    def summarize(self) -> str:
        """Return ≤60-token human-readable summary."""

    def get_structured_state(self) -> dict:
        """Return raw fused JSON for analytics / fine-tuning."""

    async def shutdown(self): ...
```

• `summarize()` is **pure** (no I/O); it works off in-memory buffers.  
• Caches last summary hash; if unchanged, returns cached string → saves tokens.

## 4. Internal Components
| Component | File | Responsibility |
|-----------|------|----------------|
| `data_sub.StreamWindow` | Phase 3 | Maintain per-sensor deque of recent rows. |
| `FusionEngine` | phase4/fusion.py | Deduplicate + cluster events. |
| `TemplateRenderer` | phase4/templates.py | Convert fused dict → natural language. |
| `StateIntegrator` | phase4/state_integration.py | Pulls `BernardState` scalars into summary. |

## 5. Fusion Algorithm (Pseudo-code)
```python
for source, rows in snapshot.items():
    if source.startswith("vision.face"):
        cluster_by_face_id(rows)
    elif source == "sense_hat":
        take_last(rows)
    ...
result = {
    "faces": [...],
    "pose": {...},
    "env": {...},
}
```

## 6. Performance Targets
* End-to-end `summarize()` < 4 ms on 4-core CPU.
* Memory footprint < 5 MB for 10-min horizon, 30 sensors.

## 7. Failure Modes
* If Redis down → window freezes; `summarize()` returns "(no new sensor data)" and logs.
* If summary >60 tokens → hard-truncate with ellipsis, record metric.

## 8. Extensibility
* New sensor only needs `source` naming convention and a renderer template snippet.
* Future ML summarizer can replace `TemplateRenderer.render()` while keeping API stable.
