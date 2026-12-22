# Phase 2 – Vision Modules Migration Plan

This document details how the existing MediaPipe (`mp_vision_module.py`) and SmolVLM (`vision_module.py`) code will adopt the new `camera_service` API.

---
## Current Capture Points
| Module | File | Capture Call |
|--------|------|--------------|
| MediaPipe tracker | `mp_vision_module.py` | `cv2.VideoCapture(WEBCAM_INDEX)` inside `main()` |
| SmolVLM captions | `vision_module.py` | `cap = cv2.VideoCapture(WEBCAM_INDEX)` in `capture_image_and_encode()` |

Both create independent `VideoCapture` handles → contention.

---
## Migration Steps
1. **Import service**
   ```python
   from camera_service import CameraService
   camera = await CameraService.instance()
   ```
2. **MediaPipe Replacement**
   * Delete local `cap = cv2.VideoCapture(...)` lines.
   * Replace frame grab with:
     ```python
     frame, ts = await camera.get_frame()
     ```
   * No change to downstream MediaPipe logic.
3. **SmolVLM Replacement**
   * Remove `cap = cv2.VideoCapture` in `capture_image_and_encode()`.
   * Function now receives frame from service:
     ```python
     async def capture_image_and_encode(camera):
         frame, _ = await camera.get_frame()
     ```
   * Update callers to pass camera instance.
4. **Sensor Package Integration**
   * Vision sensor (`sensors/vision.py`) will call the same service, but subscribe via iterator when continuous streaming is needed.
5. **Fallback Handling**
   * If `CameraUnavailableError`, vision sensor logs and sends status row to data stream so PerceptionHub knows vision is offline.

---
## Testing Checklist
1. Unit: `tests/test_camera_service.py` mocks frames and asserts both modules consume same frame.
2. Integration: run Bernard for 5 min, assert no `VideoCapture` collisions (`lsof` on Linux, handle count on Windows).
3. Performance: compare FPS before/after; expect ≤5 % drop.
