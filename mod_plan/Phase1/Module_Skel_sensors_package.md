# Module Skeleton – sensors package

This document describes the structure of the future `sensors/` package that will replace the earlier idea of a single `sensor_bridge.py`.

```
bernard2/
└── sensors/
    ├── __init__.py          # orchestrator & registry
    ├── vision.py            # MediaPipe + SmolVLM consumer (uses camera_service)
    ├── sense_hat.py         # Env & IMU readings
    ├── audio_vad.py         # (future) Voice activity / speaker diarization
    └── <new_sensors>.py
```

## Public API (sensors/__init__.py)
```python
async def run_all(pub):
    """Launch all registered sensor coroutines as background tasks."""

async def shutdown():
    """Cancel all running sensor tasks and close resources."""
```

Each sensor module must expose a subclass of `BaseSensor` with:
```python
class BaseSensor:
    name: str  # unique
    async def run(self, pub): ...  # infinite loop emitting rows
    async def shutdown(self): ...
```

## Publishing Contract
* **pub** is an async callable `pub(source: str, data: dict) -> None` provided by main.
* Data is JSON-serializable; camera frames are not sent—only derived metadata / encodings.

## Concurrency Model
* Each sensor runs in its own `asyncio.Task`; failures are logged and sensor restarted.
* Vision sensor holds the single camera lock via `camera_service`.

## Acceptance Checklist
* Adding a new sensor requires only dropping a `<sensor>.py` implementing `BaseSensor`.
* `await sensors.run_all(pub)` returns immediately; sensors run in background.
* `await sensors.shutdown()` cancels tasks within 2 s.
