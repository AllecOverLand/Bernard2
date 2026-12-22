# Phase 3 – Sensor Write Helpers

Defines the helper functions and conventions each sensor module will use to publish rows into the Redis data stream.

---
## 1. Helper Module: `data_pub.py`
```python
import json, aioredis, os

STREAM_KEY = os.getenv("AGI_STREAM", "agi:data")

async def get_redis():
    # singleton connection
    ...

async def publish(source: str, payload: dict):
    """Serialize payload and XADD to stream with maxlen trim."""
    entry = {
        "source": source,
        "ts": time.time(),
        "payload": json.dumps(payload, separators=(',', ':')),
    }
    await redis.xadd(STREAM_KEY, entry, maxlen=10000, approximate=True)
```

## 2. Usage Pattern in a Sensor
```python
from data_pub import publish

async def run(pub=publish):
    while True:
        data = collect_sensor_data()
        await pub("sense_hat", data)
        await asyncio.sleep(1)
```

## 3. Guidelines
* **source** string format: `<sensor>.<submodule>` – ex: `vision.pose`.
* Keep payload <= 1 KB. If larger, compress or summarize first.
* Include confidence/quality fields so PerceptionHub can decide relevancy.

## 4. Error Handling
* `publish()` catches connection errors, logs, and retries with exponential backoff.
* Sensor should not crash if Redis down; instead, queue locally up to 1 minute.

## 5. Testing Stub
`tests/test_data_pub.py` spins up a local Redis docker and asserts row count increments.
