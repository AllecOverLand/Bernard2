# Phase 2 – Camera Service Design

## Goals
1. **Single producer** owns the physical webcam.
2. **Zero-copy fan-out**: multiple consumers (MediaPipe, SmolVLM, future eye-tracker) receive frames without extra `cv2.VideoCapture` handles.
3. **Async-friendly** API compatible with `asyncio` loops.
4. Graceful degradation when camera missing or busy.

---
## High-Level Architecture
```
cv2.VideoCapture 0  ───►  FrameGrabber Task  ──┬──> queue 1  (MediaPipe)
                                             │
                                             └──> queue 2  (SmolVLM captions)
```
* **FrameGrabber** pulls frames at target FPS, stores last frame + timestamp.
* **FramePubSub** manages per-consumer asyncio.Queue with back-pressure (size 1).
* Consumers either `await camera.get_frame()` for latest copy **or** subscribe to a queue.

---
## Public API (camera_service.py)
```python
class CameraService:
    @classmethod
    async def instance(cls) -> "CameraService":
        ...  # singleton getter

    async def get_frame(self) -> tuple[np.ndarray, float]:
        """Return (BGR frame, unix_ts). Non-blocking; may return same frame if called faster than FPS."""

    def subscribe(self) -> AsyncIterator[tuple[np.ndarray, float]]:
        """Yield latest frames forever. Consumer must `async for` or `break` to close iterator."""

    async def shutdown(self) -> None: ...
```

---
## Error Handling & Reconnect
* If `cv2.VideoCapture.read()` fails, retry at 1 Hz; after 5 failures raise `CameraUnavailableError` logged by sensors.
* Hot-unplug detection: consecutive failures > 30 s marks camera offline; consumers receive `None` until recovery.

---
## Performance Targets
* ≤2 ms overhead per frame compared to direct `VideoCapture`.
* 720p30 sustainable on laptop CPU < 20 % usage (bench via `scripts/bench_camera.py`).

---
## Telemetry
* Expose `camera.frames_total`, `camera.frames_dropped` via Prometheus endpoint.

---
## Implementation Steps
1. Create `camera_service.py` skeleton.
2. Integrate into standalone test `tests/camera_loop.py`.
3. Replace direct `cv2.VideoCapture` in `sensors/vision.py` and `vision_module.py` with service.
4. Remove second capture handle from SmolVLM path.
5. Update docs and run full integration tests.
