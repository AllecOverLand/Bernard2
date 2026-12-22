import cv2
import mediapipe as mp
import sys
import os

# Add the project root to the path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from senses.vision.face_recognition_system import FaceRecognitionSystem

# --- MediaPipe Configuration ---
mp_face_detection = mp.solutions.face_detection
mp_drawing = mp.solutions.drawing_utils
mp_pose = mp.solutions.pose
mp_hands = mp.solutions.hands

# --- Configuration ---
WEBCAM_INDEX = 0
CONFIDENCE_THRESHOLD = 0.5
SHOW_DISPLAY = True

class MediaPipeVisionModule:
    def __init__(self):
        self.cap = None
        self.face_detection = None
        self.pose = None
        self.hands = None
        self.face_recognition_system = FaceRecognitionSystem()
        self.initialize_camera()
        self.initialize_mediapipe()

    def initialize_camera(self):
        """Initialize the webcam."""
        try:
            self.cap = cv2.VideoCapture(WEBCAM_INDEX)
            if not self.cap.isOpened():
                raise IOError(f"Cannot open webcam index {WEBCAM_INDEX}")
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            print("✅ Camera initialized successfully")
        except Exception as e:
            print(f"❌ Error initializing camera: {e}")
            raise

    def initialize_mediapipe(self):
        """Initialize MediaPipe solutions."""
        try:
            self.face_detection = mp_face_detection.FaceDetection(
                model_selection=1, min_detection_confidence=CONFIDENCE_THRESHOLD)
            self.pose = mp_pose.Pose(
                static_image_mode=False, model_complexity=1,
                smooth_landmarks=True, min_detection_confidence=CONFIDENCE_THRESHOLD)
            self.hands = mp_hands.Hands(
                static_image_mode=False, max_num_hands=2,
                min_detection_confidence=CONFIDENCE_THRESHOLD)
            print("✅ MediaPipe solutions initialized successfully")
        except Exception as e:
            print(f"❌ Error initializing MediaPipe: {e}")
            raise

    def recognize_faces_in_frame(self, frame, face_results):
        """Recognize faces from detection results and return structured data."""
        recognized_faces = []
        if not face_results.detections:
            return recognized_faces

        height, width, _ = frame.shape
        for detection in face_results.detections:
            bbox_data = detection.location_data.relative_bounding_box
            x1 = int(bbox_data.xmin * width)
            y1 = int(bbox_data.ymin * height)
            x2 = int((bbox_data.xmin + bbox_data.width) * width)
            y2 = int((bbox_data.ymin + bbox_data.height) * height)

            # Ensure the bounding box is within the frame boundaries
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(width - 1, x2), min(height - 1, y2)

            if x2 <= x1 or y2 <= y1:
                continue
                
            face_roi = frame[y1:y2, x1:x2]
            if face_roi.size == 0:
                continue

            # Estimate head pose via FaceLandmarker (re-using existing path)
            _, detection_result = self.face_recognition_system.detect_and_extract_features(face_roi)
            pose = ("N/A", "N/A", "N/A")
            if detection_result:
                pose = self.face_recognition_system.estimate_pose(detection_result)

            # --- Recognition using embeddings first ---
            method = "embedding"
            embedding = self.face_recognition_system.get_face_embedding(face_roi)
            if embedding is not None:
                name, confidence = self.face_recognition_system.recognize_embedding(embedding)
            else:
                # Fallback: use geometric feature recognition
                name, confidence = "Unknown", 0.0
                method = "none"

            # Debug logging
            print(f"[RECOGNIZED] {name} ({confidence:.2f}) via {method}")

            recognized_faces.append({
                "name": name,
                "confidence": confidence,
                "pose": pose,  # (roll, pitch, yaw)
                "box": (x1, y1, x2, y2),
                "method": method
            })
        return recognized_faces

    def draw_detections(self, frame, pose_results, hand_results, recognized_faces):
        """Draw all detections and recognition results on the frame."""
        # Draw recognized face info
        for face_data in recognized_faces:
            x1, y1, x2, y2 = face_data['box']
            name = face_data['name']
            confidence = face_data['confidence']
            roll, pitch, yaw = face_data['pose']

            # Choose color based on recognition result
            color = (0, 255, 0) if name != "Unknown" else (0, 0, 255)

            # Draw bounding box
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

            # Prepare label text
            if name != "Unknown":
                label = f"{name} ({confidence:.2f})"
            else:
                label = "Unknown"
            text_y = y1 - 10 if y1 > 20 else y2 + 20
            cv2.putText(frame, label, (x1, text_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

            # Draw head pose - pose is already a tuple of formatted strings
            text_color = (255, 255, 255)
            cv2.putText(frame, roll, (x1, y2 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1)
            cv2.putText(frame, pitch, (x1, y2 + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1)
            cv2.putText(frame, yaw, (x1, y2 + 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1)

        # Draw pose and hand landmarks
        if pose_results.pose_landmarks:
            mp_drawing.draw_landmarks(frame, pose_results.pose_landmarks, mp_pose.POSE_CONNECTIONS)
        if hand_results.multi_hand_landmarks:
            for hand_landmarks in hand_results.multi_hand_landmarks:
                mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)

    def run(self):
        """Main loop for capturing, processing, and displaying video."""
        while self.cap.isOpened():
            ret, frame = self.cap.read()
            if not ret:
                print("❌ Failed to grab frame")
                break

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb_frame.flags.writeable = False

            # Perform detections
            face_results = self.face_detection.process(rgb_frame)
            pose_results = self.pose.process(rgb_frame)
            hand_results = self.hands.process(rgb_frame)

            # Recognize faces
            # Pass a copy of the frame to avoid drawing on the image used for recognition
            recognized_faces = self.recognize_faces_in_frame(frame.copy(), face_results)
            
            if SHOW_DISPLAY:
                # Draw all detections on the original frame
                self.draw_detections(frame, pose_results, hand_results, recognized_faces)
                cv2.imshow('MediaPipe Vision', frame)
                if cv2.waitKey(5) & 0xFF == ord('q'):
                    break
        self.cleanup()

    def cleanup(self):
        """Clean up resources."""
        self.cap.release()
        if self.face_detection:
            self.face_detection.close()
        if self.pose:
            self.pose.close()
        if self.hands:
            self.hands.close()
        if SHOW_DISPLAY:
            cv2.destroyAllWindows()
        print("✅ Resources cleaned up.")

def main():
    """Main entry point."""
    print("🚀 Starting MediaPipe Vision Module...")
    try:
        vision_module = MediaPipeVisionModule()
        vision_module.run()
    except Exception as e:
        print(f"❌ An error occurred during execution: {e}")

if __name__ == '__main__':
    main()
