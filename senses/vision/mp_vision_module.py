#!/usr/bin/env python
"""
mp_vision_module.py - MediaPipe-based Face Detection and Recognition

This module uses:
1. MediaPipe for fast face detection, pose tracking, and hand tracking with full visualizations
2. DeepFace (via id_face_module) for face recognition in main thread
3. CameraService for unified camera access (Phase 2)
   
The separation of face detection and recognition improves performance
while maintaining identification accuracy.

Usage:
- Run directly: python mp_vision_module.py
- Import and use VisionTracker class in other modules
"""

import os
import sys
import cv2
import numpy as np
import time
import mediapipe as mp
import argparse
import subprocess
import threading
import asyncio
from collections import deque, defaultdict
from core.database_manager import write_to_stream

# Add parent directory to path for camera service import
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from camera_service import CameraService, CameraUnavailableError

# Constants
RECOGNITION_INTERVAL = 2.0  # Time in seconds between recognition attempts
CONFIDENCE_THRESHOLD = 0.85  # Confidence threshold for recognizing a face
MAX_RECOGNITION_HISTORY = 5  # Keep track of last N recognitions

class VisionTracker:
    """
    Comprehensive MediaPipe-based vision tracker with face detection, pose tracking, 
    hand tracking, and DeepFace recognition.
    """
    
    def __init__(self, recognition_interval=RECOGNITION_INTERVAL, confidence_threshold=CONFIDENCE_THRESHOLD):
        """
        Initialize the comprehensive vision tracker.
        
        Args:
            recognition_interval: Time in seconds between recognition attempts
            confidence_threshold: Confidence threshold for recognizing a face
        """
        # MediaPipe solutions
        self.mp_face_mesh = mp.solutions.face_mesh
        self.mp_pose = mp.solutions.pose
        self.mp_hands = mp.solutions.hands
        self.mp_drawing = mp.solutions.drawing_utils
        self.mp_drawing_styles = mp.solutions.drawing_styles
        
        # Parameters
        self.recognition_interval = recognition_interval
        self.confidence_threshold = confidence_threshold
        
        # Track last recognition time for each face_id to avoid constant recognition
        self.last_recognition_time = {}
        
        # Event-driven logging: track face state changes for database logging
        self.previous_face_identities = {}  # Previous frame's face identities
        self.logged_face_states = {}        # Track what we've already logged to avoid duplicates
        
        # Track which faces have been identified (to only do it once per face)
        self.faces_identified = set()
        
        # Queue for faces that need recognition (to avoid threading issues)
        self.recognition_queue = []
        
        # Keep a history of recognitions for each face_id to improve stability
        self.recognition_history = defaultdict(lambda: deque(maxlen=MAX_RECOGNITION_HISTORY))
        
        # Face state tracking
        self.face_identities = {}  # Maps face_id to recognized identity
        self.face_confidences = {}  # Maps face_id to confidence score
        
        # Face tracking for stable IDs
        self.face_tracks = {}  # face_id -> {"centroid": (x, y), "last_seen": frame_count}
        self.next_face_id = 0
        self.frame_count = 0
        self.max_face_distance = 100  # Max pixel distance to consider same face
        
        # Recognition lock to prevent concurrent subprocess calls
        self.recognition_lock = threading.Lock()
        
        # Initialize MediaPipe models
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=5,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        
        self.pose = self.mp_pose.Pose(
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        
        # Check if the database exists and has faces
        if not os.path.exists("faces") or not os.listdir("faces"):
            print("Warning: No faces in the database. Please enroll faces using id_face_module.py first.")
        
    def process_frame(self, frame):
        """
        Process a video frame to detect, track, and identify faces, poses, and hands.
        
        Args:
            frame: OpenCV video frame (BGR format)
            
        Returns:
            Processed frame with face boxes, labels, pose landmarks, and hand landmarks
        """
        # Convert BGR to RGB for MediaPipe
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Process the frame with all MediaPipe models
        face_results = self.face_mesh.process(rgb_frame)
        pose_results = self.pose.process(rgb_frame)
        hand_results = self.hands.process(rgb_frame)
        
        # Create a copy for drawing
        output_frame = frame.copy()
        
        # Get frame dimensions
        height, width, _ = frame.shape
        
        # Draw pose landmarks
        if pose_results.pose_landmarks:
            self.mp_drawing.draw_landmarks(
                output_frame,
                pose_results.pose_landmarks,
                self.mp_pose.POSE_CONNECTIONS,
                landmark_drawing_spec=self.mp_drawing_styles.get_default_pose_landmarks_style()
            )
        
        # Draw hand landmarks
        if hand_results.multi_hand_landmarks:
            for hand_landmarks in hand_results.multi_hand_landmarks:
                self.mp_drawing.draw_landmarks(
                    output_frame,
                    hand_landmarks,
                    self.mp_hands.HAND_CONNECTIONS,
                    self.mp_drawing_styles.get_default_hand_landmarks_style(),
                    self.mp_drawing_styles.get_default_hand_connections_style()
                )
        
        # Process faces for identification and draw face mesh
        if face_results.multi_face_landmarks:
            # Process each detected face
            for i, face_landmarks in enumerate(face_results.multi_face_landmarks):
                # Draw face mesh
                self.mp_drawing.draw_landmarks(
                    output_frame,
                    face_landmarks,
                    self.mp_face_mesh.FACEMESH_CONTOURS,
                    landmark_drawing_spec=None,
                    connection_drawing_spec=self.mp_drawing_styles.get_default_face_mesh_contours_style()
                )
                
                # Face identification logic
                face_centroid = self._get_face_centroid(face_landmarks, width, height)
                face_id = self._assign_face_id(face_centroid)
                
                # Only identify if we haven't identified this face yet
                if face_id not in self.faces_identified:
                    # Check if enough time has passed since last recognition for any face
                    current_time = time.time()
                    if (face_id not in self.last_recognition_time or 
                        current_time - self.last_recognition_time.get(face_id, 0) > self.recognition_interval):
                        
                        # Update last recognition time
                        self.last_recognition_time[face_id] = current_time
                        
                        # Get face bounding box (normalized coordinates)
                        x_min = min([lm.x for lm in face_landmarks.landmark])
                        y_min = min([lm.y for lm in face_landmarks.landmark])
                        x_max = max([lm.x for lm in face_landmarks.landmark])
                        y_max = max([lm.y for lm in face_landmarks.landmark])
                        
                        # Convert normalized coordinates to pixel values
                        x1 = int(x_min * width)
                        y1 = int(y_min * height)
                        x2 = int(x_max * width)
                        y2 = int(y_max * height)
                        
                        # Ensure coordinates are within frame bounds
                        x1 = max(0, x1)
                        y1 = max(0, y1)
                        x2 = min(x2, width - x1)
                        y2 = min(y2, height - y1)
                        
                        # Skip if we don't have a valid face region
                        if x2 - x1 < 50 or y2 - y1 < 50:  # Face too small
                            continue
                        
                        # Extract face region
                        face_img = frame[y1:y2, x1:x2]
                        
                        # Add face to recognition queue
                        self.recognition_queue.append((face_img, face_id))
                        
                        # Mark as identified (even if recognition fails, don't try again)
                        self.faces_identified.add(face_id)
                
                # Draw bounding box - green for known faces, red for unknown
                if face_id in self.face_identities:
                    identity = self.face_identities[face_id]
                    confidence = self.face_confidences.get(face_id, 0)
                    
                    # Green for known face, red for unknown
                    color = (0, 255, 0) if identity != "Unknown" else (0, 0, 255)
                    
                    # Draw rectangle and label
                    self._draw_face_box(output_frame, face_landmarks, color)
                    
                    # Add confidence score if available
                    if confidence > 0:
                        label = f"{identity} ({confidence:.2f})"
                    else:
                        label = identity
                        
                    self._draw_label(output_frame, face_landmarks, label, color)
                else:
                    # Face not yet recognized
                    self._draw_face_box(output_frame, face_landmarks, (255, 165, 0))  # Orange
                    self._draw_label(output_frame, face_landmarks, "Identifying...", (255, 165, 0))
        
        # Process recognition queue (non-blocking with threads)
        self._process_recognition_queue()
        
        # Event-driven logging: only log face identification events (not every frame)
        self._check_and_log_face_events()
        
        # Increment frame count
        self.frame_count += 1
        
        # Clean up old tracks
        self._cleanup_old_tracks()
        
        return output_frame
    
    def _check_and_log_face_events(self):
        """Check for face identification events and log only when faces appear, disappear, or change."""
        try:
            # Get current face identities
            current_faces = set(self.face_identities.keys())
            previous_faces = set(self.previous_face_identities.keys())
            
            # Detect face events
            new_faces = current_faces - previous_faces  # Faces that just appeared
            disappeared_faces = previous_faces - current_faces  # Faces that just left
            
            # Check for identity changes in existing faces
            identity_changes = []
            for face_id in current_faces.intersection(previous_faces):
                current_identity = self.face_identities[face_id]
                previous_identity = self.previous_face_identities[face_id]
                if current_identity != previous_identity:
                    identity_changes.append(face_id)
            
            # Log events only when something changes
            events_to_log = []
            
            # New faces appeared
            for face_id in new_faces:
                identity = self.face_identities[face_id]
                confidence = self.face_confidences.get(face_id, 0)
                events_to_log.append({
                    'event': 'face_appeared',
                    'face_id': face_id,
                    'identity': identity,
                    'confidence': confidence
                })
            
            # Identity changes (unknown -> known, or known -> different known)
            for face_id in identity_changes:
                identity = self.face_identities[face_id]
                confidence = self.face_confidences.get(face_id, 0)
                events_to_log.append({
                    'event': 'identity_changed',
                    'face_id': face_id,
                    'identity': identity,
                    'confidence': confidence,
                    'previous_identity': self.previous_face_identities[face_id]
                })
            
            # Faces disappeared
            for face_id in disappeared_faces:
                identity = self.previous_face_identities[face_id]
                events_to_log.append({
                    'event': 'face_disappeared',
                    'face_id': face_id,
                    'identity': identity
                })
            
            # Log to database only if there are events
            if events_to_log:
                self._log_face_events_to_database(events_to_log)
            
            # Update previous state for next frame
            self.previous_face_identities = self.face_identities.copy()
            
        except Exception as e:
            print(f"⚠️ Error checking face events: {e}")
    
    def _log_face_events_to_database(self, events):
        """Log face identification events to database."""
        try:
            # Create summary of events
            event_summaries = []
            for event in events:
                if event['event'] == 'face_appeared':
                    if event['identity'] == 'Unknown':
                        event_summaries.append(f"Unknown person appeared (face_{event['face_id']})")
                    else:
                        event_summaries.append(f"{event['identity']} appeared")
                elif event['event'] == 'identity_changed':
                    event_summaries.append(f"{event['previous_identity']} -> {event['identity']}")
                elif event['event'] == 'face_disappeared':
                    if event['identity'] == 'Unknown':
                        event_summaries.append(f"Unknown person left")
                    else:
                        event_summaries.append(f"{event['identity']} left")
            
            # Create structured log data
            log_data = {
                'source': 'mediapipe',
                'type': 'face_events',
                'events': events,
                'summary': '; '.join(event_summaries),
                'event_count': len(events)
            }
            
            write_to_stream('vision', log_data)
            # MediaPipe face events logged to database silently
            
        except Exception as e:
            print(f"⚠️ Error logging MediaPipe events: {e}")
    
    def _log_face_data_to_database(self):
        """Log structured MediaPipe face/person data to database for Bernard's perception."""
        try:
            # Create structured data about detected faces/people
            faces_data = []
            for face_id, identity in self.face_identities.items():
                confidence = self.face_confidences.get(face_id, 0)
                face_info = {
                    'face_id': face_id,
                    'identity': identity,
                    'confidence': confidence,
                    'status': 'known' if identity != 'Unknown' else 'unknown'
                }
                faces_data.append(face_info)
            
            # Create summary for Bernard's perception
            if faces_data:
                known_faces = [f['identity'] for f in faces_data if f['identity'] != 'Unknown']
                unknown_count = len([f for f in faces_data if f['identity'] == 'Unknown'])
                
                # Build perception summary
                summary_parts = []
                if known_faces:
                    summary_parts.append(f"Known people: {', '.join(known_faces)}")
                if unknown_count > 0:
                    summary_parts.append(f"{unknown_count} unknown person(s)")
                
                perception_summary = '; '.join(summary_parts) if summary_parts else "No people detected"
                
                # Log to database with structured data
                log_data = {
                    'source': 'mediapipe',
                    'type': 'face_tracking',
                    'faces': faces_data,
                    'summary': perception_summary,
                    'face_count': len(faces_data)
                }
                
                write_to_stream('vision', log_data)
                # MediaPipe face data logged to database silently
                
        except Exception as e:
            print(f"⚠️ Error logging MediaPipe data: {e}")
    
    def _extract_face_region(self, frame, face_landmarks):
        """
        Extract the face region from the frame based on the face landmarks.
        
        Args:
            frame: OpenCV video frame (BGR format)
            face_landmarks: MediaPipe face landmarks
            
        Returns:
            Extracted face region as an OpenCV image
        """
        # Get frame dimensions
        height, width, _ = frame.shape
        
        # Get face bounding box (normalized coordinates)
        x_min = min([lm.x for lm in face_landmarks.landmark])
        y_min = min([lm.y for lm in face_landmarks.landmark])
        x_max = max([lm.x for lm in face_landmarks.landmark])
        y_max = max([lm.y for lm in face_landmarks.landmark])
        
        # Convert normalized coordinates to pixel values
        x = int(x_min * width)
        y = int(y_min * height)
        w = int((x_max - x_min) * width)
        h = int((y_max - y_min) * height)
        
        # Ensure coordinates are within frame bounds
        x = max(0, x)
        y = max(0, y)
        w = min(w, width - x)
        h = min(h, height - y)
        
        # Extract face region
        face_img = frame[y:y+h, x:x+w]
        
        return face_img
    
    def _draw_face_box(self, frame, face_landmarks, color):
        """
        Draw a bounding box around the face based on the face landmarks.
        
        Args:
            frame: OpenCV video frame (BGR format)
            face_landmarks: MediaPipe face landmarks
            color: BGR color for the bounding box
        """
        # Get frame dimensions
        height, width, _ = frame.shape
        
        # Get face bounding box (normalized coordinates)
        x_min = min([lm.x for lm in face_landmarks.landmark])
        y_min = min([lm.y for lm in face_landmarks.landmark])
        x_max = max([lm.x for lm in face_landmarks.landmark])
        y_max = max([lm.y for lm in face_landmarks.landmark])
        
        # Convert normalized coordinates to pixel values
        x = int(x_min * width)
        y = int(y_min * height)
        w = int((x_max - x_min) * width)
        h = int((y_max - y_min) * height)
        
        # Ensure coordinates are within frame bounds
        x = max(0, x)
        y = max(0, y)
        w = min(w, width - x)
        h = min(h, height - y)
        
        # Draw rectangle
        cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
    
    def _draw_label(self, frame, face_landmarks, label, color):
        """
        Draw a label above the face based on the face landmarks.
        
        Args:
            frame: OpenCV video frame (BGR format)
            face_landmarks: MediaPipe face landmarks
            label: Label text
            color: BGR color for the label
        """
        # Get frame dimensions
        height, width, _ = frame.shape
        
        # Get face bounding box (normalized coordinates)
        x_min = min([lm.x for lm in face_landmarks.landmark])
        y_min = min([lm.y for lm in face_landmarks.landmark])
        
        # Convert normalized coordinates to pixel values
        x = int(x_min * width)
        y = int(y_min * height)
        
        # Ensure coordinates are within frame bounds
        x = max(0, x)
        y = max(0, y)
        
        # Draw label
        cv2.putText(frame, label, (x, y-10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    
    def _process_recognition_queue(self):
        """
        Process the recognition queue to recognize faces (non-blocking with threads).
        """
        for face_img, face_id in self.recognition_queue:
            # Start recognition in a separate thread so it doesn't block the main loop
            thread = threading.Thread(
                target=self._recognize_face_threaded, 
                args=(face_img, face_id),
                daemon=True
            )
            thread.start()
        
        # Clear recognition queue
        self.recognition_queue = []
    
    def _recognize_face_threaded(self, face_img, face_id):
        """
        Recognize a face in a separate thread to avoid blocking the main video loop.
        """
        try:
            # Acquire recognition lock to prevent concurrent subprocess calls
            with self.recognition_lock:
                # Save face image temporarily for recognition (id_face_module.py expects a file path)
                temp_face_path = f"temp_face_{face_id}.jpg"
                cv2.imwrite(temp_face_path, face_img)
                
                # Use subprocess to call id_face_module.py with timeout
                result = subprocess.run([
                    ".\\vision_env\\Scripts\\python.exe", 
                    "senses\\vision\\id_face_module.py", 
                    "id_image_cli", 
                    temp_face_path
                ], capture_output=True, text=True, cwd=".", timeout=20)
                
                name = result.stdout.strip()
                
                # Clean up temporary file
                try:
                    os.remove(temp_face_path)
                except:
                    pass
                
                # Update tracking data with the identified name (thread-safe updates)
                if name and name != "Unknown":
                    self.face_identities[face_id] = name
                    self.face_confidences[face_id] = 1.0
                    print(f"Identified face {face_id}: {name}")
                    
                    # Log face identification to database (same as vision_module.py)
                    write_to_stream('vision', {'description': f'face Identified: {name}'})
                else:
                    self.face_identities[face_id] = "Unknown"
                    self.face_confidences[face_id] = 0
        
        except subprocess.TimeoutExpired:
            print(f"Face identification for {face_id} timed out after 20 seconds. Marking as Unknown.")
            # Clean up temp file if it exists
            try:
                if 'temp_face_path' in locals():
                    os.remove(temp_face_path)
            except:
                pass
            # Mark as unknown due to timeout
            self.face_identities[face_id] = "Unknown"
            self.face_confidences[face_id] = 0
        except Exception as e:
            print(f"Error recognizing face {face_id}: {str(e)}")
            # Clean up temp file if it exists
            try:
                if 'temp_face_path' in locals():
                    os.remove(temp_face_path)
            except:
                pass
            # Mark as unknown on error
            self.face_identities[face_id] = "Unknown"
            self.face_confidences[face_id] = 0
    
    def _get_face_centroid(self, face_landmarks, width, height):
        """Calculate the centroid (center point) of a face."""
        x_coords = [lm.x * width for lm in face_landmarks.landmark]
        y_coords = [lm.y * height for lm in face_landmarks.landmark]
        centroid_x = sum(x_coords) / len(x_coords)
        centroid_y = sum(y_coords) / len(y_coords)
        return (int(centroid_x), int(centroid_y))
    
    def _distance(self, point1, point2):
        """Calculate Euclidean distance between two points."""
        return ((point1[0] - point2[0]) ** 2 + (point1[1] - point2[1]) ** 2) ** 0.5
    
    def _assign_face_id(self, face_centroid):
        """Assign a stable face ID based on centroid tracking."""
        # Find the closest existing face track
        min_distance = float('inf')
        closest_face_id = None
        
        for face_id, track_data in self.face_tracks.items():
            distance = self._distance(face_centroid, track_data["centroid"])
            if distance < min_distance and distance < self.max_face_distance:
                min_distance = distance
                closest_face_id = face_id
        
        if closest_face_id is not None:
            # Update existing track
            self.face_tracks[closest_face_id]["centroid"] = face_centroid
            self.face_tracks[closest_face_id]["last_seen"] = self.frame_count
            return closest_face_id
        else:
            # Create new track
            new_face_id = f"face_{self.next_face_id}"
            self.next_face_id += 1
            self.face_tracks[new_face_id] = {
                "centroid": face_centroid,
                "last_seen": self.frame_count
            }
            return new_face_id
    
    def _cleanup_old_tracks(self):
        """Remove face tracks that haven't been seen for a while."""
        max_age = 30  # Remove tracks not seen for 30 frames
        tracks_to_remove = []
        
        for face_id, track_data in self.face_tracks.items():
            if self.frame_count - track_data["last_seen"] > max_age:
                tracks_to_remove.append(face_id)
        
        for face_id in tracks_to_remove:
            del self.face_tracks[face_id]
            # Also clean up associated data
            if face_id in self.face_identities:
                del self.face_identities[face_id]
            if face_id in self.face_confidences:
                del self.face_confidences[face_id]
            if face_id in self.last_recognition_time:
                del self.last_recognition_time[face_id]
            self.faces_identified.discard(face_id)
    
    def reset(self):
        """
        Reset the tracker state.
        """
        self.last_recognition_time = {}
        self.recognition_history = defaultdict(lambda: deque(maxlen=MAX_RECOGNITION_HISTORY))
        self.face_identities = {}
        self.face_confidences = {}
    
    def __del__(self):
        """
        Clean up resources.
        """
        # MediaPipe resources will auto-clean

async def main():
    """
    Main function to run the face tracker directly using CameraService.
    """
    parser = argparse.ArgumentParser(description="MediaPipe Face Detection with DeepFace Recognition")
    parser.add_argument('--interval', type=float, default=RECOGNITION_INTERVAL,
                      help=f'Recognition interval in seconds (default: {RECOGNITION_INTERVAL})')
    parser.add_argument('--threshold', type=float, default=CONFIDENCE_THRESHOLD,
                      help=f'Confidence threshold (default: {CONFIDENCE_THRESHOLD})')
    
    args = parser.parse_args()
    
    # Initialize VisionTracker
    vision_tracker = VisionTracker(
        recognition_interval=args.interval,
        confidence_threshold=args.threshold
    )
    
    # Initialize CameraService
    try:
        camera = await CameraService.instance()
        print("Camera service initialized successfully")
    except CameraUnavailableError as e:
        print(f"Error: Could not initialize camera service: {e}")
        return
    
    print("Starting MediaPipe Face Tracker...")
    print("Press 'Q' to quit")
    
    try:
        # Subscribe to camera stream for fresh frames
        async for frame, timestamp in camera.subscribe():
            try:
                # Process frame with face tracker
                output_frame = vision_tracker.process_frame(frame)
                
                # Display instructions
                cv2.putText(output_frame, "Press 'Q' to quit", 
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                # Display the frame
                cv2.imshow("MediaPipe Face Tracker", output_frame)
                
                # Exit on 'q' press
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
                    
            except CameraUnavailableError as e:
                print(f"Camera error: {e}")
                await asyncio.sleep(1)  # Wait before retrying
                continue
                
    except Exception as e:
        print(f"Error during face tracking: {str(e)}")
    finally:
        await camera.shutdown()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    asyncio.run(main())
