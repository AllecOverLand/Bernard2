"""Maintains Bernard's internal state across sessions and modules.

Singleton-like state container accessible across modules. Tracks mood,
energy level, conversation IDs, face identities, etc.  Provides functions
to mutate scalar values (e.g., nudge_mood) with bounds checking.

Integrates with existing vision system in senses/vision/ to track
faces and visual context.
"""

from __future__ import annotations
from typing import Dict, Any, List, Optional
import asyncio
import time
import json
import os
from pathlib import Path

# Import existing vision modules
try:
    from senses.vision.id_face_module import id_face_from_image_no_ui
    from senses.vision.vision_module import get_vision_data
    VISION_AVAILABLE = True
except ImportError:
    print("Warning: Could not import vision modules. Face recognition will be disabled.")
    VISION_AVAILABLE = False

class BernardState:
    """Singleton-like state container accessible across modules."""

    _instance = None
    _lock = asyncio.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._init_vision()  # Initialize vision paths BEFORE reset
        self.reset()

    def _init_vision(self):
        """Initialize vision-related state and paths."""
        # Path to known faces database
        self.known_faces_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'senses', 'vision', 'db_faces'
        )
        # Cache for face data to avoid frequent disk reads
        self._face_cache = {}
        self._last_vision_update = 0
        self._vision_update_interval = 5.0  # seconds between vision updates

    def reset(self):
        """Reset all scalar feelings and caches to defaults."""
        self.mood: float = 0.0            # -1 … +1
        self.energy: float = 1.0          # 0 … 1
        self.social_bond: Dict[str, float] = {}
        self.conversation_id: str | None = None
        self.face_cache: Dict[str, str] = {}  # face_id -> display_name
        self.session_start: float = time.time()
        self.last_interaction: float = time.time()
        self.current_vision_context: List[Dict[str, Any]] = []
        if VISION_AVAILABLE:
            self.known_faces = self._load_known_faces()
        else:
            self.known_faces = {}
        
    def _load_known_faces(self) -> Dict[str, str]:
        """Load known faces from the database."""
        known_faces = {}
        if not VISION_AVAILABLE or not os.path.exists(self.known_faces_path):
            return known_faces
            
        try:
            # Each person has a folder with their name containing their face images
            for person_name in os.listdir(self.known_faces_path):
                person_dir = os.path.join(self.known_faces_path, person_name)
                if os.path.isdir(person_dir):
                    # Use the folder name as the person's name
                    known_faces[person_name] = person_name
        except Exception as e:
            print(f"Error loading known faces: {e}")
            
        return known_faces
        
    def get_system_prompt(self) -> str:
        """Generate the system prompt for the LLM based on current state.
        
        Returns:
            str: The system prompt string
        """
        # Base personality and capabilities
        prompt_parts = [
            "You are Bernard, a helpful AI assistant with a sharp wit and a touch of snark.",
            "You're direct, efficient, and don't waste words.",
            "You have access to various tools and can perform web searches when needed.",
            "When vision is enabled, you can see and describe your environment based on the visual context provided.",
            "If any persons are identified in the visual context, you must always mention them by name in your response. Never say you can't identify them if their name is present in the context.",
            "Current time: " + time.strftime('%Y-%m-%d %H:%M:%S')
        ]
        
        # Add vision context if available
        if self.current_vision_context:
            prompt_parts.append("\nVisual context:")
            for item in self.current_vision_context:
                if 'faces' in item and item['faces']:
                    # Handle face descriptions
                    face_descriptions = []
                    for face in item['faces']:
                        if isinstance(face, dict):
                            if 'name' in face:
                                face_descriptions.append(face['name'])
                            elif 'description' in face:
                                face_descriptions.append(face['description'])
                        elif isinstance(face, str):
                            face_descriptions.append(face)
                    if face_descriptions:
                        prompt_parts.append(f"People visible: {', '.join(face_descriptions)}")
                        
                if 'scene_description' in item:
                    prompt_parts.append(f"Scene: {item['scene_description']}")
        
        # Add mood/energy context
        mood_desc = "feeling neutral"
        if self.mood > 0.3:
            mood_desc = "in a good mood"
        elif self.mood < -0.3:
            mood_desc = "feeling grumpy"
            
        energy_desc = "energized" if self.energy > 0.7 else "tired" if self.energy < 0.3 else "at normal energy"
        prompt_parts.append(f"You're currently {mood_desc} and {energy_desc}.")
        
        return "\n".join(prompt_parts)
            
    def update_vision(self, vision_data: Dict[str, Any]) -> None:
        """Update the current vision context with fresh data from the database.
        
        Args:
            vision_data: Dictionary containing vision data from database queries
        """
        if not vision_data:
            self.current_vision_context = []
            return
            
        # Process vision data into proper format for system prompt
        processed_context = []
        
        # Handle face data from vision_data
        if 'faces' in vision_data and vision_data['faces']:
            face_info = {'faces': []}
            for face_desc in vision_data['faces']:
                if isinstance(face_desc, str):
                    # Parse face descriptions from SmolVLM/MediaPipe data
                    face_info['faces'].append({'description': face_desc})
                elif isinstance(face_desc, dict):
                    face_info['faces'].append(face_desc)
            processed_context.append(face_info)
            
        # Handle scene descriptions from SmolVLM
        if 'scene' in vision_data and vision_data['scene']:
            scene_info = {'scene_description': vision_data['scene']}
            processed_context.append(scene_info)
            
        self.current_vision_context = processed_context
        self._last_vision_update = time.time()
    
    def get_faces(self) -> List[Dict[str, Any]]:
        """Get current face detections from vision system.
        
        Returns:
            List of dictionaries with face information, or empty list if no faces detected
        """
        if not VISION_AVAILABLE:
            return []
            
        current_time = time.time()
        # Only update vision data at specified interval to avoid excessive processing
        if current_time - self._last_vision_update > self._vision_update_interval:
            try:
                # Get vision data from existing vision module
                self.current_vision_context = get_vision_data()
                self._last_vision_update = current_time
            except Exception as e:
                print(f"Error getting vision data: {e}")
                self.current_vision_context = []
                
        return self.current_vision_context
        
    def get_vision_context(self) -> str:
        """Get a natural language description of the current vision context."""
        if not VISION_AVAILABLE:
            return ""
            
        faces = self.get_faces()
        if not faces:
            return "I don't see anyone around right now."
            
        descriptions = []
        for face in faces:
            name = face.get('name', 'an unknown person')
            confidence = face.get('confidence', 0) * 100
            if confidence > 60:  # Only mention if confidence is reasonable
                descriptions.append(f"{name} ({confidence:.0f}% confidence)")
                
        if not descriptions:
            return "I see someone, but I'm not sure who they are."
            
        return "I see: " + ", ".join(descriptions) + "."

    def to_json(self) -> Dict[str, Any]:
        """Return structured state for logs or PerceptionHub."""
        return {
            "mood": self.mood,
            "energy": self.energy,
            "social_bond": self.social_bond,
            "conversation_id": self.conversation_id,
            "uptime_sec": time.time() - self.session_start,
            "vision_context": self.get_vision_context(),
            "known_faces": list(self.known_faces.keys())
        }
        
    def update_vision(self, vision_data: Dict[str, Any]) -> None:
        """Update vision data from external source.
        
        Args:
            vision_data: Dictionary containing vision data from vision modules
        """
        self.current_vision_context = vision_data.get('faces', [])
        self._last_vision_update = time.time()

    def nudge_mood(self, delta: float):
        """Adjust Bernard's mood within -1 (sad) to +1 (happy) range."""
        self.mood = max(-1.0, min(1.0, self.mood + delta))
        return self.mood

    def set_face_name(self, face_id: str, name: str):
        """Associate a face ID with a human-readable name."""
        self.face_cache[face_id] = name
        return name
        
    def mark_interaction(self):
        """Update the last interaction timestamp."""
        self.last_interaction = time.time()
        
    def idle_time(self) -> float:
        """Return seconds since last interaction."""
        return time.time() - self.last_interaction


# Global singleton instance
state = BernardState()
