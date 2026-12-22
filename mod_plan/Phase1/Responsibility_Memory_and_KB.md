# Responsibility Audit – Memory & Knowledge Base

## Overview
Stores and retrieves information that should persist across turns or sessions—facts, user preferences, past events, vector embeddings, etc.

## Current Implementation
* `main.py` writes conversation rows to SQLite (`conversations` table), with keyword duplication.
* Retrieval uses naive keyword expansion and returns large chunks verbatim.
* No separation between short-term dialog context and long-term factual memory.

## Pain Points
1. Inflated DB rows (keywords duplicated per row) → larger disk & slower queries.
2. Retrieval sometimes injects 200+ tokens of barely-related text.
3. No TTL or archiving; DB keeps growing.
4. Blocking SQLite calls from sensor threads → occasional `database is locked` errors.

## Extraction Tasks
1. New module `memory_manager.py` with async API:
   ```python
   class MemoryManager:
       async def add(text: str, meta: dict) -> int
       async def search(query: str, k=5) -> list[str]
       async def archive(): ...  # nightly cron
   ```
2. Schema refactor:
   * `memories(id, text, ts, conversation_id)`
   * `keywords(memory_id, keyword)`  
   This avoids column duplication.
3. Consider switching to `chromadb` or `pgvector` for semantic search; fallback to Redis.
4. Add size guard: auto-truncate or move old rows to cold storage once DB > 1 GB.
5. Unit test: insert 1k dummy rows, ensure search returns ≤100 ms.

## Acceptance Criteria
* Memory retrieval injects ≤120 tokens per turn.
* Write path is fully non-blocking; sensors never hit DB lock.
* Disk growth monitored; archives kick in automatically at threshold.
