"""Sensors package orchestrator (Phase-1 stub).

Each sensor provides an async `run(pub)` coroutine that publishes JSON-serialisable
data via the supplied `pub(source, data)` callable.  This orchestrator launches
all registered sensors as background tasks and provides a graceful shutdown.

For Phase-1 we only register the existing vision sensor; other sensors will be
added incrementally.
"""
from __future__ import annotations

import asyncio
from typing import Callable, Awaitable, Dict, Any, List

from importlib import import_module

# Registry of sensor modules
_SENSOR_MODULES = ["sensors.vision_sensor"]

_tasks: List[asyncio.Task] = []


async def run_all(pub: Callable[[str, Dict[str, Any]], Awaitable[None]]):
    """Import and launch all sensors in the registry."""
    for mod_name in _SENSOR_MODULES:
        mod = import_module(mod_name)
        sensor_cls = getattr(mod, "Sensor", None)
        if sensor_cls is None:
            print(f"[Sensors] No Sensor class in {mod_name}; skipping")
            continue
        sensor = sensor_cls()
        task = asyncio.create_task(sensor.run(pub), name=f"sensor:{sensor.name}")
        _tasks.append(task)


async def shutdown():
    """Cancel all running sensor tasks and wait for them to finish."""
    for t in _tasks:
        t.cancel()
    await asyncio.gather(*_tasks, return_exceptions=True)
    _tasks.clear()
