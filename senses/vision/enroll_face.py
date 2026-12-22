#!/usr/bin/env python3
"""
Face Enrollment Script for Bernard AI
Allows you to add your face to Bernard's recognition database.
"""

import cv2
import sys
import os
from datetime import datetime

# Add the project root to the path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

from senses.vision.face_recognition_system import FaceRecognitionSystem
import mediapipe as mp

# MediaPipe setup
mp_face_mesh = mp.solutions.face_mesh
mp_drawing = mp.solutions.drawing_utils

def enroll_face(name: str):
    """Enroll a new face in the recognition system."""
    
    print(f"=== Face Enrollment for '{name}' ===")
    print("Instructions:")
    print("1. Look directly at the camera")
    print("2. Keep your face well-lit and clearly visible")
    print("3. Press SPACE when ready to capture")
    print("4. Press 'q' to quit without enrolling")
    print("5. Press 'r' to retry capture")
    print()
    
    # Try different camera indices
    cap = None
    for camera_idx in range(3):  # Try cameras 0, 1, 2
        print(f"Trying camera {camera_idx}...")
        test_cap = cv2.VideoCapture(camera_idx)
        if test_cap.isOpened():
            # Test if we can actually read a frame
            ret, test_frame = test_cap.read()
            if ret and test_frame is not None:
                print(f"✅ Successfully opened camera {camera_idx}")
                cap = test_cap
                break
            else:
                test_cap.release()
        else:
            test_cap.release()
    
    if cap is None:
        print("❌ Error: Could not open any camera (0, 1, 2)")
        print("Make sure:")
        print("- Your camera is not being used by another application")
        print("- Camera permissions are granted")
        print("- Try closing other camera applications (including the MediaPipe module)")
        return False
    
    # Set camera properties for better performance
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer to avoid lag
    
    # Initialize MediaPipe Face Mesh
    face_mesh = mp_face_mesh.FaceMesh(
        static_image_mode=False,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5
    )
    
    # Initialize face recognition system
    face_recognition_system = FaceRecognitionSystem()
    
    enrolled = False
    
    try:
        # Warm up camera
        print("Warming up camera...")
        for _ in range(5):
            ret, frame = cap.read()
            if not ret:
                print("⚠️  Warning: Camera warm-up failed")
                break
        
        print("Camera ready! Position your face and press SPACE to capture.")
        
        while not enrolled:
            ret, frame = cap.read()
            if not ret or frame is None:
                print("❌ Error: Could not read frame from camera")
                break
            
            # Convert BGR to RGB for MediaPipe
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Process face mesh
            face_mesh_results = face_mesh.process(rgb_frame)
            
            # Draw cleaner face mesh if detected
            if face_mesh_results.multi_face_landmarks:
                for face_landmarks in face_mesh_results.multi_face_landmarks:
                    # Draw only face contours for cleaner visualization
                    mp_drawing.draw_landmarks(
                        frame, 
                        face_landmarks, 
                        mp_face_mesh.FACEMESH_CONTOURS,
                        landmark_drawing_spec=mp_drawing.DrawingSpec(color=(0, 255, 0), thickness=1, circle_radius=1),
                        connection_drawing_spec=mp_drawing.DrawingSpec(color=(0, 255, 0), thickness=1)
                    )
                
                # Add status text
                cv2.putText(frame, f"Enrolling: {name}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                cv2.putText(frame, "Face detected! Press SPACE to capture", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                cv2.putText(frame, f"Faces: {len(face_mesh_results.multi_face_landmarks)}", (10, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            else:
                cv2.putText(frame, "No face detected", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                cv2.putText(frame, "Position your face in view", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            
            # Add instructions
            cv2.putText(frame, "SPACE: Capture | Q: Quit | R: Retry", (10, frame.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            
            # Display frame
            cv2.imshow(f'Face Enrollment - {name}', frame)
            
            # Handle key presses
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('q'):
                print("Enrollment cancelled by user")
                break
            elif key == ord(' '):  # Space key
                if face_mesh_results.multi_face_landmarks:
                    print("🔄 Attempting to enroll face...")
                    # Attempt to enroll the face
                    success = face_recognition_system.add_face_from_frame(name, frame, face_mesh_results, 0)
                    
                    if success:
                        print(f"✅ Successfully enrolled '{name}'!")
                        print(f"Face features extracted and saved to database.")
                        enrolled = True
                        
                        # Show success message on frame
                        cv2.putText(frame, "SUCCESS! Face enrolled!", (10, frame.shape[0] // 2), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 3)
                        cv2.imshow(f'Face Enrollment - {name}', frame)
                        cv2.waitKey(2000)  # Show success message for 2 seconds
                    else:
                        print("❌ Failed to enroll face. Please try again.")
                        cv2.putText(frame, "FAILED! Press R to retry", (10, frame.shape[0] // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                        cv2.imshow(f'Face Enrollment - {name}', frame)
                        cv2.waitKey(1500)
                else:
                    print("No face detected. Please position your face clearly in view.")
            elif key == ord('r'):
                print("Retrying capture...")
                continue
    
    except KeyboardInterrupt:
        print("\nEnrollment interrupted by user")
    except Exception as e:
        print(f"❌ Unexpected error during enrollment: {e}")
    
    finally:
        if cap:
            cap.release()
        cv2.destroyAllWindows()
        face_mesh.close()
    
    return enrolled

def main():
    """Main function for face enrollment."""
    print("=== Bernard AI Face Enrollment System ===")
    print()
    
    # Get name from user
    if len(sys.argv) > 1:
        name = sys.argv[1]
    else:
        name = input("Enter the name for this face: ").strip()
    
    if not name:
        print("Error: Name cannot be empty")
        return
    
    # Check if face already exists
    face_recognition_system = FaceRecognitionSystem()
    if name in face_recognition_system.get_known_people():
        response = input(f"Face for '{name}' already exists. Replace it? (y/N): ").strip().lower()
        if response != 'y':
            print("Enrollment cancelled")
            return
    
    # Start enrollment
    success = enroll_face(name)
    
    if success:
        print(f"\n🎉 '{name}' has been successfully enrolled!")
        print("Bernard will now be able to recognize this person.")
        
        # Show current database
        known_people = face_recognition_system.get_known_people()
        print(f"\nKnown people in database: {', '.join(known_people)}")
    else:
        print(f"\n❌ Failed to enroll '{name}'")

if __name__ == '__main__':
    main()
