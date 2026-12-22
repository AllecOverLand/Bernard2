#!/usr/bin/env python3
"""
Combined Vision Launcher - Runs MediaPipe and SmolVLM in parallel within same process
This allows both modules to share the CameraService singleton properly.
"""

import asyncio
import argparse
import signal
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from camera_service import CameraService, CameraUnavailableError
from senses.vision.mp_vision_module import VisionTracker
from senses.vision.vision_module import (
    start_llama_server, stop_llama_server, get_vision_description,
    capture_image_and_encode, write_to_stream, DEFAULT_INSTRUCTION,
    CAPTURE_INTERVAL_SECONDS, llama_server_process
)
import cv2
import time
import logging

logger = logging.getLogger(__name__)

class CombinedVisionSystem:
    """Runs MediaPipe and SmolVLM vision modules in parallel within same process."""
    
    def __init__(self, recognition_interval=2.0, confidence_threshold=0.7, 
                 show_mediapipe=True, enable_smolvlm=True):
        self.recognition_interval = recognition_interval
        self.confidence_threshold = confidence_threshold
        self.show_mediapipe = show_mediapipe
        self.enable_smolvlm = enable_smolvlm
        
        # Initialize vision tracker for MediaPipe
        self.vision_tracker = VisionTracker(
            recognition_interval=recognition_interval,
            confidence_threshold=confidence_threshold
        ) if show_mediapipe else None
        
        self.camera = None
        self.running = False
        
    async def initialize_camera(self):
        """Initialize camera service."""
        try:
            self.camera = await CameraService.instance()
            print("🎥 Camera service initialized successfully")
            return True
        except CameraUnavailableError as e:
            print(f"❌ Error: Could not initialize camera service: {e}")
            return False
    
    async def initialize_smolvlm(self):
        """Initialize SmolVLM server if enabled."""
        if not self.enable_smolvlm:
            return True
            
        print("🧠 Starting SmolVLM (LLaMA server)...")
        if start_llama_server():
            print("✅ SmolVLM initialized successfully")
            return True
        else:
            print("❌ Failed to start SmolVLM server")
            return False
    
    async def mediapipe_task(self):
        """MediaPipe face tracking task."""
        if not self.show_mediapipe:
            return
            
        print("👁️ Starting MediaPipe Face Tracker...")
        try:
            async for frame, timestamp in self.camera.subscribe():
                if not self.running:
                    break
                    
                # Process frame with face tracker
                output_frame = self.vision_tracker.process_frame(frame)
                
                # Display instructions
                cv2.putText(output_frame, "Press 'Q' to quit | MediaPipe + SmolVLM", 
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                
                # Display the frame
                cv2.imshow("Combined Vision System - MediaPipe", output_frame)
                
                # Exit on 'q' press
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    self.running = False
                    break
                    
        except Exception as e:
            logger.error(f"MediaPipe error: {e}")
        finally:
            cv2.destroyAllWindows()
    
    async def smolvlm_task(self):
        """SmolVLM vision analysis task."""
        if not self.enable_smolvlm:
            return
            
        print("🧠 Starting SmolVLM Vision Analysis...")
        last_analysis_time = 0
        
        try:
            async for frame, timestamp in self.camera.subscribe():
                if not self.running:
                    break
                
                # Only analyze at specified intervals
                current_time = time.time()
                if current_time - last_analysis_time < CAPTURE_INTERVAL_SECONDS:
                    continue
                    
                last_analysis_time = current_time
                
                try:
                    # Process frame for vision analysis (non-blocking)
                    image_base64 = capture_image_and_encode(frame)
                    if image_base64:
                        #print(f"📸 SmolVLM analyzing image at {time.strftime('%Y-%m-%d %H:%M:%S')}")
                        # Run analysis in background task to avoid blocking MediaPipe
                        asyncio.create_task(self._analyze_image_async(image_base64, DEFAULT_INSTRUCTION))
                    else:
                        print("⚠️ SmolVLM: Failed to capture/encode image")
                        
                except Exception as e:
                    logger.error(f"SmolVLM analysis error: {e}")
                    
        except Exception as e:
            logger.error(f"SmolVLM error: {e}")
    
    async def _analyze_image_async(self, image_base64: str, instruction: str):
        """Analyze image in background without blocking MediaPipe."""
        try:
            # Run blocking vision analysis in thread pool to avoid blocking event loop
            loop = asyncio.get_event_loop()
            description = await loop.run_in_executor(
                None, get_vision_description, image_base64, instruction
            )
            
            if description:
                # Vision analysis logged to database silently
                # Log to database (also run in executor to avoid blocking)
                await loop.run_in_executor(
                    None, write_to_stream, 'vision', 
                    {'description': description, 'instruction': instruction}
                )
                # Vision data logged to database silently
            else:
                print("⚠️ SmolVLM: Failed to get description")
                
        except Exception as e:
            logger.error(f"Background SmolVLM analysis error: {e}")
    
    async def run(self):
        """Main execution loop."""
        print("🚀 Starting Combined Vision System...")
        print("   MediaPipe:", "✅ Enabled" if self.show_mediapipe else "❌ Disabled")
        print("   SmolVLM:", "✅ Enabled" if self.enable_smolvlm else "❌ Disabled")
        
        # Initialize camera
        if not await self.initialize_camera():
            return
        
        # Initialize SmolVLM if enabled
        if not await self.initialize_smolvlm():
            return
        
        self.running = True
        
        # Create tasks for both vision modules
        tasks = []
        
        if self.show_mediapipe:
            tasks.append(asyncio.create_task(self.mediapipe_task()))
            
        if self.enable_smolvlm:
            tasks.append(asyncio.create_task(self.smolvlm_task()))
        
        if not tasks:
            print("❌ No vision modules enabled!")
            return
        
        try:
            # Run both tasks in parallel
            await asyncio.gather(*tasks)
        except KeyboardInterrupt:
            print("\n🛑 Stopping Combined Vision System...")
        finally:
            self.running = False
            
            # Clean up
            if self.enable_smolvlm:
                stop_llama_server()
            
            # Cancel any remaining tasks
            for task in tasks:
                if not task.done():
                    task.cancel()

async def main():
    """Main function."""
    parser = argparse.ArgumentParser(description="Combined Vision System - MediaPipe + SmolVLM")
    parser.add_argument('--no-mediapipe', action='store_true', 
                       help='Disable MediaPipe face tracking')
    parser.add_argument('--no-smolvlm', action='store_true',
                       help='Disable SmolVLM vision analysis')
    parser.add_argument('--interval', type=float, default=2.0,
                       help='MediaPipe recognition interval in seconds (default: 2.0)')
    parser.add_argument('--threshold', type=float, default=0.7,
                       help='MediaPipe confidence threshold (default: 0.7)')
    
    args = parser.parse_args()
    
    # Create combined vision system
    vision_system = CombinedVisionSystem(
        recognition_interval=args.interval,
        confidence_threshold=args.threshold,
        show_mediapipe=not args.no_mediapipe,
        enable_smolvlm=not args.no_smolvlm
    )
    
    # Set up signal handlers for graceful shutdown
    def signal_handler(signum, frame):
        print("\n🛑 Received shutdown signal...")
        vision_system.running = False
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Run the combined system
    await vision_system.run()

if __name__ == "__main__":
    asyncio.run(main())
