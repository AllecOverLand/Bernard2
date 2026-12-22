import sqlite3
import json
import datetime

# The path to the SQLite database file.
# Assumes the script is run from the project root or the path is relative to it.
DB_PATH = 'BernardBrain.db'

def initialize_database():
    """
    Initializes the database and creates the 'agi_data_stream' table if it doesn't exist.
    """
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Create table with a timestamp, module name, and a JSON payload for data
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS agi_data_stream (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                module_name TEXT NOT NULL,
                data_payload TEXT NOT NULL
            )
        ''')
        conn.commit()
        print("Database initialized and 'agi_data_stream' table is ready.")
    except sqlite3.Error as e:
        print(f"Database error: {e}")
    finally:
        if conn:
            conn.close()

def write_to_stream(module_name: str, data: dict):
    """
    Writes a new entry to the 'agi_data_stream' table.

    Args:
        module_name (str): The name of the module generating the data (e.g., 'vision', 'inner_monologue').
        data (dict): A dictionary containing the data to be stored. It will be serialized to JSON.
    """
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Serialize the data dictionary to a JSON string
        json_payload = json.dumps(data)
        
        cursor.execute('''
            INSERT INTO agi_data_stream (module_name, data_payload)
            VALUES (?, ?)
        ''', (module_name, json_payload))
        conn.commit()
    except sqlite3.Error as e:
        print(f"Failed to write to stream: {e}")
    finally:
        if conn:
            conn.close()

def read_from_stream(module_name: str = None, time_limit_seconds: int = 30, limit: int = 6):
    """
    Reads entries from the 'agi_data_stream' table, with optional filters.
    
    Args:
        module_name (str, optional): Filter by module name. Defaults to None (all modules).
        time_limit_seconds (int, optional): How far back to look for entries in seconds. Defaults to 30.
        limit (int, optional): Maximum number of entries to return. Defaults to 6.

    Returns:
        list: A list of tuples (timestamp, module_name, data_payload) representing the rows found.
    """
    conn = None
    results = []
    
    try:
        # Calculate the exact timestamp cutoff
        time_threshold = datetime.datetime.now() - datetime.timedelta(seconds=time_limit_seconds)
        
        # Build the query with proper parameterization
        query_parts = [
            'SELECT timestamp, module_name, data_payload',
            'FROM agi_data_stream',
            'WHERE timestamp > ?'
        ]
        params = [time_threshold]
        
        if module_name:
            query_parts.append('AND module_name = ?')
            params.append(module_name)
            
        # Always order by most recent first and apply limit
        query_parts.append('ORDER BY timestamp DESC')
        query_parts.append('LIMIT ?')
        params.append(limit)
        
        # Combine query parts
        query = '\n'.join(query_parts)
        
        # Database queries execute silently unless verbose mode
        
        # Execute the query
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        # Database results retrieved silently
        
        # Process and validate the results
        for i, row in enumerate(rows, 1):
            if len(row) != 3:
                print(f"[WARNING] Unexpected row format: {row}")
                continue
                
            timestamp, mod_name, payload_str = row
            
            # Parse the JSON payload
            try:
                payload = json.loads(payload_str)
                results.append((timestamp, mod_name, payload))
            except json.JSONDecodeError as e:
                print(f"[WARNING] Failed to parse JSON in row {i}: {e}")
                results.append((timestamp, mod_name, {
                    'error': 'Invalid JSON in payload',
                    'raw': str(payload_str)[:100] + ('...' if len(str(payload_str)) > 100 else '')
                }))
        
        # Log summary of results
        if results:
            first_ts = results[0][0]
            last_ts = results[-1][0]
            # Time range calculated silently
        else:
            print("[DEBUG] No results found matching criteria")
            
    except sqlite3.Error as e:
        print(f"[ERROR] Database error in read_from_stream: {e}")
    except Exception as e:
        print(f"[ERROR] Unexpected error in read_from_stream: {e}")
    finally:
        if conn:
            conn.close()
    
    # Results returned silently
    return results

# Example of how to use this module:
if __name__ == '__main__':
    print("Running database manager setup...")
    initialize_database()
    
    # Example: Writing data from a hypothetical 'vision' module
    print("\nWriting example data...")
    vision_data = {'objects_detected': ['cat', 'sofa', 'window'], 'confidence': 0.85}
    write_to_stream('vision', vision_data)
    print("Wrote vision data to the stream.")

    # Example: Writing data from a hypothetical 'inner_monologue' module
    thought_data = {'thought': 'I wonder if the cat is planning something.'}
    write_to_stream('inner_monologue', thought_data)
    print("Wrote inner monologue data to the stream.")

    # Example: Reading the latest data from the stream
    print("\nReading last 10 seconds of data from all modules...")
    recent_data = read_from_stream(time_limit_seconds=10)
    for entry in recent_data:
        print(entry)
