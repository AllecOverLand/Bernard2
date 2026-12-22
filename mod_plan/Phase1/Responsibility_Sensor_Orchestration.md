# Responsibility Audit – Sensor Orchestration

## Overview
Controls lifecycle and concurrency of all physical & virtual sensors (vision, hands, pose, sense-HAT, future devices). Provides unified start/stop and publishes outputs to the data stream.

## Current Implementation
* Vision modules started as separate `subprocess.Popen` or threads inside `main.py`.
* Other sensors (dictation, accelerometer) each open their own loop.
* No coordinated cancellation; exit leaks orphan threads.

## Pain Points
1. Race conditions when multiple sensors write to DB simultaneously (SQLite locked).
2. Duplicate camera access between MediaPipe and SmolVLM vision.
3. Blocking `while True` loops impede graceful shutdown.
4. Hard-coded frequency per sensor; wastes CPU.

## Extraction Tasks
1. Package rename: `sensors/` with `__init__.py` that exposes helper `run_all()`.
2. Each sensor module implements:
   ```python
   class BaseSensor:
       async def run(self, pub): ...  # infinite async generator
       async def shutdown(self): ...
   ```
3. Central `sensors.__init__` does:  
   ```python
   async def run_all(pub):
       tasks = [asyncio.create_task(s.run(pub)) for s in INSTALLED]
       await asyncio.gather(*tasks)
   ```
4. Use the shared `camera_service` in vision sensor to avoid conflicts.
5. Provide graceful `asyncio.Event` for shutdown signalled by `main.py`.

## Acceptance Criteria
* Starting sensors via `await sensors.run_all(pub)` never blocks prompt loop.
* Ctrl-C or fatal error triggers clean cancellation within 2 seconds.
* Camera lock occurs only once (proved by logging ID of `cv2.VideoCapture`).
