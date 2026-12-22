"""
Bernard Memory Module: Unified interface for semantic (memvid) and structured (SQL) memory.
Handles conversation, knowledge, vision (text), and episodic memory storage/retrieval.
"""
import os
import json
from typing import List, Dict, Optional, Any

# Remove direct memvid import; use subprocess IPC to memvid_service.py
MEMVID_SERVICE_PATH = os.path.join(os.path.dirname(__file__), 'memvid_service.py')
MEMVID_ENV_PYTHON = os.path.join(os.path.dirname(__file__), 'memvid_env', 'Scripts', 'python.exe')
MEMVID_AVAILABLE = os.path.exists(MEMVID_SERVICE_PATH) and os.path.exists(MEMVID_ENV_PYTHON)

# Helper for calling memvid_service.py
import subprocess
def call_memvid_service(args, input_data=None, timeout=30):
    cmd = [MEMVID_ENV_PYTHON, MEMVID_SERVICE_PATH] + args
    try:
        result = subprocess.run(cmd, input=input_data, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            return {"error": result.stdout or result.stderr}
        return json.loads(result.stdout)
    except Exception as e:
        return {"error": str(e)}

import sqlite3
from datetime import datetime

MEMVID_VIDEO_PATH = 'bernard_memories.mp4'
MEMVID_INDEX_PATH = 'bernard_memories_index.json'
SQL_DB_PATH = 'BernardBrain.db'

class MemoryModule:
    def __init__(self):
        self.memvid_ready = MEMVID_AVAILABLE and os.path.exists(MEMVID_VIDEO_PATH) and os.path.exists(MEMVID_INDEX_PATH)
        # No direct encoder/chat objects; use subprocess only
        self._last_synced_vision_id = self._load_last_synced_id()
        import threading
        threading.Thread(target=self._periodic_sql_to_memvid_sync, daemon=True).start()

    def _load_last_synced_id(self):
        path = 'last_synced_vision_id.txt'
        if os.path.exists(path):
            try:
                with open(path, 'r') as f:
                    return int(f.read().strip())
            except Exception:
                return 0
        return 0

    def _save_last_synced_id(self, vision_id):
        path = 'last_synced_vision_id.txt'
        try:
            with open(path, 'w') as f:
                f.write(str(vision_id))
        except Exception:
            pass

    def _periodic_sql_to_memvid_sync(self):
        import time
        from memory_hash_util import is_scene_different
        while True:
            try:
                conn = sqlite3.connect(SQL_DB_PATH)
                c = conn.cursor()
                # Pull all vision_data with id > last_synced_vision_id
                c.execute('''SELECT id, face_id, name, confidence, timestamp, raw_data FROM vision_data WHERE id > ? ORDER BY id ASC''', (self._last_synced_vision_id,))
                rows = c.fetchall()
                conn.close()
                last_scene = None
                last_scene_path = 'last_memvid_scene.txt'
                if os.path.exists(last_scene_path):
                    with open(last_scene_path, 'r', encoding='utf-8') as f:
                        last_scene = f.read().strip()
                for row in rows:
                    vid, face_id, name, confidence, ts, raw_data = row
                    try:
                        data = json.loads(raw_data)
                        desc = data.get('description', '')
                        # Event-based: faces
                        if face_id != 'scene' and (name or '').lower() != 'scene':
                            if MEMVID_AVAILABLE and self.memvid_encoder is not None:
                                call_memvid_service(["add_chunks", json.dumps([f"[VISION][FACE][{name}] {desc}"])])
                        # Hash-based: scenes
                        elif desc and is_scene_different(desc, last_scene):
                            if MEMVID_AVAILABLE and self.memvid_encoder is not None:
                                call_memvid_service(["add_chunks", json.dumps([f"[VISION][SCENE] {desc}"])])
                                with open(last_scene_path, 'w', encoding='utf-8') as f:
                                    f.write(desc)
                                last_scene = desc
                        self._last_synced_vision_id = vid
                        self._save_last_synced_id(vid)
                    except Exception as e:
                        print(f"[DEBUG] sync_from_sql vision row error: {e}")
            except Exception as e:
                print(f"[DEBUG] sync_from_sql error: {e}")
            time.sleep(300)  # 5 minutes

    def add_text_memory(self, text: str, metadata: Optional[Dict[str, Any]] = None):
        """Add a text/semantic memory to memvid (if available)"""
        if not MEMVID_AVAILABLE:
            raise RuntimeError("memvid service not available")
        chunk = text if not metadata else json.dumps({'text': text, 'meta': metadata})
        call_memvid_service(["add_chunks", json.dumps([chunk])])

    def build_memvid(self):
        """Finalize and save the memvid video and index."""
        # Not supported in subprocess mode; handled by memvid_service.py if needed
        raise NotImplementedError("Build memvid not supported via service wrapper. Use memvid_service.py directly if needed.")

    def semantic_recall(self, query: str) -> str:
        """Recall from memvid using semantic search."""
        if not self.memvid_ready:
            return "Semantic memory not available."
        result = call_memvid_service(["chat", query])
        if "result" in result:
            return result["result"]
        return f"Memvid error: {result.get('error','Unknown error')}"

    def add_vision_description(self, description: str, timestamp: Optional[str] = None, face_id: str = "scene", name: str = "scene", confidence: float = 1.0):
        """
        Store vision scene description in SQL (as raw_data JSON) and optionally memvid.
        Only add to memvid if a new, unknown, or known face is detected, or if the scene description is 'different enough' from the previous.
        Modular for future sensory data extension.
        """
        import threading
        from memory_hash_util import is_scene_different
        # --- SQL: Always store ---
        conn = sqlite3.connect(SQL_DB_PATH)
        c = conn.cursor()
        raw_data = json.dumps({"type": "scene_description", "description": description})
        c.execute('''INSERT INTO vision_data (face_id, name, confidence, timestamp, raw_data) VALUES (?, ?, ?, ?, ?)''',
                  (face_id, name, confidence, timestamp or datetime.utcnow().isoformat(), raw_data))
        conn.commit()
        conn.close()
        # --- Memvid: Filtered store ---
        def memvid_ingest():
            if not MEMVID_AVAILABLE:
                return
            # Event-based: Only faces (known/unknown/new)
            if face_id != "scene" and (name.lower() != "scene"):
                call_memvid_service(["add_chunks", json.dumps([f"[VISION][FACE][{name}] {description}"])])
                return
            # Hash-based: Only if scene is different enough
            try:
                last_scene_path = "last_memvid_scene.txt"
                last_scene = None
                if os.path.exists(last_scene_path):
                    with open(last_scene_path, "r", encoding="utf-8") as f:
                        last_scene = f.read().strip()
                if is_scene_different(description, last_scene):
                    call_memvid_service(["add_chunks", json.dumps([f"[VISION][SCENE] {description}"])])
                    with open(last_scene_path, "w", encoding="utf-8") as f:
                        f.write(description)
            except Exception as e:
                print(f"[DEBUG] memvid hash-based scene ingest failed: {e}")
        # Run memvid ingestion in a background thread (non-blocking for main)
        threading.Thread(target=memvid_ingest, daemon=True).start()

    def get_vision_descriptions(self, limit=10) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(SQL_DB_PATH)
        c = conn.cursor()
        c.execute('''SELECT timestamp, raw_data FROM vision_data ORDER BY timestamp DESC LIMIT ?''', (limit,))
        rows = c.fetchall()
        conn.close()
        results = []
        for ts, raw in rows:
            try:
                data = json.loads(raw)
                if data.get("type") == "scene_description":
                    results.append({"timestamp": ts, "description": data.get("description")})
            except Exception:
                continue
        return results

    def add_sensor_event(self, event: Dict[str, Any]):
        conn = sqlite3.connect(SQL_DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT INTO agi_data_stream (timestamp, module_name, data_payload) VALUES (?, ?, ?)''',
                  (event.get('timestamp', datetime.utcnow().isoformat()), event.get('module_name', 'sensor'), json.dumps(event)))
        conn.commit()
        conn.close()

    def get_sensor_events(self, limit=10) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(SQL_DB_PATH)
        c = conn.cursor()
        c.execute('''SELECT timestamp, module_name, data_payload FROM agi_data_stream ORDER BY timestamp DESC LIMIT ?''', (limit,))
        rows = c.fetchall()
        conn.close()
        return [{'timestamp': ts, 'module_name': mod, 'data': json.loads(payload)} for ts, mod, payload in rows]
