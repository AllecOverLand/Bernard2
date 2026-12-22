import cv2
import base64
import requests
import json
import time
import subprocess
import os
import sys
import asyncio

# Adjust the path to core.database_manager based on how this script is run
# If run from project root (e.g., python senses/vision/vision_module.py):
# from core.database_manager import write_to_stream, initialize_database
# If this module is imported elsewhere and that's how DB is init, this might not be needed here.
# For standalone execution or direct execution from project root:
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from core.database_manager import write_to_stream, initialize_database, read_from_stream

# Add camera service import (Phase 2)
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from camera_service import CameraService, CameraUnavailableError

# --- Configuration ---
LLAMA_SERVER_CWD = os.path.join(os.path.expanduser("~"), "Downloads", "installs", "llama-b5503-bin-win-cuda-11.7-x64")
LLAMA_SERVER_EXE_PATH = os.path.join(LLAMA_SERVER_CWD, "llama-server.exe")
VISION_API_URL = "http://localhost:8080/v1/chat/completions"
DEFAULT_INSTRUCTION = "What do you see in this image? Describe it briefly If there are words you can read, include them."

CAPTURE_INTERVAL_SECONDS = 5  # How often to capture and analyze an image (testing non-blocking fix)
WEBCAM_INDEX = 0  # 0 is usually the default webcam
IMAGE_WIDTH = 640 # Width to resize captured image
IMAGE_HEIGHT = 480 # Height to resize captured image

llama_server_process = None

def start_llama_server():
    """Starts the llama-server.exe as a background process."""
    global llama_server_process
    if llama_server_process is None or llama_server_process.poll() is not None:
        try:
            # Starting LLaMA server
            # Using subprocess.Popen for non-blocking execution
            # CREATE_NEW_PROCESS_GROUP is used to allow independent termination if needed
            # Add the model argument to the command
            server_command = [LLAMA_SERVER_EXE_PATH, "-hf", "ggml-org/SmolVLM-500M-Instruct-GGUF"]
            # Capture stdout and stderr to diagnose startup issues
            llama_server_process = subprocess.Popen(
                server_command,
                cwd=LLAMA_SERVER_CWD,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            # LLaMA server process started
            # Pre-communicate block
            
            stdout_data, stderr_data = b'', b'' # Initialize to empty bytes
            try:
                # Entering try block
                # communicate() waits for process to terminate or timeout.
                stdout_data, stderr_data = llama_server_process.communicate(timeout=10)
                # If communicate completes without TimeoutExpired, the process terminated.
                # Process terminated within 10s
                # Server terminated unexpectedly
                if stdout_data:
                    print(f"LLaMA Server STDOUT:\n{stdout_data.decode(errors='ignore')}")
                if stderr_data:
                    print(f"LLaMA Server STDERR:\n{stderr_data.decode(errors='ignore')}")
                print("[DEBUG] start_llama_server: Returning False (server terminated)")
                return False
            except subprocess.TimeoutExpired:
                # Communicate timed out
                # This is the expected path if the server is running after 10 seconds.
                if llama_server_process.poll() is None:
                    # Server appears running - continue to final check
                    pass
                else:
                    # Server died around timeout - return False
                    return False
            except Exception as e:
                # This catches other exceptions from communicate() itself or surrounding logic.
                # Exception during communicate
                # Attempt to get output if process exists and has pipes
                if llama_server_process and llama_server_process.stdout and llama_server_process.stderr:
                    try:
                        stdout_data = llama_server_process.stdout.read() 
                        stderr_data = llama_server_process.stderr.read()
                        if stdout_data:
                            print(f"LLaMA Server STDOUT (on exception):\n{stdout_data.decode(errors='ignore')}")
                        if stderr_data:
                            print(f"LLaMA Server STDERR (on exception):\n{stderr_data.decode(errors='ignore')}")
                    except Exception as e_read:
                        print(f"[DEBUG] start_llama_server: Error reading pipes on exception: {e_read}")
                # Returning False due to exception
                return False
            
            # Checking server status
            # If we reached here after TimeoutExpired and poll() was None, server is considered running.
            if llama_server_process.poll() is None:
                # Final check - server running
                return True
            else:
                # Final check - server not running
                # It might have died between the TimeoutExpired and this check, though unlikely.
                # Ensure any final output is captured if possible (might be redundant if already done).
                if not (stdout_data or stderr_data): # if we haven't printed output yet from an earlier termination
                    stdout_data, stderr_data = llama_server_process.communicate()
                    if stdout_data: print(f"LLaMA Server STDOUT (final check):\n{stdout_data.decode(errors='ignore')}")
                    if stderr_data: print(f"LLaMA Server STDERR (final check):\n{stderr_data.decode(errors='ignore')}")
                return False

            # Server appears to be running
            return True
        except Exception as e:
            # Error starting server
            llama_server_process = None
            return False
    else:
        # Server already running
        return True

def stop_llama_server():
    """Stops the llama-server.exe if it's running."""
    global llama_server_process
    if llama_server_process and llama_server_process.poll() is None:
        # Stopping LLaMA server
        try:
            # Terminate the process group
            llama_server_process.terminate() # or .kill() if terminate doesn't work
            llama_server_process.wait(timeout=5) # Wait for termination
            # Server stopped
        except subprocess.TimeoutExpired:
            # Server kill attempt
            llama_server_process.kill()
            llama_server_process.wait()
            # Server killed
        except Exception as e:
            # Error stopping server
            pass
        finally:
            llama_server_process = None

def capture_image_and_encode(frame):
    """Resizes and encodes a frame as Base64 JPEG.
    
    Args:
        frame: BGR image frame from CameraService
        
    Returns:
        str: Base64 encoded JPEG data URL, or None if encoding fails
    """
    if frame is None:
        # No frame provided
        return None
    
    # Resize the frame
    resized_frame = cv2.resize(frame, (IMAGE_WIDTH, IMAGE_HEIGHT))
    
    # Encode to JPEG format in memory
    success, encoded_image = cv2.imencode('.jpg', resized_frame)
    if not success:
        # Could not encode image
        return None
    
    # Convert to Base64 string
    base64_image = base64.b64encode(encoded_image).decode('utf-8')
    return f"data:image/jpeg;base64,{base64_image}"

def get_vision_description(image_base64_url: str, instruction: str):
    """Sends the image and instruction to the vision API and gets a description."""
    payload = {
        "max_tokens": 150,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": instruction},
                    {"type": "image_url", "image_url": {"url": image_base64_url}}
                ]
            }
        ]
    }
    try:
        response = requests.post(VISION_API_URL, json=payload, timeout=30) # 30 second timeout
        response.raise_for_status()  # Raises an HTTPError for bad responses (4XX or 5XX)
        data = response.json()
        description = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not description:
            # Empty description from API
            # API response logged
            pass
        return description
    except requests.exceptions.RequestException as e:
        # Error sending Vision API request
        pass
    except json.JSONDecodeError:
        # Error decoding JSON response
        pass
    except Exception as e:
        # Unexpected error in vision description
        pass
    return None

async def main_loop():
    """Main loop to capture images, get descriptions, and log them using CameraService."""
    # Initialize database (ensure table exists)
    initialize_database()

    if not start_llama_server():
        # Failed to start LLaMA server
        return

    # Initialize CameraService
    try:
        camera = await CameraService.instance()
        # Camera service initialized
    except CameraUnavailableError as e:
        # Could not initialize camera service
        stop_llama_server()
        return

    try:
        # Subscribe to camera stream for fresh frames
        async for frame, timestamp in camera.subscribe():
            try:
                # Process frame for vision analysis
                image_base64 = capture_image_and_encode(frame)
                if image_base64:
                    # Image captured
                    description = get_vision_description(image_base64, DEFAULT_INSTRUCTION)
                    if description:
                        # Vision API response received
                        # Log to database
                        write_to_stream('vision', {'description': description, 'instruction': DEFAULT_INSTRUCTION})
                        # Vision data logged
                    else:
                        # Failed to get description
                        pass
                else:
                    # Failed to capture/encode image
                    pass
                    
            except CameraUnavailableError as e:
                # Camera error - retrying
                await asyncio.sleep(1)  # Wait before retrying
                continue
            
            # Check if llama_server is still running
            if llama_server_process and llama_server_process.poll() is not None:
                print("LLaMA server process seems to have stopped unexpectedly. Attempting to restart...")
                if not start_llama_server():
                    print("Failed to restart LLaMA server. Exiting vision module.")
                    break # Exit loop if server can't be restarted

            await asyncio.sleep(CAPTURE_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("Vision module interrupted by user. Shutting down...")
    except Exception as e:
        print(f"An error occurred in the main loop: {e}")
    finally:
        print("Shutting down camera service and LLaMA server...")
        await camera.shutdown()
        stop_llama_server()
        cv2.destroyAllWindows() # Close any OpenCV windows if they were opened

def get_vision_data():
    """
    Get unified vision data from both MediaPipe and SmolVLM for Bernard's perception.
    
    Returns:
        list: List of vision context items combining face tracking and scene analysis
    """
    try:
        # Get recent vision data from database (last 30 seconds, up to 10 entries)
        vision_entries = read_from_stream(module_name='vision', time_limit_seconds=30, limit=10)
        
        # Process and combine vision data
        unified_context = []
        
        for timestamp, module_name, data_payload in vision_entries:
            try:
                import json
                data = json.loads(data_payload) if isinstance(data_payload, str) else data_payload
                
                # Create unified context entry
                context_item = {
                    'timestamp': timestamp,
                    'source': data.get('source', 'unknown'),
                    'type': data.get('type', 'general')
                }
                
                # Handle MediaPipe face tracking data
                if data.get('source') == 'mediapipe':
                    context_item.update({
                        'content': data.get('summary', 'Face tracking data'),
                        'faces': data.get('faces', []),
                        'face_count': data.get('face_count', 0)
                    })
                
                # Handle SmolVLM scene analysis data
                elif 'description' in data:
                    context_item.update({
                        'content': data.get('description', 'Scene analysis'),
                        'instruction': data.get('instruction', ''),
                        'source': 'smolvlm',
                        'type': 'scene_analysis'
                    })
                
                # Add other vision data types
                else:
                    context_item.update({
                        'content': str(data),
                        'raw_data': data
                    })
                
                unified_context.append(context_item)
                
            except Exception as e:
                print(f"Error processing vision entry: {e}")
                continue
        
        return unified_context
    
    except Exception as e:
        print(f"Error getting unified vision data: {e}")
        return []

if __name__ == '__main__':
    asyncio.run(main_loop())
