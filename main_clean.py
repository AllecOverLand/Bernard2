"""Bernard 2.0 - Modular Personal Assistant

After Phase 1 extraction, main.py simply orchestrates the modules that handle
specific responsibilities such as speech I/O, intent routing, memory, etc.
Core information flow:
1. Listen (STT) → 2. Classify → 3. Route → 4. Execute → 5. Respond (TTS)
"""
import argparse
import asyncio
import json
import logging
import os
import signal
import subprocess
import sys
import time
import traceback
from datetime import datetime
from typing import Dict, Any, Optional, List, Tuple

# Configure file logging with detailed output
file_handler = logging.FileHandler('bernard.log')
file_handler.setLevel(logging.DEBUG)
file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(file_formatter)

# Configure console logging with minimal output
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_formatter = logging.Formatter('%(message)s')
console_handler.setFormatter(console_formatter)

# Setup root logger
logging.basicConfig(
    level=logging.DEBUG,
    handlers=[file_handler, console_handler]
)

# Set our logger
logger = logging.getLogger('bernard')

# Suppress noisy loggers
for logger_name in ['httpcore', 'httpx', 'openai', 'urllib3', 'asyncio']:
    logging.getLogger(logger_name).setLevel(logging.WARNING)

# Local imports
from intent_router import IntentRouter
from llm_client import LLMClient
from memory_manager import MemoryManager
from speech_io import listen, speak
from state_manager import BernardState as State
from grounded_recall import apply_recall_guardrails
from sensors.vision_sensor import Sensor as VisionSensor
from memory_module import MemoryModule

# Instantiate memory_module for periodic SQL-to-memvid sync
memory_module = MemoryModule()

# Globals
use_keyboard = False
verbose_mode = False
vision_enabled = False
running = True
log_file = None
vision_process = None  # Track vision launcher process

# In-memory conversation history for reliable short-term memory (restored from original main.py)
conversation = []


def start_vision_system():
    """Start the combined vision launcher process."""
    global vision_process, vision_enabled
    
    if vision_process is not None:
        logger.info("Vision system is already running")
        return True
    
    try:
        vision_script = os.path.join(os.path.dirname(__file__), 'senses', 'vision', 'combined_vision_launcher.py')
        python_exe = os.path.join(os.path.dirname(__file__), 'bernard_env', 'Scripts', 'python.exe')
        
        logger.info("Starting vision system...")
        
        # Control vision system output: suppress most output but allow camera to work
        if verbose_mode:
            # Verbose mode: show all output (same as direct execution)
            vision_process = subprocess.Popen(
                [python_exe, vision_script],
                cwd=os.path.dirname(__file__)
            )
        else:
            # Non-verbose mode: use detached process to avoid blocking
            # This mimics direct execution but captures output
            vision_process = subprocess.Popen(
                [python_exe, vision_script],
                stdout=None,  # Allow stdout to work for camera
                stderr=None,  # Allow stderr to work for camera  
                cwd=os.path.dirname(__file__),
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if hasattr(subprocess, 'CREATE_NEW_PROCESS_GROUP') else 0
            )
        
        # Wait a moment and validate the process is actually running
        import time
        time.sleep(2)
        
        if vision_process.poll() is None:
            # Process is still running
            vision_enabled = True
            print("👁️ Vision system started successfully")
            return True
        else:
            # Process terminated immediately - get error details
            stdout, stderr = vision_process.communicate()
            error_msg = f"Vision process terminated immediately. Exit code: {vision_process.returncode}"
            if stderr:
                error_msg += f"\nError: {stderr.decode()}"
            if stdout:
                error_msg += f"\nOutput: {stdout.decode()}"
            
            logger.error(error_msg)
            vision_process = None
            vision_enabled = False
            return False
        
    except Exception as e:
        logger.error(f"Failed to start vision system: {e}")
        vision_process = None
        vision_enabled = False
        return False


def stop_vision_system():
    """Stop the combined vision launcher process."""
    global vision_process, vision_enabled
    
    if vision_process is None:
        logger.info("Vision system is not running")
        return True
    
    try:
        logger.info("Stopping vision system...")
        vision_process.terminate()
        
        # Wait for process to terminate gracefully
        try:
            vision_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            logger.warning("Vision process didn't terminate gracefully, forcing shutdown")
            vision_process.kill()
            vision_process.wait()
        
        vision_process = None
        vision_enabled = False
        logger.info("Vision system stopped")
        return True
        
    except Exception as e:
        logger.error(f"Error stopping vision system: {e}")
        vision_process = None
        vision_enabled = False
        return False


def toggle_vision_system():
    """Toggle the vision system on/off."""
    if vision_enabled and vision_process is not None:
        return stop_vision_system()
    else:
        return start_vision_system()


async def handle_intent(text: str) -> Tuple[str, bool]:
    """Process the detected user intent and return a response and whether to exit.
    
    Args:
        text: User input text
        
    Returns:
        tuple: (response_text, should_exit)
    """
    global use_keyboard
    
    try:
        # Process user input and get intent
        # User-facing: Bernard acknowledges input naturally, not as 'You:'
        logger.info(f"User input: {text}")
        intent_result = await IntentRouter.classify(text)
        intent = intent_result.get("intent", "chat")
        
        # Get any necessary context
        state.mark_interaction()
        vision_context = state.get_vision_context()
        # Use global in-memory conversation history (restored from original main.py)
        global conversation
        history = conversation.copy()  # Use the in-memory conversation history
        
        # Handle special intents first
        if intent == "exit":
            # User-facing: Goodbye handled by TTS or return, not print
            logger.info("Bernard says goodbye.")
            return "", True
            
        # Handle input mode switching
        if intent == "switch_to_keyboard":
            use_keyboard = True
            response = "Switched to keyboard input mode. You can now type your messages."
            logger.info(f"Bernard response: {response}")
            return response, False
            
        if intent == "switch_to_microphone":
            use_keyboard = False
            response = "Switched to microphone input mode. I'm now listening for your voice."
            logger.info(f"Bernard response: {response}")
            return response, False
        
        # Handle vision system commands
        if "vision on" in text.lower() or "start vision" in text.lower() or "enable vision" in text.lower():
            if start_vision_system():
                response = "Vision system started! I can now see and analyze your environment."
            else:
                response = "Sorry, I couldn't start the vision system. Please check the logs for details."
            logger.info(f"Bernard response: {response}")
            return response, False
            
        if "vision off" in text.lower() or "stop vision" in text.lower() or "disable vision" in text.lower():
            if stop_vision_system():
                response = "Vision system stopped. I'm no longer analyzing visual input."
            else:
                response = "Sorry, I couldn't stop the vision system. Please check the logs for details."
            logger.info(f"Bernard response: {response}")
            return response, False
            
        if "toggle vision" in text.lower() or "vision toggle" in text.lower():
            if toggle_vision_system():
                status = "enabled" if vision_enabled else "disabled"
                response = f"Vision system {status}."
            else:
                response = "Sorry, I couldn't toggle the vision system. Please check the logs for details."
            logger.info(f"Bernard response: {response}")
            return response, False
            
        # Update vision context from database before generating response
        if vision_enabled:
            try:
                # Get recent vision data from database (structured format)
                from senses.vision.vision_module import get_vision_data
                recent_vision = get_vision_data()  # Returns structured data
                
                if recent_vision:
                    # Parse structured vision data
                    face_data = []
                    scene_descriptions = []
                    
                    # Process vision entries silently
                    for entry in recent_vision:
                        # Handle MediaPipe face tracking data
                        if entry.get('source') == 'mediapipe' or entry.get('type') == 'face_tracking':
                            content = entry.get('content', '')
                            faces = entry.get('faces', [])
                            if content or faces:
                                face_data.append(content if content else f"Detected {len(faces)} faces")
                        
                        # Handle SmolVLM scene analysis
                        elif entry.get('source') == 'smolvlm' or entry.get('type') == 'scene_analysis':
                            content = entry.get('content', '')
                            if content and len(content) > 10:  # Valid scene description
                                scene_descriptions.append(content)
                        
                        # Handle raw content (fallback)
                        elif 'content' in entry:
                            content = entry['content']
                            content_lower = content.lower()
                            
                            # Dynamically get face names from db_faces directory
                            db_faces_dir = os.path.join(os.path.dirname(__file__), 'senses', 'vision', 'db_faces')
                            known_faces = []
                            
                            if os.path.exists(db_faces_dir) and os.path.isdir(db_faces_dir):
                                known_faces = [d.lower() for d in os.listdir(db_faces_dir) 
                                               if os.path.isdir(os.path.join(db_faces_dir, d))]
                            
                            logger.debug(f"Known faces from db_faces: {known_faces}")
                            
                            # Check if content contains any known face names
                            face_name_match = False
                            for face_name in known_faces:
                                if face_name.lower() in content_lower:
                                    face_name_match = True
                                    break
                            
                            # Check for structured face data or dynamic face names
                            is_face_data = (
                                entry.get('type') == 'face' or 
                                entry.get('source') == 'face_detection' or
                                face_name_match or
                                any(key in content_lower for key in ['face', 'person'])
                            )
                            
                            if is_face_data:
                                face_data.append(content)
                            else:
                                scene_descriptions.append(content)
                    
                    # Create vision context for state manager
                    vision_context = []
                    context_entry = {}
                    
                    if face_data:
                        context_entry['faces'] = face_data
                    
                    if scene_descriptions:
                        context_entry['scene_description'] = scene_descriptions[0]  # Most recent
                    
                    if context_entry:
                        vision_context.append(context_entry)
                        state.update_vision(vision_context)
                    
            except Exception as e:
                logger.debug(f"Could not update vision context: {e}")
        
        # Start with system message from state (now includes vision context)
        system_prompt = state.get_system_prompt()
        
        # Add explicit vision context if vision is enabled
        if vision_enabled:
            try:
                from core.database_manager import read_from_stream
                from senses.vision.vision_module import get_vision_data
                
                vision_info = []
                
                # Get recent face identifications from vision database using SQLite
                identified_faces = set()
                
                try:
                    import sqlite3
                    import json
                    import time
                    
                    conn = sqlite3.connect('BernardBrain.db')
                    cursor = conn.cursor()
                    
                    # Get recent vision entries from last 30 seconds
                    cutoff_time = time.time() - 30
                    cursor.execute("""
                        SELECT timestamp, module_name, data_payload 
                        FROM agi_data_stream 
                        WHERE module_name = 'vision' AND timestamp > ? 
                        ORDER BY timestamp DESC 
                        LIMIT 10
                    """, (cutoff_time,))
                    
                    recent_vision_db = cursor.fetchall()
                    conn.close()
                    
                    for timestamp, module_name, data_payload in recent_vision_db:
                        try:
                            # Parse JSON data payload
                            data = json.loads(data_payload)
                            description = data.get('description', '')
                            if 'face Identified:' in description:
                                face_name = description.replace('face Identified: ', '').strip()
                                if face_name and face_name != 'Unknown':
                                    identified_faces.add(face_name)
                        except (json.JSONDecodeError, AttributeError, KeyError):
                            continue
                            
                except (sqlite3.Error, ImportError) as e:
                    print(f"[DEBUG] Vision database access error: {e}")
                    # Continue without face identification if DB access fails
                
                # Create a structured person-centric vision context
                vision_context = ["CURRENT VISUAL CONTEXT:"]
                
                # Get recent SmolVLM scene descriptions
                recent_vision = get_vision_data()
                scene_descriptions = []
                if recent_vision:
                    for entry in recent_vision:
                        if entry.get('source') == 'smolvlm':
                            content = entry.get('content', '')
                            if content and len(content) > 10:
                                scene_descriptions.append(content)
                
                # Build person-centric context if we've identified faces
                if identified_faces:
                    for face_name in identified_faces:
                        # Start with person identification
                        person_section = [f"Person identified: {face_name}"]
                        
                        # Extract and categorize scene details
                        appearance_details = []
                        activity_details = []
                        location_details = []
                        environment_details = []
                        
                        # Simple categorization of scene descriptions
                        appearance_keywords = ['wearing', 'glasses', 'beard', 'hair', 'shirtless', 'bare chest', 'shirt']
                        activity_keywords = ['sitting', 'standing', 'holding', 'speaking', 'looking', 'singing']
                        location_keywords = ['in a room', 'in front of', 'at the back', 'behind', 'chair', 'doorframe']
                        
                        for scene in scene_descriptions:
                            # Skip any scene descriptions that just repeat the face ID
                            if f"face Identified: {face_name}" in scene:
                                continue
                                
                            # Simple categorization based on keywords
                            scene_lower = scene.lower()
                            
                            # Extract appearance details
                            appearance_found = False
                            for keyword in appearance_keywords:
                                if keyword in scene_lower:
                                    appearance_found = True
                                    if 'man' in scene_lower and not any(detail.startswith('Appearance:') for detail in appearance_details):
                                        appearance_details.append(f"Appearance: {scene}")
                                    elif not any(detail.startswith('Appearance:') for detail in appearance_details):
                                        appearance_details.append(f"Appearance: Person described as {scene}")
                                    else:
                                        appearance_details.append(scene)
                                    break
                            
                            # Extract activity details
                            activity_found = False
                            for keyword in activity_keywords:
                                if keyword in scene_lower:
                                    activity_found = True
                                    if not any(detail.startswith('Activity:') for detail in activity_details):
                                        activity_details.append(f"Activity: {scene}")
                                    else:
                                        activity_details.append(scene)
                                    break
                            
                            # Extract location details
                            location_found = False
                            for keyword in location_keywords:
                                if keyword in scene_lower:
                                    location_found = True
                                    if not any(detail.startswith('Location:') for detail in location_details):
                                        location_details.append(f"Location: {scene}")
                                    else:
                                        location_details.append(scene)
                                    break
                            
                            # If not categorized yet, add to environment details
                            if not appearance_found and not activity_found and not location_found:
                                environment_details.append(scene)
                        
                        # Add categorized details as bullet points
                        if appearance_details:
                            for i, detail in enumerate(appearance_details[:2]):
                                if i == 0:
                                    person_section.append(f"- {detail}")
                                else:
                                    person_section.append(f"  {detail}")
                        
                        if activity_details:
                            for i, detail in enumerate(activity_details[:2]):
                                if i == 0:
                                    person_section.append(f"- {detail}")
                                else:
                                    person_section.append(f"  {detail}")
                        
                        if location_details:
                            for i, detail in enumerate(location_details[:2]):
                                if i == 0:
                                    person_section.append(f"- {detail}")
                                else:
                                    person_section.append(f"  {detail}")
                        
                        # Add this person's section to the vision context
                        vision_context.extend(person_section)
                    
                    # Add environment details if available
                    if environment_details:
                        vision_context.append("\nEnvironment details:")
                        for detail in environment_details[:3]:  # Limit to 3 environment details
                            vision_context.append(f"- Room contains {detail}")
                else:
                    # No identified faces, just include the scene descriptions
                    for scene in scene_descriptions[:3]:
                        vision_context.append(f"Current scene: {scene}")
                
                print(f"[DEBUG] Vision info to add: {vision_context}")
                if len(vision_context) > 1:  # More than just the header
                    formatted_vision_context = "\n\n" + "\n".join(vision_context)
                    system_prompt += formatted_vision_context
                    print(f"[DEBUG] Added vision context: {formatted_vision_context}")
            except Exception as e:
                print(f"[DEBUG] Vision context error: {e}")
                logger.debug(f"Could not load vision context: {e}")
        
        messages = [{"role": "system", "content": system_prompt}]
        
        # Initialize recall routing flag
        use_sliding_window_only = False
        
        # Add any relevant context based on intent
        if intent == "recall":
            # RECALL GUARDRAILS: Distinguish short-term vs long-term memory requests
            text_lower = text.lower()
            
            # Short-term patterns (recent/current conversation)
            short_term_patterns = [
                "just talking about", "just said", "just ask", "just mention", "just discuss",
                "were we talking about", "were we discussing", "current conversation",
                "recent conversation", "what we were", "what did we", "what were we",
                "before this", "earlier", "a moment ago", "few minutes ago",
                "last thing", "previous", "what i just", "what you just",
                "thing you said", "what you said", "you said", "said last", "said before",
                "repeat", "say again", "again", "most recent", "just now", "moments ago"
            ]
            
            # Long-term patterns (explicit historical recall)
            long_term_patterns = [
                "remember when", "recall from", "last week", "last month", "yesterday",
                "search memory", "find in memory", "look up", "ago we discussed",
                "previous session", "earlier today", "this morning", "historical"
            ]
            
            # Check if this is a short-term request
            is_short_term = any(pattern in text_lower for pattern in short_term_patterns)
            is_long_term = any(pattern in text_lower for pattern in long_term_patterns)
            
            # Default to long-term if ambiguous, but short-term takes precedence
            use_sliding_window_only = is_short_term and not is_long_term
            
            logger.info(f"RECALL GUARDRAIL ANALYSIS: '{text}' -> short_term={is_short_term}, long_term={is_long_term}, use_sliding_only={use_sliding_window_only}")
            
            # Debug: Show which patterns matched
            matched_short = [p for p in short_term_patterns if p in text_lower]
            matched_long = [p for p in long_term_patterns if p in text_lower]
            logger.info(f"RECALL GUARDRAIL MATCHES: short_term_patterns={matched_short}, long_term_patterns={matched_long}")
            
            if use_sliding_window_only:
                # SHORT-TERM: Use only sliding window context (already in prompt via history)
                logger.info("RECALL GUARDRAIL: Using sliding window context only (short-term query)")
                logger.info(f"RECALL GUARDRAIL: Available conversation history: {len(history) if history else 0} messages")
                if history:
                    recent_msgs = [msg for msg in history[-4:] if msg.get('role') in ['user', 'assistant']]
                    logger.info(f"RECALL GUARDRAIL: Recent conversation sample: {recent_msgs}")
                
                sliding_window_context = (
                    "BERNARD'S SHORT-TERM MEMORY MODE\n"
                    "CRITICAL INSTRUCTIONS:\n"
                    "- You are Bernard. Answer using ONLY the conversation history in this prompt.\n"
                    "- The conversation record contains everything you need to answer this question.\n"
                    "- Focus exclusively on the conversation messages between user and assistant.\n"
                    "- Do not reference vision context, long-term memories, or external data for this query.\n"
                    "- If the answer isn't in the conversation history, say you don't see that in our current discussion.\n"
                    "- Be natural and conversational - this is about our ongoing chat."
                )
                messages.append({"role": "system", "content": sliding_window_context})
                logger.info(f"RECALL GUARDRAIL: Added short-term context instruction")
            else:
                # LONG-TERM: Search database memories
                logger.info("RECALL GUARDRAIL: Using long-term memory search (database query)")
                memories = await MemoryManager.search(text, k=5)  # Get more results for better context
                if memories:
                    # Create grounded recall context with strong anti-hallucination instructions
                    memory_context = (
                        "BERNARD'S LONG-TERM MEMORY RECALL MODE\n"
                        "CRITICAL INSTRUCTIONS:\n"
                        "- You are Bernard. You must ONLY answer using the memories provided below.\n"
                        "- If the answer is not present in these memories, say 'I do not recall that information.'\n"
                        "- NEVER speculate, invent, or add details not found in the memories.\n"
                        "- NEVER reference 'the user' or internal systems - speak as Bernard in first person.\n"
                        "- Present these memories as your own personal recollections.\n"
                        "- Be natural and conversational, but stay strictly within the bounds of retrieved memories.\n\n"
                        "BERNARD'S RETRIEVED MEMORIES:\n" + 
                        "\n".join([f"- {memory}" for memory in memories]) +
                        "\n\nRemember: Only use information from these memories. If unsure, say you don't recall."
                    )
                    messages.append({"role": "system", "content": memory_context})
                else:
                    # No memories found - explicit instruction to say so
                    no_memory_context = (
                        "BERNARD'S LONG-TERM MEMORY RECALL MODE\n"
                        "No relevant memories found for this query. "
                        "You must respond as Bernard saying you do not recall information about this topic. "
                        "Do not speculate or invent any details."
                    )
                    messages.append({"role": "system", "content": no_memory_context})
        elif intent == "internet":
            # Add context for internet searches
            messages.append({"role": "system", "content": "The user is asking about something that requires internet access."})
        
        # Use in-memory conversation history (restored from original main.py approach)
        if history:
            logger.info(f"CONVERSATION: Using in-memory conversation history with {len(history)} messages")
            # For short-term recall queries, use only the conversation history
            if intent == "recall" and use_sliding_window_only:
                # Only add conversation messages, not system prompts or vision context
                for msg in history:
                    if msg.get('role') in ['user', 'assistant']:
                        messages.append(msg)
            else:
                # For all other intents, add the full conversation including system prompts
                messages.extend(history)
        else:
            logger.warning("CONVERSATION: No conversation history available")
        
        # Add the current user message
        messages.append({"role": "user", "content": str(text)})
        
        # Ensure all messages have the required fields
        valid_messages = []
        for msg in messages:
            if not isinstance(msg, dict):
                continue
                
            role = msg.get('role')
            content = msg.get('content')
            
            if not role or not content:
                continue
                
            valid_messages.append({"role": str(role), "content": str(content)})
            
        messages = valid_messages
        
        # Debug: Log final message structure for recall intents
        if intent == "recall":
            logger.info(f"RECALL GUARDRAIL: Final message count: {len(messages)}")
            for i, msg in enumerate(messages):
                role = msg.get('role', 'unknown')
                content_preview = str(msg.get('content', ''))[:100] + ('...' if len(str(msg.get('content', ''))) > 100 else '')
                logger.info(f"RECALL GUARDRAIL: Message {i}: {role} -> {content_preview}")
        
        # Log tool usage if applicable
        tool_used = IntentRouter.INTENT_ACTIONS.get(intent)
        if tool_used:
            print(f"[Tool] Using: {tool_used}")
        
        # Get response from LLM (using restored conversation approach)
        response = await llm.chat(messages, vision_context=vision_context)
        logger.info(f"Generated response: {response}")
        
        # Apply grounded recall guardrails for recall intent
        if intent == "recall":
            # Extract the memories that were used for context
            retrieved_memories = []
            if 'memories' in locals() and memories:  # memories variable from long-term recall logic
                retrieved_memories = memories
            
            # Apply guardrails to prevent hallucination (only for long-term recall)
            if not use_sliding_window_only:  # Only apply strict guardrails for long-term recall
                original_response = response
                response = apply_recall_guardrails(response, retrieved_memories)
                
                if response != original_response:
                    logger.info("RECALL GUARDRAILS: Response modified for safety")
                    logger.debug(f"Original: {original_response}")
                    logger.debug(f"Sanitized: {response}")
            else:
                logger.info("RECALL GUARDRAILS: Short-term recall - no strict guardrails applied")
        
        # Save the interaction to memory
        await MemoryManager.add(
            content=text,
            metadata={"is_user": True, "intent": intent}
        )
        await MemoryManager.add(
            content=response,
            metadata={"is_user": False, "intent": intent}
        )
        
        # Check if we need to exit
        if intent == "exit":
            logger.info("Exit intent detected, shutting down...")
            return "Goodbye! Shutting down.", True
        
        return response, False
        
    except Exception as e:
        error_msg = f"Error handling intent: {str(e)}\n{traceback.format_exc()}"
        logger.error(error_msg)
        return "I encountered an error processing your request. Please try again.", False


async def handle_input() -> str:
    """Get input from keyboard or microphone."""
    if use_keyboard:
        print("Type your input and press enter: ")
        # Run in a thread to not block the event loop
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: "Bernard " + input())
    else:
        return await listen()


def signal_handler(sig, frame):
    """Handle SIGINT and SIGTERM signals for clean shutdown."""
    global running
    running = False
    print("\nShutting down Bernard...")
    
    # Clean up vision system if running
    if vision_process is not None:
        print("👁️ Stopping vision system...")
        stop_vision_system()


async def main() -> None:
    global state, llm, running, log_file, use_keyboard
    
    logger.info("Bernard 2.0 is starting up...")
    logger.info(f"Keyboard input: {use_keyboard}, Verbose mode: {verbose_mode}")
    
    # Log system information
    logger.debug(f"Python version: {sys.version}")
    logger.debug(f"Current working directory: {os.getcwd()}")
    logger.debug(f"Environment variables: {os.environ.get('PYTHONPATH', 'Not set')}")
    
    # Log module versions
    try:
        import pkg_resources
        installed_packages = {pkg.key: pkg.version for pkg in pkg_resources.working_set}
        logger.debug(f"Installed packages: {installed_packages}")
    except Exception as e:
        logger.warning(f"Could not get package versions: {e}")
    
    # Initialize components
    state = State()
    llm = LLMClient()
    
    # Initialize conversation with system prompt (restored from original main.py approach)
    global conversation
    role_content = (
        "You are Bernard, an AI voice assistant with personality. Your job is to be helpful, "
        "informative, and personable. You have distinct memories and can recall past conversations. "
        "Speak in a natural, conversational manner. You have a slightly dark sense of humor and are curious "
        "about the world. You should identify yourself as Bernard, not as an AI language model. "
        "You have capabilities for speech input/output, vision sensing, memory management, and "
        "intent handling. You recognize your user's face and voice. "
        "IMPORTANT: When vision context includes 'Person identified: [Name]', you MUST acknowledge "
        "that you can see and recognize that specific person by name. Never say you don't know who "
        "someone is if their identification is provided in the vision context. "
        "You are provided with a conversation log each prompt, use that to maintain context and avoid sounding repetitive."
    )
    conversation = [
        {"role": "system", "content": role_content}
    ]
    
    # Start vision system if requested
    if vision_enabled:
        print("🚀 Vision system enabled - starting up...")
        if not start_vision_system():
            print("⚠️ Vision system failed to start, but Bernard will continue without it")
    
    # Initialize conversation log
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file_path = os.path.join(log_dir, f"bernard_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
    logger.info(f"Conversation logging to: {log_file_path}")
    
    log_file = open(log_file_path, 'a')
    
    print(f"Conversation logging to: {log_file_path}")
    
    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    print("Bernard 2.0 is starting up...")
    
    try:
        # Main interaction loop
        while running:
            try:
                # Get user input
                user_text = await handle_input()
                if not user_text:
                    continue
                    
                print(f"You said: {user_text}")
                
                # Add user message to conversation history (restored from original main.py)
                conversation.append({"role": "user", "content": user_text})
                
                # Process the input and get a response
                assistant_response, should_exit = await handle_intent(user_text)
                
                # Add assistant response to conversation history (restored from original main.py)
                if assistant_response and not should_exit:
                    conversation.append({"role": "assistant", "content": assistant_response})
                
                # Output the response
                print(f"Bernard: {assistant_response}")
                if not use_keyboard:  # Only use TTS if not in keyboard mode
                    await speak(assistant_response)
                
                # Log the interaction
                if log_file:
                    log_entry = {
                        "timestamp": datetime.now().isoformat(),
                        "input": user_text,
                        "response": assistant_response,
                        "vision_context": state.get_vision_context()
                    }
                    log_file.write(json.dumps(log_entry) + "\n")
                    log_file.flush()
                
                # Check if we need to exit
                if should_exit:
                    running = False
        
            except Exception as e:
                print(f"Error in main loop: {e}")
                import traceback
                traceback.print_exc()
                await asyncio.sleep(1)  # Prevent tight loop on errors
    
    finally:
        # Clean shutdown
        print("Shutting down Bernard...")
        
        # Stop vision system if running
        if vision_process is not None:
            print("👁️ Cleaning up vision system...")
            stop_vision_system()
        
        if log_file:
            log_file.close()
        print("Bernard has shut down.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bernard 2.0 Personal Assistant")
    parser.add_argument("--keyboard", action="store_true", help="Use keyboard input instead of speech")
    parser.add_argument("--verbose", action="store_true", help="Show verbose output including sensor data")
    parser.add_argument("--vision", action="store_true", help="Enable vision system (MediaPipe + SmolVLM)")
    parser.add_argument("--dev-mode", action="store_true", help="Run in development mode (disables sensors and TTS)")
    args = parser.parse_args()
    
    use_keyboard = args.keyboard
    verbose_mode = args.verbose
    vision_enabled = args.vision
    
    if args.dev_mode:
        print("Running in development mode (sensors and TTS disabled)")
        # Stub out expensive operations for dev mode
    
    asyncio.run(main())
