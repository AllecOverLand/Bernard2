# Phase 3 – PerceptionHub Read Helpers

This document outlines how PerceptionHub consumes the Redis data stream and maintains an in-memory window of recent sensor events for summarization.

---
## 1. Helper Module: `data_sub.py`
```python
import aioredis, asyncio, json, os, time
from collections import defaultdict, deque

STREAM_KEY = os.getenv("AGI_STREAM", "agi:data")
WINDOW_SECONDS = 30  # configurable horizon

class StreamWindow:
    """Maintains a time-bounded deque per source."""

    def __init__(self, horizon: float = WINDOW_SECONDS):
        self.horizon = horizon
        self.buffers = defaultdict(lambda: deque())

    def add(self, source: str, row: dict):
        self.buffers[source].append(row)
        self.trim(source)

    def trim(self, source: str):
        cutoff = time.time() - self.horizon
        buf = self.buffers[source]
        while buf and buf[0]["ts"] < cutoff:
            buf.popleft()

    def snapshot(self) -> dict:
        """Return {source: [rows]} for downstream fusion."""
        return {s: list(buf) for s, buf in self.buffers.items()}

async def stream_reader(window: StreamWindow, last_id: str = "$"):
    redis = await aioredis.from_url("redis://localhost")
    while True:
        resp = await redis.xread({STREAM_KEY: last_id}, block=1000, count=100)
        if not resp:
            continue
        for _key, messages in resp:
            for msg_id, fields in messages:
                last_id = msg_id
                row = {k.decode(): json.loads(v) if k == b"payload" else float(v) if k == b"ts" else v.decode() for k, v in fields.items()}
                window.add(row["source"], row)
```

---
## 2. Integration in `PerceptionHub`
```python
class PerceptionHub:
    def __init__(self, horizon=30):
        self.window = StreamWindow(horizon)
        self.reader_task = asyncio.create_task(stream_reader(self.window))

    def summarize(self) -> str:
        snapshot = self.window.snapshot()
        # ... generate ≤60-token summary ...
```

---
## 3. Performance & Back-pressure
* Reader uses `XREAD BLOCK 1000` to wait up to 1 s.
* Summarizer works on local memory; no Redis call inside prompt loop.
* Horizon trim keeps memory O(sensors × fps × horizon) ≈ small.

---
## 4. Testing
1. Mock Redis with fakeredis in `tests/test_stream_window.py`.
2. Feed 10 k rows, ensure memory stays < 5 MB and snapshot returns expected counts.
