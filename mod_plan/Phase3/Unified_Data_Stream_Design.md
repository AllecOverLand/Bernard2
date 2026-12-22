# Phase 3 – Unified Data Stream Design

## 1. Transport Choice
| Option | Pros | Cons |
|--------|------|------|
| **Redis (pub/sub + streams)** | • Sub-millisecond latency  
• Fan-out to unlimited consumers  
• Built-in persistence window (RDB + AOF)  
• Mature client libraries | • Requires external service  
• Volatile if not persisted |
| SQLite (WAL mode)** | • Already bundled  
• Simple file  
• ACID | • Blocking writes from many threads  
• No real-time push |

Decision: **Redis** for real-time; nightly SQLite dump for archival/search.

## 2. Namespace & Keys
```
redis:
  stream: agi:data  (XADD rows)
  hash:   agi:stats (# frames, tokens, etc.)
  set:    agi:sensor_status (online/offline)
```

## 3. Row Schema (JSON in Redis Stream)
```jsonc
{
  "source": "vision.pose",   // sensor.module or subsystem
  "ts": 1719362745.123,       // Unix ‑ seconds.float
  "payload": { ... }          // Free-form JSON (~1 KB max)
}
```

*Max row size*: 2 KB (Redis stream entry limit)  
*Retention*: 10 minutes (trim with `XTRIM ~ 10000`).

## 4. Channel Patterns
* High-volume sensors (camera) push derived metadata, **not** raw frames.
* Low-frequency sensors (env) push full readings.
* PerceptionHub reads with `XREAD BLOCK 0` and maintains local deque per source.

## 5. Security & Fault-Tolerance
* Redis behind localhost socket or tunnel; optional `requirepass` from `config.env`.
* Enable AOF every second; RDB every 5 min.
* Backup cron syncs AOF + RDB to disk nightly.

## 6. Telemetry
* Frames, tokens, errors counters stored in `agi:stats` hash; scraped by Prometheus exporter.

## 7. Capacity Planning
* Estimate 30 sensors × 1 row/s × 1 KB = 30 KB/s ⇒ 2.6 MB/min.
* 10-minute retention ⇒ 26 MB memory footprint — OK for local Redis.

## 8. Open Questions
* Should we use Redis Streams consumer groups for parallel PerceptionHub shards?
* Do we need versioning in row schema? (add `v":1`?)
