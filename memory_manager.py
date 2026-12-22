"""Asynchronous Memory Manager (Phase-1 extraction)

Provides a non-blocking interface for writing and searching long-term memory.
The first implementation keeps SQLite for familiarity but executes queries in a
threadpool so sensor threads never block the event-loop.  Hot-swap to pgvector
or chromadb later without changing API.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Union

_DB_PATH = Path("BernardBrain.db")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS memories (
        id INTEGER PRIMARY KEY,
        content TEXT NOT NULL,
        metadata TEXT,
        created_at REAL DEFAULT (strftime('%s', 'now')),
        updated_at REAL DEFAULT (strftime('%s', 'now')),
        conversation_id TEXT,
        is_user BOOLEAN DEFAULT 0,
        intent TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS vision_data (
        id INTEGER PRIMARY KEY,
        face_id TEXT,
        name TEXT,
        confidence REAL,
        timestamp REAL DEFAULT (strftime('%s', 'now')),
        raw_data TEXT
    )""",
    """CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_vision_timestamp ON vision_data(timestamp)"""
)


class MemoryManager:
    _init_lock = asyncio.Lock()
    _initialized = False

    @classmethod
    async def get_recent_window(cls, max_tokens: int = 3000) -> List[Dict[str, Any]]:
        """
        Fetch as many recent conversation turns as will fit within max_tokens.
        Returns messages in chronological order (oldest first).
        """
        from token_utils import count_tokens
        await cls._ensure_schema()
        def _get_all_sync():
            con = sqlite3.connect(_DB_PATH)
            con.row_factory = sqlite3.Row
            cur = con.cursor()
            cur.execute(
                """
                SELECT id, content, metadata, created_at, is_user, intent, conversation_id
                FROM memories
                ORDER BY created_at DESC
                LIMIT 100
                """
            )
            rows = cur.fetchall()
            con.close()
            return [dict(row) for row in rows]
        loop = asyncio.get_running_loop()
        all_recent = await loop.run_in_executor(None, _get_all_sync)
        # Accumulate messages in reverse (newest to oldest), then reverse at end
        total_tokens = 0
        selected = []
        for msg in all_recent:
            msg_tokens = count_tokens(str(msg.get('content','')))
            if total_tokens + msg_tokens > max_tokens:
                break
            selected.append(msg)
            total_tokens += msg_tokens
        return list(reversed(selected))  # chronological order
    @classmethod
    async def _ensure_schema(cls):
        async with cls._init_lock:
            if cls._initialized:
                return
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, cls._create_schema_sync)
            cls._initialized = True

    @staticmethod
    def _create_schema_sync():
        con = sqlite3.connect(_DB_PATH)
        cur = con.cursor()
        
        # Check if memories table exists
        cur.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='memories'
        """)
        
        if cur.fetchone() is None:
            # Table doesn't exist, create it with full schema
            for stmt in _SCHEMA:
                cur.execute(stmt)
        else:
            # Table exists, check and add missing columns
            cur.execute("PRAGMA table_info(memories)")
            columns = {col[1] for col in cur.fetchall()}
            
            # Add missing columns if they don't exist
            if 'content' not in columns:
                # This is an old schema, drop and recreate
                cur.execute("DROP TABLE IF EXISTS memories")
                cur.execute("DROP TABLE IF EXISTS keywords")
                for stmt in _SCHEMA:
                    cur.execute(stmt)
            else:
                # Add individual missing columns
                if 'created_at' not in columns:
                    cur.execute("ALTER TABLE memories ADD COLUMN created_at REAL DEFAULT (strftime('%s', 'now'))")
                if 'updated_at' not in columns:
                    cur.execute("ALTER TABLE memories ADD COLUMN updated_at REAL DEFAULT (strftime('%s', 'now'))")
                if 'is_user' not in columns:
                    cur.execute("ALTER TABLE memories ADD COLUMN is_user BOOLEAN DEFAULT 0")
                if 'intent' not in columns:
                    cur.execute("ALTER TABLE memories ADD COLUMN intent TEXT")
        
        # Ensure vision_data table exists
        cur.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='vision_data'
        """)
        if cur.fetchone() is None:
            # Create vision_data table
            cur.execute("""
                CREATE TABLE vision_data (
                    id INTEGER PRIMARY KEY,
                    face_id TEXT,
                    name TEXT,
                    confidence REAL,
                    timestamp REAL DEFAULT (strftime('%%s', 'now')),
                    raw_data TEXT
                )
            """)
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_vision_timestamp 
                ON vision_data(timestamp)
            """)
        
        # Create any missing indexes
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_memories_created 
            ON memories(created_at)
        """)
        
        con.commit()
        con.close()

    # ---------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------
    @classmethod
    async def add(
        cls,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        is_user: bool = False,
        intent: Optional[str] = None,
        conversation_id: Optional[str] = None
    ) -> int:
        """Add a new memory with metadata.
        
        Args:
            content: The text content to store
            metadata: Optional metadata dictionary
            is_user: Whether this is a user message (vs assistant response)
            intent: The detected intent for this message
            conversation_id: Optional conversation ID
            
        Returns:
            int: The ID of the inserted memory
        """
        await cls._ensure_schema()
        # Convert metadata to JSON string
        meta_str = json.dumps(metadata) if metadata else None
        
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            lambda: cls._add_sync(
                content=content,
                metadata=meta_str,
                is_user=is_user,
                intent=intent,
                conversation_id=conversation_id
            )
        )

    @staticmethod
    def _add_sync(
        content: str,
        metadata: Optional[str] = None,
        is_user: bool = False,
        intent: Optional[str] = None,
        conversation_id: Optional[str] = None
    ) -> int:
        """Synchronous helper to add a memory to the database.
        
        Args:
            content: The text content to store
            metadata: JSON string of metadata
            is_user: Whether this is a user message
            intent: The detected intent
            conversation_id: Optional conversation ID
            
        Returns:
            int: The ID of the inserted memory
        """
        con = sqlite3.connect(_DB_PATH)
        cur = con.cursor()
        
        # Insert the memory
        cur.execute(
            """
            INSERT INTO memories 
            (content, metadata, is_user, intent, conversation_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (content, metadata, 1 if is_user else 0, intent, conversation_id),
        )
        
        mem_id = cur.lastrowid
        con.commit()
        con.close()
        return mem_id

    @classmethod
    async def get_recent(cls, limit: int = 5) -> List[Dict[str, Any]]:
        """Get the most recent memories.
        
        Args:
            limit: Maximum number of memories to return
            
        Returns:
            List of memory dictionaries with 'content', 'is_user', 'created_at', etc.
        """
        await cls._ensure_schema()
        
        def _get_recent_sync() -> List[Dict[str, Any]]:
            con = sqlite3.connect(_DB_PATH)
            con.row_factory = sqlite3.Row
            cur = con.cursor()
            
            cur.execute(
                """
                SELECT id, content, metadata, created_at, is_user, intent, conversation_id
                FROM memories
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,)
            )
            
            rows = cur.fetchall()
            con.close()
            
            # Convert rows to list of dicts
            return [dict(row) for row in rows]
        
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _get_recent_sync)

    @classmethod
    async def search(cls, query: str, k: int = 5) -> List[str]:
        """Search for memories matching the query.
        
        Args:
            query: Search query
            k: Maximum number of results to return
            
        Returns:
            List of matching memory contents
        """
        await cls._ensure_schema()
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: cls._search_sync(query, k))

    @staticmethod
    def _search_sync(query: str, k: int) -> List[str]:
        """Enhanced synchronous helper to search memories with better keyword matching.
        
        Args:
            query: Search query
            k: Maximum number of results
            
        Returns:
            List of matching memory contents, ranked by relevance
        """
        con = sqlite3.connect(_DB_PATH)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        
        # Extract keywords from query for better matching
        import re
        keywords = re.findall(r'\w+', query.lower())
        keywords = [word for word in keywords if len(word) > 2]  # Filter out short words
        
        if not keywords:
            # Fallback to simple search if no keywords found
            cur.execute(
                """
                SELECT content, created_at 
                FROM memories 
                WHERE content LIKE ? 
                ORDER BY created_at DESC 
                LIMIT ?
                """,
                (f"%{query}%", k),
            )
        else:
            # Build dynamic query for multiple keyword matching
            conditions = []
            params = []
            
            for keyword in keywords:
                conditions.append("LOWER(content) LIKE ?")
                params.append(f"%{keyword}%")
            
            # Add limit parameter
            params.append(k * 3)  # Get more results for ranking
            
            query_sql = f"""
                SELECT content, created_at,
                       ({' + '.join([f"(CASE WHEN LOWER(content) LIKE ? THEN 1 ELSE 0 END)" for _ in keywords])}) as keyword_matches
                FROM memories 
                WHERE {' OR '.join(conditions)}
                ORDER BY keyword_matches DESC, created_at DESC 
                LIMIT ?
            """
            
            # Duplicate params for the CASE statements in SELECT
            search_params = params[:-1] + params[:-1] + [params[-1]]
            cur.execute(query_sql, search_params)
        
        rows = cur.fetchall()
        
        # Filter and rank results
        results = []
        for row in rows:
            content = row['content']
            # Skip very short memories or system messages
            if len(content.strip()) > 10 and not content.startswith('['):
                results.append(content)
        
        con.close()
        
        # Return top k results
        return results[:k]
        
    @classmethod
    async def add_vision_data(
        cls,
        face_id: str,
        name: str,
        confidence: float,
        raw_data: Optional[Dict[str, Any]] = None
    ) -> int:
        """Add vision data to the database.
        
        Args:
            face_id: Unique identifier for the face
            name: Identified name (or 'unknown')
            confidence: Confidence score (0-1)
            raw_data: Optional raw detection data
            
        Returns:
            int: The ID of the inserted vision data
        """
        raw_str = json.dumps(raw_data) if raw_data else None
        
        def _add_vision_sync() -> int:
            con = sqlite3.connect(_DB_PATH)
            cur = con.cursor()
            
            cur.execute(
                """
                INSERT INTO vision_data 
                (face_id, name, confidence, raw_data)
                VALUES (?, ?, ?, ?)
                """,
                (face_id, name, confidence, raw_str),
            )
            
            data_id = cur.lastrowid
            con.commit()
            con.close()
            return data_id
            
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _add_vision_sync)
        
    @classmethod
    async def get_recent_vision_data(
        cls, 
        limit: int = 10,
        min_confidence: float = 0.7
    ) -> List[Dict[str, Any]]:
        """Get recent vision data.
        
        Args:
            limit: Maximum number of results
            min_confidence: Minimum confidence score (0-1)
            
        Returns:
            List of vision data dictionaries
        """
        def _get_recent_vision_sync() -> List[Dict[str, Any]]:
            con = sqlite3.connect(_DB_PATH)
            con.row_factory = sqlite3.Row
            cur = con.cursor()
            
            cur.execute(
                """
                SELECT face_id, name, confidence, timestamp, raw_data
                FROM vision_data
                WHERE confidence >= ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (min_confidence, limit)
            )
            
            rows = cur.fetchall()
            con.close()
            
            # Convert rows to list of dicts
            return [dict(row) for row in rows]
            
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _get_recent_vision_sync)

    @classmethod
    async def archive(cls):
        await cls._ensure_schema()
        # Stub – implement nightly cron behaviour in a later phase
        return None
