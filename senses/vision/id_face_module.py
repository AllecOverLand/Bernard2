#!/usr/bin/env python
"""
id_face_module.py - Facial Recognition Module using DeepFace

Modes:
1. learn_face: Enroll a new face with a name
   Usage: python id_face_module.py learn_face "User Name"
   
2. id_face: Identify faces from known database
   Usage: python id_face_module.py id_face
   
3. id_image: Identify faces from a static image file
   Usage: python id_face_module.py id_image "image_path.jpg"
   
4. id_image_no_ui: Identify faces from a static image file without showing UI
   Usage: python id_face_module.py id_image_no_ui "image_path.jpg"
   
5. id_image_cli: Identify faces from a static image file and print only the name for CLI use
   Usage: python id_face_module.py id_image_cli "image_path.jpg"
   
6. Interactive Mode (Default): 
   Usage: python id_face_module.py
   - Shows video feed in identification mode
   - Press 'E' to enroll a new face
   - Press 'Q' to quit
"""

import os
import sys
import argparse
import cv2
import numpy as np
from deepface import DeepFace

# Define paths
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
# DeepFace uses a folder structure where each person's faces are in a folder with their name
DB_PATH = os.path.join(CURRENT_DIR, "db_faces")
os.makedirs(DB_PATH, exist_ok=True)

def learn_face(name):
    """
    Learn and store a face with the given name.
    
    Args:
        name (str): Name of the person whose face is being enrolled
    """
    print(f"Starting face enrollment for {name}...")
    print("Press SPACE to capture the face. Press Q to quit.")
    
    # Create folder for the person if it doesn't exist
    person_folder = os.path.join(DB_PATH, name)
    os.makedirs(person_folder, exist_ok=True)
    
    # Count existing images to avoid overwriting
    existing_faces = len([f for f in os.listdir(person_folder) if f.endswith('.jpg')])
    
    # Open webcam
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Error: Could not open webcam.")
        return False
    
    face_captured = False
    
    while not face_captured:
        ret, frame = cap.read()
        if not ret:
            print("Error: Failed to capture image from webcam.")
            break
        
        # Show instructions on the frame
        cv2.putText(frame, "Press SPACE to capture, Q to quit", 
                   (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Display the frame
        cv2.imshow("Face Enrollment", frame)
        
        # Wait for key press
        key = cv2.waitKey(1) & 0xFF
        
        # If 'q' is pressed, quit
        if key == ord('q'):
            print("Face enrollment canceled.")
            break
        
        # If space is pressed, capture the face
        if key == 32:  # Space key
            try:
                # Detect face in the image to ensure quality
                # Use DeepFace.extract_faces (current API) instead of directly importing the function
                face_objs = DeepFace.extract_faces(img_path=frame, detector_backend='mtcnn', enforce_detection=True)
                
                if len(face_objs) > 0:
                    # Save the image in the person's folder
                    img_path = os.path.join(person_folder, f"{name}_{existing_faces + 1}.jpg")
                    cv2.imwrite(img_path, frame)
                    print(f"✓ Face captured and saved as {img_path}")
                    face_captured = True
                else:
                    print("No face detected. Please try again.")
            except Exception as e:
                print(f"Error during face detection: {str(e)}")
                print("Please try again with good lighting and face clearly visible.")
    
    cap.release()
    cv2.destroyAllWindows()
    
    if face_captured:
        print(f"Face enrollment complete for {name}.")
        return True
    else:
        print("Face enrollment failed.")
        return False

def id_face():
    """
    Identify faces from the webcam feed using the stored database.
    """
    print("Starting face identification...")
    print("Press Q to quit.")
    
    # Check if the database exists and has faces
    if not os.path.exists(DB_PATH) or not os.listdir(DB_PATH):
        print("No faces in the database. Please enroll faces first.")
        return False
    
    # Open webcam
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Error: Could not open webcam.")
        return False
        
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Error: Failed to capture image from webcam.")
                break
                
            # Display press Q to quit
            cv2.putText(frame, "Press Q to quit", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            try:
                # Try to detect and identify faces in the frame
                results = DeepFace.find(img_path=frame, db_path=DB_PATH, 
                                       detector_backend='mtcnn', 
                                       enforce_detection=False,
                                       silent=True)
                
                # Process the results
                if len(results) > 0 and len(results[0]) > 0:
                    # First, detect faces in the image so we can draw boxes
                    faces = DeepFace.extract_faces(img_path=frame, 
                                                  detector_backend='mtcnn', 
                                                  enforce_detection=False)
                    
                    # Draw boxes around faces and label them
                    for i, face in enumerate(faces):
                        # Get face region
                        face_region = face['facial_area']
                        x = face_region['x']
                        y = face_region['y']
                        w = face_region['w']
                        h = face_region['h']
                        
                        # Try to get the identity
                        if i < len(results) and len(results[i]) > 0:
                            # Extract identity from the match
                            try:
                                identity_path = results[i].iloc[0]['identity']
                                identity = os.path.basename(os.path.dirname(identity_path))
                                distance = results[i].iloc[0]['distance']
                                similarity = 1 - distance  # Convert distance to similarity score
                                
                                # Draw rectangle and name
                                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                                cv2.putText(frame, f"{identity} ({similarity:.2f})", 
                                           (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                            except:
                                # If there's an error processing the identity
                                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 0, 255), 2)
                                cv2.putText(frame, "Unknown", 
                                           (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
                        else:
                            # No match found
                            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 0, 255), 2)
                            cv2.putText(frame, "Unknown", 
                                       (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
            except Exception as e:
                # Just continue if there's an error in face recognition
                pass
                
            # Display the frame
            cv2.imshow("Face Identification", frame)
            
            # Exit on 'q' press
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
                
    except Exception as e:
        print(f"Error during face identification: {str(e)}")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        
    return True

def interactive_mode():
    """
    Interactive mode with live face identification and option to enroll.
    - Press 'E' to enroll a new face
    - Press 'Q' to quit
    """
    print("Starting interactive mode...")
    print("Press 'E' to enroll a new face, 'Q' to quit.")
    
    # Open webcam
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Error: Could not open webcam.")
        return
    
    # Check if database exists
    if not os.path.exists(DB_PATH):
        os.makedirs(DB_PATH, exist_ok=True)
    
    # If database is empty, show message
    db_empty = len(os.listdir(DB_PATH)) == 0
    
    while True:
        ret, frame = cap.read()
        if not ret:
            print("Error: Failed to capture image from webcam.")
            break
        
        # If database has faces, perform face recognition
        if not db_empty:
            try:
                # Extract faces from the frame
                faces = DeepFace.extract_faces(
                    img_path=frame,
                    detector_backend='mtcnn',
                    enforce_detection=False
                )
                
                # If faces were found, try to identify them
                if faces:
                    # Try to match each detected face with the database
                    try:
                        # Find matches in the database
                        results = DeepFace.find(
                            img_path=frame,
                            db_path=DB_PATH,
                            detector_backend='mtcnn',
                            enforce_detection=False,
                            silent=True
                        )
                        
                        # Draw boxes around faces and label them
                        for i, face in enumerate(faces):
                            # Get face region
                            face_region = face['facial_area']
                            x = face_region['x']
                            y = face_region['y']
                            w = face_region['w']
                            h = face_region['h']
                            
                            # Try to get the identity
                            if i < len(results) and len(results[i]) > 0:
                                # Extract identity from the match
                                try:
                                    identity_path = results[i].iloc[0]['identity']
                                    identity = os.path.basename(os.path.dirname(identity_path))
                                    distance = results[i].iloc[0]['distance']
                                    similarity = 1 - distance  # Convert distance to similarity score
                                    
                                    # Draw rectangle and name
                                    cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                                    cv2.putText(frame, f"{identity} ({similarity:.2f})", 
                                               (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                                except:
                                    # If there's an error processing the identity
                                    cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 0, 255), 2)
                                    cv2.putText(frame, "Unknown", 
                                               (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
                            else:
                                # No match found
                                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 0, 255), 2)
                                cv2.putText(frame, "Unknown", 
                                           (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
                    except Exception as e:
                        # If identification fails, just continue
                        pass
            except Exception as e:
                # If face detection fails, just show the frame
                pass
        
        # Draw instructions on the frame
        if db_empty:
            cv2.putText(frame, "No faces in database. Press 'E' to enroll.", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        else:
            cv2.putText(frame, "Press 'E' to enroll, 'Q' to quit", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Display the frame
        cv2.imshow("Interactive Face Recognition", frame)
        
        # Wait for key press
        key = cv2.waitKey(1) & 0xFF
        
        # If 'q' is pressed, quit
        if key == ord('q'):
            break
        
        # If 'e' is pressed, enter enrollment mode
        if key == ord('e'):
            cap.release()
            cv2.destroyAllWindows()
            
            # Get name for enrollment
            name = input("Enter name for face enrollment: ")
            if name:
                learn_face(name)
                
                # Update db_empty status
                db_empty = len(os.listdir(DB_PATH)) == 0
                
                # Reopen webcam
                cap = cv2.VideoCapture(0)
                if not cap.isOpened():
                    print("Error: Could not reopen webcam.")
                    return
    
    cap.release()
    cv2.destroyAllWindows()

def id_face_from_image(image_path):
    """
    Identify faces from a static image file.
    
    Args:
        image_path: Path to the image file.
        
    Returns:
        A list of dictionaries, each containing name, confidence, and face coordinates.
    """
    # Check if the image exists
    if not os.path.isfile(image_path):
        print(f"Error: Image not found at {image_path}")
        return []
    
    # Check if the database exists and has faces
    if not os.path.exists(DB_PATH) or not os.listdir(DB_PATH):
        print("No faces in the database. Please enroll faces first.")
        return []
        
    # Load the image
    try:
        image = cv2.imread(image_path)
        if image is None:
            print(f"Error: Could not load image from {image_path}")
            return []
    except Exception as e:
        print(f"Error loading image: {str(e)}")
        return []
        
    # Try to detect and identify faces in the image
    identifications = []
    try:
        # Extract faces from the image
        faces = DeepFace.extract_faces(img_path=image, 
                                      detector_backend='mtcnn', 
                                      enforce_detection=False)
                                      
        # If faces were found, try to identify them
        if faces:
            # Find matches in the database
            results = DeepFace.find(img_path=image, db_path=DB_PATH, 
                                   detector_backend='mtcnn', 
                                   enforce_detection=False,
                                   silent=True)
            
            # Create a copy of the image for drawing
            display_image = image.copy()
            
            # Process each face
            for i, face in enumerate(faces):
                # Get face region
                face_region = face['facial_area']
                x = face_region['x']
                y = face_region['y']
                w = face_region['w']
                h = face_region['h']
                
                # Default to unknown
                name = "Unknown"
                similarity = 0.0
                color = (0, 0, 255)  # Red for unknown
                
                # Try to get the identity
                if i < len(results) and len(results[i]) > 0:
                    try:
                        identity_path = results[i].iloc[0]['identity']
                        name = os.path.basename(os.path.dirname(identity_path))
                        distance = results[i].iloc[0]['distance']
                        similarity = 1 - distance  # Convert distance to similarity score
                        color = (0, 255, 0)  # Green for recognized
                    except:
                        pass  # Keep as unknown if there's an error
                
                # Draw rectangle and name on the display image
                cv2.rectangle(display_image, (x, y), (x+w, y+h), color, 2)
                cv2.putText(display_image, f"{name} ({similarity:.2f})", 
                           (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
                
                # Add to identifications list
                identifications.append({
                    'name': name,
                    'confidence': similarity,
                    'x': x,
                    'y': y,
                    'width': w,
                    'height': h
                })
                
            # Display the image with face identifications
            cv2.imshow("Face Identification", display_image)
            cv2.waitKey(0)
            cv2.destroyAllWindows()
            
    except Exception as e:
        print(f"Error identifying faces: {str(e)}")
        
    return identifications

def id_face_from_image_no_ui(image_path):
    """
    Identify faces from a static image file without showing UI.
    
    Args:
        image_path: Path to the image file.
        
    Returns:
        A list of dictionaries, each containing name, confidence, and face coordinates.
    """
    # Check if the image exists
    if not os.path.isfile(image_path):
        print(f"Error: Image not found at {image_path}")
        return []
    
    # Check if the database exists and has faces
    if not os.path.exists(DB_PATH) or not os.listdir(DB_PATH):
        print("No faces in the database. Please enroll faces first.")
        return []
        
    # Load the image
    try:
        image = cv2.imread(image_path)
        if image is None:
            print(f"Error: Could not load image from {image_path}")
            return []
    except Exception as e:
        print(f"Error loading image: {str(e)}")
        return []
        
    # Try to detect and identify faces in the image
    identifications = []
    try:
        # Extract faces from the image
        faces = DeepFace.extract_faces(img_path=image, 
                                      detector_backend='mtcnn', 
                                      enforce_detection=False)
                                      
        # If faces were found, try to identify them
        if faces:
            # Find matches in the database
            results = DeepFace.find(img_path=image, db_path=DB_PATH, 
                                   detector_backend='mtcnn', 
                                   enforce_detection=False,
                                   silent=True)
            
            # Process each face
            for i, face in enumerate(faces):
                # Get face region
                face_region = face['facial_area']
                x = face_region['x']
                y = face_region['y']
                w = face_region['w']
                h = face_region['h']
                
                # Default to unknown
                name = "Unknown"
                similarity = 0.0
                
                # Try to get the identity
                if i < len(results) and len(results[i]) > 0:
                    try:
                        identity_path = results[i].iloc[0]['identity']
                        name = os.path.basename(os.path.dirname(identity_path))
                        distance = results[i].iloc[0]['distance']
                        similarity = 1 - distance  # Convert distance to similarity score
                    except:
                        pass  # Keep as unknown if there's an error
                
                # Add to identifications list
                identifications.append({
                    'name': name,
                    'confidence': similarity,
                    'x': x,
                    'y': y,
                    'width': w,
                    'height': h
                })
                
    except Exception as e:
        print(f"Error identifying faces: {str(e)}")
        
    return identifications

def id_face_from_image_cli(image_path):
    """
    Identify faces from a static image file and return only the name for CLI use.
    
    Args:
        image_path: Path to the image file.
        
    Returns:
        String: Name of the identified person or "Unknown"
    """
    # Check if the image exists
    if not os.path.isfile(image_path):
        return "Unknown"
    
    # Check if the database exists and has faces
    if not os.path.exists(DB_PATH) or not os.listdir(DB_PATH):
        return "Unknown"
        
    # Load the image
    try:
        image = cv2.imread(image_path)
        if image is None:
            return "Unknown"
    except Exception as e:
        return "Unknown"
        
    # Try to detect and identify faces in the image
    try:
        # Extract faces from the image
        faces = DeepFace.extract_faces(img_path=image, 
                                      detector_backend='mtcnn', 
                                      enforce_detection=False)
                                      
        # If faces were found, try to identify them
        if faces:
            # Find matches in the database
            results = DeepFace.find(img_path=image, db_path=DB_PATH, 
                                   detector_backend='mtcnn', 
                                   enforce_detection=False,
                                   silent=True)
            
            # Process the first face (normally only one face per cropped image)
            if len(results) > 0 and len(results[0]) > 0:
                try:
                    identity_path = results[0].iloc[0]['identity']
                    name = os.path.basename(os.path.dirname(identity_path))
                    return name
                except:
                    return "Unknown"
                    
    except Exception as e:
        return "Unknown"
        
    return "Unknown"

def display_id_results(image_path, identifications):
    """
    Display the results of face identification.
    
    Args:
        image_path: Path to the original image
        identifications: List of identification results
    """
    if not identifications:
        print("No faces identified in the image.")
        return
        
    print(f"Found {len(identifications)} face(s) in the image:")
    for i, person in enumerate(identifications):
        print(f"Face #{i+1}: {person['name']} (confidence: {person['confidence']:.2f})")

def main():
    """
    Main function to parse arguments and call the appropriate function.
    """
    parser = argparse.ArgumentParser(description="Facial Recognition Module using DeepFace")
    parser.add_argument('mode', nargs='?', default='interactive', 
                      help='Mode of operation: learn_face, id_face, id_image, id_image_no_ui, id_image_cli, or interactive (default)')
    parser.add_argument('name', nargs='?', help='Name for learn_face mode or image path for id_image mode')
    
    args = parser.parse_args()
    
    if args.mode == 'learn_face':
        if not args.name:
            print("Error: Name is required for learn_face mode.")
            return
        learn_face(args.name)
    elif args.mode == 'id_face':
        id_face()
    elif args.mode == 'id_image':
        if not args.name:
            print("Error: Image path is required for id_image mode.")
            return
        identifications = id_face_from_image(args.name)
        display_id_results(args.name, identifications)
    elif args.mode == 'id_image_no_ui':
        if not args.name:
            print("Error: Image path is required for id_image_no_ui mode.")
            return
        identifications = id_face_from_image_no_ui(args.name)
        display_id_results(args.name, identifications)
    elif args.mode == 'id_image_cli':
        if not args.name:
            print("Error: Image path is required for id_image_cli mode.")
            return
        print(id_face_from_image_cli(args.name))
    elif args.mode == 'interactive':
        # Default to interactive mode
        interactive_mode()
    else:
        print(f"Invalid mode: {args.mode}")
        print("Available modes: learn_face, id_face, id_image, id_image_no_ui, id_image_cli, interactive")
        return

if __name__ == "__main__":
    main()
