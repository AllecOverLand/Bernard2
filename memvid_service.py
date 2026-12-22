"""
memvid_service.py: Thin IPC wrapper for memvid operations, to be run in memvid_env.
Supports: add_chunks, chat, and other archival/recall ops via CLI or stdin/stdout JSON.
"""
import sys
import os
import json

# Ensure memvid is available in this environment
try:
    from memvid import MemvidEncoder, MemvidChat
except ImportError as e:
    print(json.dumps({"error": f"memvid import failed: {e}"}))
    sys.exit(1)

MEMVID_VIDEO_PATH = 'bernard_memories.mp4'
MEMVID_INDEX_PATH = 'bernard_memories_index.json'

# Simple command dispatch (for demo: extend as needed)
def main():
    if len(sys.argv) < 2:
        print(json.dumps({"error": "No command provided"}))
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "add_chunks":
        # Usage: add_chunks <json_list>
        if len(sys.argv) < 3:
            print(json.dumps({"error": "No chunks provided"}))
            sys.exit(1)
        try:
            chunks = json.loads(sys.argv[2])
            enc = MemvidEncoder(MEMVID_VIDEO_PATH, MEMVID_INDEX_PATH)
            enc.add_chunks(chunks)
            print(json.dumps({"result": "ok"}))
        except Exception as e:
            print(json.dumps({"error": str(e)}))
            sys.exit(1)
    elif cmd == "chat":
        # Usage: chat <query>
        if len(sys.argv) < 3:
            print(json.dumps({"error": "No query provided"}))
            sys.exit(1)
        try:
            chat = MemvidChat(MEMVID_VIDEO_PATH, MEMVID_INDEX_PATH)
            result = chat.query(sys.argv[2])
            print(json.dumps({"result": result}))
        except Exception as e:
            print(json.dumps({"error": str(e)}))
            sys.exit(1)
    else:
        print(json.dumps({"error": f"Unknown command: {cmd}"}))
        sys.exit(1)

if __name__ == "__main__":
    main()
