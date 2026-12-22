#!/usr/bin/env python
"""
Vision Database Viewer - Real-time GUI for monitoring Bernard's vision database

This program provides a real-time view of the vision database entries,
showing both SmolVLM scene descriptions and face identifications from MediaPipe.
"""

import tkinter as tk
from tkinter import ttk, scrolledtext
import sqlite3
import json
from datetime import datetime
import threading
import time

class VisionDatabaseViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("Bernard's Vision Database - Real-time Viewer")
        self.root.geometry("800x600")
        
        # Database path
        self.db_path = 'BernardBrain.db'
        
        # Control variables
        self.is_running = True
        self.refresh_interval = 1.0  # seconds
        self.last_entry_id = 0
        
        # Setup GUI
        self.setup_gui()
        
        # Start monitoring thread
        self.monitor_thread = threading.Thread(target=self.monitor_database, daemon=True)
        self.monitor_thread.start()
        
        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
    
    def setup_gui(self):
        """Setup the GUI components"""
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # Title and status
        title_frame = ttk.Frame(main_frame)
        title_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        title_frame.columnconfigure(1, weight=1)
        
        ttk.Label(title_frame, text="🧠 Bernard's Vision Database", 
                 font=('Arial', 16, 'bold')).grid(row=0, column=0, sticky=tk.W)
        
        self.status_label = ttk.Label(title_frame, text="● Monitoring...", 
                                     foreground="green")
        self.status_label.grid(row=0, column=1, sticky=tk.E)
        
        # Controls frame
        controls_frame = ttk.Frame(main_frame)
        controls_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        
        ttk.Button(controls_frame, text="Clear Display", 
                  command=self.clear_display).grid(row=0, column=0, padx=(0, 10))
        
        ttk.Button(controls_frame, text="Refresh Now", 
                  command=self.refresh_now).grid(row=0, column=1, padx=(0, 10))
        
        # Refresh interval control
        ttk.Label(controls_frame, text="Refresh (sec):").grid(row=0, column=2, padx=(20, 5))
        self.interval_var = tk.StringVar(value=str(self.refresh_interval))
        interval_entry = ttk.Entry(controls_frame, textvariable=self.interval_var, width=5)
        interval_entry.grid(row=0, column=3)
        interval_entry.bind('<Return>', self.update_interval)
        
        # Statistics
        self.stats_label = ttk.Label(controls_frame, text="Entries: 0")
        self.stats_label.grid(row=0, column=4, padx=(20, 0))
        
        # Main display area
        display_frame = ttk.Frame(main_frame)
        display_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        display_frame.columnconfigure(0, weight=1)
        display_frame.rowconfigure(0, weight=1)
        
        # Text area with scrollbar
        self.text_area = scrolledtext.ScrolledText(
            display_frame, 
            wrap=tk.WORD, 
            font=('Consolas', 10),
            bg='#1e1e1e',
            fg='#ffffff',
            insertbackground='white'
        )
        self.text_area.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure text tags for different types of entries
        self.text_area.tag_configure("timestamp", foreground="#888888")
        self.text_area.tag_configure("face_id", foreground="#00ff00", font=('Consolas', 10, 'bold'))
        self.text_area.tag_configure("scene_desc", foreground="#87ceeb")
        self.text_area.tag_configure("module", foreground="#ffd700")
        self.text_area.tag_configure("separator", foreground="#444444")
    
    def monitor_database(self):
        """Monitor the database for new entries"""
        while self.is_running:
            try:
                self.check_for_new_entries()
                time.sleep(self.refresh_interval)
            except Exception as e:
                self.root.after(0, lambda: self.update_status(f"Error: {str(e)}", "red"))
                time.sleep(5)  # Wait longer on error
    
    def check_for_new_entries(self):
        """Check database for new vision entries"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Get new entries since last check
            cursor.execute("""
                SELECT id, timestamp, module_name, data_payload 
                FROM agi_data_stream 
                WHERE module_name = 'vision' AND id > ? 
                ORDER BY timestamp ASC
            """, (self.last_entry_id,))
            
            new_entries = cursor.fetchall()
            
            if new_entries:
                # Update GUI on main thread
                self.root.after(0, lambda: self.display_new_entries(new_entries))
                self.last_entry_id = new_entries[-1][0]  # Update last ID
            
            # Get total count for statistics
            cursor.execute("SELECT COUNT(*) FROM agi_data_stream WHERE module_name = 'vision'")
            total_count = cursor.fetchone()[0]
            self.root.after(0, lambda: self.update_stats(total_count))
            
            conn.close()
            
        except sqlite3.Error as e:
            self.root.after(0, lambda: self.update_status(f"DB Error: {str(e)}", "red"))
        except Exception as e:
            self.root.after(0, lambda: self.update_status(f"Error: {str(e)}", "red"))
    
    def display_new_entries(self, entries):
        """Display new entries in the text area"""
        for entry_id, timestamp, module_name, data_payload in entries:
            try:
                # Parse the data payload
                data = json.loads(data_payload)
                description = data.get('description', 'No description')
                
                # Format timestamp
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                time_str = dt.strftime('%H:%M:%S')
                
                # Determine entry type and color
                if 'face Identified:' in description:
                    entry_type = "FACE_ID"
                    face_name = description.replace('face Identified: ', '')
                    display_text = f"👤 FACE IDENTIFIED: {face_name}"
                    tag = "face_id"
                elif 'instruction' in data:
                    entry_type = "SCENE"
                    display_text = f"👁️  SCENE: {description}"
                    tag = "scene_desc"
                else:
                    entry_type = "OTHER"
                    display_text = f"📝 {description}"
                    tag = "scene_desc"
                
                # Insert entry into text area
                self.text_area.insert(tk.END, f"[{time_str}] ", "timestamp")
                self.text_area.insert(tk.END, display_text + "\n", tag)
                
                # Add separator for readability
                if entry_type == "FACE_ID":
                    self.text_area.insert(tk.END, "─" * 50 + "\n", "separator")
                
                # Auto-scroll to bottom
                self.text_area.see(tk.END)
                
            except json.JSONDecodeError:
                # Handle invalid JSON
                self.text_area.insert(tk.END, f"[{timestamp}] ", "timestamp")
                self.text_area.insert(tk.END, f"Invalid data: {data_payload}\n", "scene_desc")
        
        # Update status
        self.update_status("● Monitoring...", "green")
    
    def update_stats(self, total_count):
        """Update statistics display"""
        self.stats_label.config(text=f"Total entries: {total_count}")
    
    def update_status(self, message, color="green"):
        """Update status label"""
        self.status_label.config(text=message, foreground=color)
    
    def clear_display(self):
        """Clear the display area"""
        self.text_area.delete(1.0, tk.END)
        self.text_area.insert(tk.END, "Display cleared...\n", "timestamp")
    
    def refresh_now(self):
        """Force immediate refresh"""
        threading.Thread(target=self.check_for_new_entries, daemon=True).start()
    
    def update_interval(self, event=None):
        """Update refresh interval"""
        try:
            new_interval = float(self.interval_var.get())
            if 0.1 <= new_interval <= 10.0:
                self.refresh_interval = new_interval
                self.update_status(f"● Refresh interval: {new_interval}s", "green")
            else:
                self.interval_var.set(str(self.refresh_interval))
                self.update_status("Interval must be 0.1-10.0 seconds", "orange")
        except ValueError:
            self.interval_var.set(str(self.refresh_interval))
            self.update_status("Invalid interval value", "orange")
    
    def on_closing(self):
        """Handle window closing"""
        self.is_running = False
        self.root.destroy()

def main():
    """Main function"""
    root = tk.Tk()
    app = VisionDatabaseViewer(root)
    
    # Initial load
    threading.Thread(target=app.check_for_new_entries, daemon=True).start()
    
    root.mainloop()

if __name__ == "__main__":
    main()
