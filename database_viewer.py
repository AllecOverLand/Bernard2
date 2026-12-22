import sqlite3

import json
import sqlite3
from datetime import datetime

def display_database_contents():
    # Connect to the SQLite database
    conn = sqlite3.connect('Unused/BernardBrain.db')
    c = conn.cursor()

    try:
        # Fetch recent rows from the agi_data_stream table
        c.execute("""
            SELECT id, timestamp, module_name, data_payload
            FROM agi_data_stream
            ORDER BY timestamp DESC
            LIMIT 50
        """)
        rows = c.fetchall()

        print("id\ttimestamp\t\tmodule_name\t\tdata_payload (parsed)")
        print("--------------------------------------------------------------------------------------")

        for row in rows:
            id_, ts, module, payload = row
            # Convert timestamp to readable format
            try:
                dt = datetime.fromtimestamp(ts)
                dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
            except Exception:
                dt_str = str(ts)
            # Try to pretty-print JSON payload
            try:
                parsed = json.loads(payload)
                payload_str = json.dumps(parsed, indent=2, ensure_ascii=False)
            except Exception:
                payload_str = payload
            print(f"{id_}\t{dt_str}\t{module}\n{payload_str}\n{'-'*60}")
    except sqlite3.Error as e:
        print(f"Error: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    display_database_contents()


if __name__ == "__main__":
    display_database_contents()

