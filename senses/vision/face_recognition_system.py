import os
import json
import cv2
import numpy as np
from datetime import datetime
from typing import Optional, List, Dict, Tuple, Any

import mediapipe as mp
import face_recognition  # Added for future embedding-based recognition
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# Path to the official Face Landmarker model
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'models', 'face_landmarker.task')

class FaceRecognitionSystem:
    """
    Manages face recognition using MediaPipe's FaceLandmarker for landmark detection.
    This creates geometric features from facial landmarks for face recognition.
    """

    def __init__(self, faces_db_path: str = "known_faces.json"):
        """
        Initializes the recognition system with the specified database path.

        Args:
            faces_db_path (str, optional): Path to the JSON file storing known faces.
                                       Defaults to "known_faces.json".
        """
        self.faces_db_path = os.path.join(os.path.dirname(__file__), faces_db_path)
        self.recognizer = self._create_recognizer()
        self.known_faces = self.load_known_faces()

        # --- Similarity Thresholds ---
        self.recognition_threshold = 0.80  # Minimum similarity to be considered a potential match
        self.strict_threshold = 0.85       # Minimum similarity for a high-confidence match
        self.gap_threshold = 0.05          # Minimum difference between best and second-best match

    def _create_recognizer(self) -> Optional[vision.FaceLandmarker]:
        """
        Creates and configures the MediaPipe Face Landmarker.
        """
        try:
            if not os.path.exists(MODEL_PATH):
                print(f"❌ FATAL: Model file not found at {MODEL_PATH}")
                return None

            base_options = python.BaseOptions(
                model_asset_path=MODEL_PATH,
                delegate=python.BaseOptions.Delegate.CPU
            )

            options = vision.FaceLandmarkerOptions(
                base_options=base_options,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=True, # Needed for pose
                num_faces=1,
                running_mode=vision.RunningMode.IMAGE
            )

            recognizer = vision.FaceLandmarker.create_from_options(options)
            print("✅ FaceLandmarker recognizer created successfully.")
            return recognizer

        except Exception as e:
            print(f"❌ Failed to create FaceLandmarker: {e}")
            return None

    def _extract_geometric_features(self, landmarks: list) -> Optional[np.ndarray]:
        """
        Extracts a feature vector from a list of face landmarks.
        """
        if not landmarks:
            return None
        try:
            points = np.array([[lm.x, lm.y] for lm in landmarks])

            # Key landmark indices (MediaPipe 468 face landmarks)
            left_eye = points[33]
            right_eye = points[263]
            nose_tip = points[1]
            mouth_left = points[61]
            mouth_right = points[291]
            chin = points[175]
            forehead_top = points[10]

            # Calculate distances and ratios
            features = []
            eye_distance = np.linalg.norm(right_eye - left_eye)
            if eye_distance == 0: return None # Avoid division by zero

            # Normalize all features by eye distance
            features.append(np.linalg.norm(nose_tip - ((left_eye + right_eye) / 2)) / eye_distance)
            features.append(np.linalg.norm(mouth_left - mouth_right) / eye_distance)
            features.append(np.linalg.norm(chin - nose_tip) / eye_distance)
            features.append(np.linalg.norm(forehead_top - nose_tip) / eye_distance)

            # More detailed features
            left_eyebrow = points[70]
            right_eyebrow = points[300]
            features.append(np.linalg.norm(left_eyebrow - left_eye) / eye_distance)
            features.append(np.linalg.norm(right_eyebrow - right_eye) / eye_distance)

            # Face width to height ratio
            face_width = np.linalg.norm(points[234] - points[454])
            face_height = np.linalg.norm(forehead_top - chin)
            if face_height > 0:
                features.append(face_width / face_height)
            else:
                features.append(0)

            # Mouth aspect ratio
            mouth_top = points[13]
            mouth_bottom = points[14]
            mouth_height = np.linalg.norm(mouth_top - mouth_bottom)
            mouth_width = np.linalg.norm(mouth_left - mouth_right)
            if mouth_width > 0:
                features.append(mouth_height / mouth_width)
            else:
                features.append(0)
                
            # Cheekbone prominence
            left_cheek = points[116]
            right_cheek = points[345]
            features.append(np.linalg.norm(left_cheek - right_cheek) / face_width if face_width > 0 else 0)

            # Jaw shape
            jaw_left = points[172]
            jaw_right = points[397]
            features.append(np.linalg.norm(jaw_left - jaw_right) / face_width if face_width > 0 else 0)
            
            # Nose length to bridge ratio
            nose_bridge = points[6]
            features.append(np.linalg.norm(nose_tip - nose_bridge) / face_height if face_height > 0 else 0)

            # Eye-to-eyebrow, nose-to-mouth, etc.
            features.append(np.linalg.norm(left_eye - left_eyebrow) / eye_distance)
            features.append(np.linalg.norm(right_eye - right_eyebrow) / eye_distance)
            features.append(np.linalg.norm(nose_tip - mouth_left) / eye_distance)
            features.append(np.linalg.norm(nose_tip - mouth_right) / eye_distance)

            return np.array(features, dtype=np.float32)

        except Exception as e:
            print(f"❌ Error extracting geometric features: {e}")
            return None

    def _estimate_head_pose(self, transformation_matrix: Optional[np.ndarray]) -> Tuple[str, str, str]:
        """
        Estimates head pose (roll, pitch, yaw) from the transformation matrix.
        """
        if transformation_matrix is None:
            return "N/A", "N/A", "N/A"
            
        # Decompose the rotation matrix to get Euler angles
        sy = np.sqrt(transformation_matrix[0, 0] * transformation_matrix[0, 0] + transformation_matrix[1, 0] * transformation_matrix[1, 0])
        singular = sy < 1e-6

        if not singular:
            x = np.arctan2(transformation_matrix[2, 1], transformation_matrix[2, 2])
            y = np.arctan2(-transformation_matrix[2, 0], sy)
            z = np.arctan2(transformation_matrix[1, 0], transformation_matrix[0, 0])
        else:
            x = np.arctan2(-transformation_matrix[1, 2], transformation_matrix[1, 1])
            y = np.arctan2(-transformation_matrix[2, 0], sy)
            z = 0

        # Convert radians to degrees
        roll = np.degrees(x)
        pitch = np.degrees(y)
        yaw = np.degrees(z)

        # Format for display
        roll_str = f"Roll: {roll:.1f}"
        pitch_str = f"Pitch: {pitch:.1f}"
        yaw_str = f"Yaw: {yaw:.1f}"
        
        return roll_str, pitch_str, yaw_str

    def _cosine_similarity(self, v1: np.ndarray, v2: np.ndarray) -> float:
        """Safely calculate cosine similarity; returns 0 if shapes differ or norms are zero."""
        v1 = np.asarray(v1, dtype=np.float32)
        v2 = np.asarray(v2, dtype=np.float32)
        # Skip if dimensionalities don't match
        if v1.shape != v2.shape:
            return 0.0
        norm_v1 = np.linalg.norm(v1)
        norm_v2 = np.linalg.norm(v2)
        if norm_v1 == 0 or norm_v2 == 0:
            return 0.0
        similarity = float(np.dot(v1, v2) / (norm_v1 * norm_v2))
        return float(np.clip(similarity, -1.0, 1.0))

    def load_known_faces(self) -> Dict:
        """
        Load and sanitize the known faces database from JSON file.
        """
        if not os.path.exists(self.faces_db_path):
            with open(self.faces_db_path, 'w') as f:
                json.dump({}, f)
            return {}
        
        try:
            with open(self.faces_db_path, 'r') as f:
                data = json.load(f)
            return self._sanitize_face_data(data)
        except (json.JSONDecodeError, IOError) as e:
            print(f"❌ Error loading or parsing {self.faces_db_path}: {e}. Starting with an empty database.")
            return {}

    def _sanitize_face_data(self, data: Dict) -> Dict:
        """
        Sanitize face data to ensure it matches the expected format.
        """
        if not isinstance(data, dict):
            return {}
            
        sanitized = {}
        for name, person_data in data.items():
            if isinstance(person_data, dict) and 'features' in person_data and isinstance(person_data['features'], list):
                valid_features = []
                for f_entry in person_data['features']:
                    if (
                        isinstance(f_entry, dict)
                        and 'feature' in f_entry
                        and isinstance(f_entry['feature'], list)
                        and len(f_entry['feature']) == 128
                    ):
                        valid_features.append(f_entry)
                
                if valid_features:
                    person_data['features'] = valid_features
                    sanitized[name] = person_data
        return sanitized
    
    def save_known_faces(self):
        """
        Save the current known faces database to a JSON file.
        """
        try:
            with open(self.faces_db_path, 'w') as f:
                json.dump(self.known_faces, f, indent=4)
        except IOError as e:
            print(f"❌ Error saving faces to {self.faces_db_path}: {e}")

    def recognize_face(self, detection_result: vision.FaceLandmarkerResult) -> Tuple[Optional[str], float, Tuple[str, str, str]]:
        """
        Recognizes a face from FaceLandmarker results.

        Args:
            detection_result: The result from a FaceLandmarker detection.

        Returns:
            A tuple of (name, confidence, (roll, pitch, yaw)).
        """
        pose = ("N/A", "N/A", "N/A")
        if not detection_result or not detection_result.face_landmarks:
            return None, 0.0, pose

        if detection_result.facial_transformation_matrixes:
            pose = self._estimate_head_pose(detection_result.facial_transformation_matrixes[0])

        current_features = self._extract_geometric_features(detection_result.face_landmarks[0])
        if current_features is None:
            return None, 0.0, pose

        if not self.known_faces:
            return "Unknown", 0.0, pose

        best_match_name = None
        best_avg_similarity = 0.0
        second_best_avg_similarity = 0.0

        for name, person_data in self.known_faces.items():
            similarities = [self._cosine_similarity(current_features, np.array(f['feature']))
                            for f in person_data['features']
                            if len(f['feature']) == len(current_features)]
            if not similarities:
                continue
            
            avg_similarity = np.mean(similarities)

            if avg_similarity > best_avg_similarity:
                second_best_avg_similarity = best_avg_similarity
                best_avg_similarity = avg_similarity
                best_match_name = name
            elif avg_similarity > second_best_avg_similarity:
                second_best_avg_similarity = avg_similarity

        confidence_gap = best_avg_similarity - second_best_avg_similarity
        if best_avg_similarity >= self.strict_threshold or \
           (best_avg_similarity >= self.recognition_threshold and confidence_gap >= self.gap_threshold):
            return best_match_name, best_avg_similarity, pose

        return "Unknown", best_avg_similarity, pose

    def enroll_face_multi_angle(self, name: str, features_data: List[Dict]) -> bool:
        """
        Enroll a face with multiple angle features for robust recognition.
        """
        if name in self.known_faces:
            print(f"Updating existing entry for {name}.")
            self.known_faces[name]['features'].extend(features_data)
            self.known_faces[name]['last_updated'] = datetime.now().isoformat()
        else:
            print(f"Creating new entry for {name}.")
            self.known_faces[name] = {
                'features': features_data,
                'enrolled_date': datetime.now().isoformat(),
                'last_updated': datetime.now().isoformat()
            }
        
        self.save_known_faces()
        print(f"✅ Enrolled/updated {name} with {len(features_data)} new angle(s). Total angles: {len(self.known_faces[name]['features'])}")
        return True

    def detect_and_extract_features(self, image_bgr: np.ndarray) -> Tuple[Optional[np.ndarray], Optional[vision.FaceLandmarkerResult]]:
        """
        Detects landmarks and extracts features from a single image.
        """
        if self.recognizer is None:
            return None, None
        
        try:
            rgb_image = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_image)
            detection_result = self.recognizer.detect(mp_image)
            
            if detection_result and detection_result.face_landmarks:
                features = self._extract_geometric_features(detection_result.face_landmarks[0])
                return features, detection_result
            return None, detection_result
        except Exception as e:
            print(f"❌ Error in detect_and_extract_features: {e}")
            return None, None

        # end of detect_and_extract_features

    # ------------------ Embedding-based methods ------------------
    def recognize_embedding(self, embedding: np.ndarray) -> Tuple[str, float]:
        """Compare a 128-D embedding to the database and return (name, similarity)."""
        if embedding is None or not self.known_faces:
            return "Unknown", 0.0

        best_name = "Unknown"
        best_sim = 0.0
        second_best = 0.0

        for name, pdata in self.known_faces.items():
            sims = [self._cosine_similarity(embedding, np.array(f['feature']))
                    for f in pdata['features'] if len(f['feature']) == len(embedding)]
            if not sims:
                continue
            avg = float(np.mean(sims))
            if avg > best_sim:
                second_best = best_sim
                best_sim = avg
                best_name = name
            elif avg > second_best:
                second_best = avg

        gap = best_sim - second_best
        if best_sim >= self.strict_threshold or (best_sim >= self.recognition_threshold and gap >= self.gap_threshold):
            return best_name, best_sim
        return "Unknown", best_sim

    # ------------------ Embedding-based helpers ------------------
    def get_face_embedding(self, image_bgr: np.ndarray) -> Optional[np.ndarray]:
        """Return a 128-dimensional embedding for the given BGR face crop using `face_recognition`."""
        try:
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            # face_locations expects RGB
            boxes = face_recognition.face_locations(rgb, model="hog")
            if not boxes:
                return None
            encodings = face_recognition.face_encodings(rgb, boxes)
            return encodings[0] if encodings else None
        except Exception as e:
            print(f"❌ Error generating face embedding: {e}")
            return None

    # Legacy convenience wrappers for existing scripts ----------------
    def detect_face_landmarks(self, image_bgr: np.ndarray):
        """Back-compat: returns FaceLandmarkerResult like old API."""
        _, res = self.detect_and_extract_features(image_bgr)
        return res

    def get_face_features(self, image_bgr: np.ndarray):
        """Back-compat: returns geometric feature vector like old API."""
        feats, _ = self.detect_and_extract_features(image_bgr)
        return feats

    # ------------------------------------------------------------
    def estimate_pose(self, detection_result) -> Tuple[str, str, str]:
        """Public helper to format head pose from FaceLandmarkerResult."""
        if detection_result and detection_result.facial_transformation_matrixes:
            return self._estimate_head_pose(detection_result.facial_transformation_matrixes[0])
        return ("N/A", "N/A", "N/A")
