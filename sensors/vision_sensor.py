"""Vision sensor using CameraService for unified camera access.

This sensor subscribes to CameraService and publishes vision-related data
to the sensor stream for use by the main Bernard system.

Phase 2: Integrated with CameraService to eliminate camera contention.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, Any, Callable, Awaitable

from camera_service import CameraService, CameraUnavailableError

logger = logging.getLogger(__name__)

class Sensor:
    """Vision sensor that subscribes to CameraService frames."""
    
    def __init__(self):
        self.name = "vision"
        self._running = False
        self._camera = None
        
    async def run(self, pub: Callable[[str, Dict[str, Any]], Awaitable[None]]) -> None:
        """
        Run the vision sensor.
        
        Args:
            pub: Async callable to publish sensor data: pub(source, data)
        """
        logger.info("Starting vision sensor...")
        self._running = True
        
        try:
            # Initialize camera service
            self._camera = await CameraService.instance()
            logger.info("Vision sensor connected to CameraService")
            
            # Subscribe to camera frames
            async for frame, timestamp in self._camera.subscribe():
                if not self._running:
                    break
                    
                # Process frame and publish vision data
                vision_data = await self._process_frame(frame, timestamp)
                if vision_data:
                    await pub("vision", vision_data)
                    
        except CameraUnavailableError as e:
            logger.error(f"Camera unavailable for vision sensor: {e}")
            # Publish camera unavailable status
            await pub("vision", {
                "status": "camera_unavailable",
                "error": str(e),
                "timestamp": time.time()
            })
            
        except asyncio.CancelledError:
            logger.info("Vision sensor cancelled")
            
        except Exception as e:
            logger.error(f"Vision sensor error: {e}")
            
        finally:
            self._running = False
            logger.info("Vision sensor stopped")
    
    async def _process_frame(self, frame, timestamp: float) -> Dict[str, Any]:
        """
        Process a camera frame and extract vision data.
        
        Args:
            frame: BGR camera frame
            timestamp: Frame timestamp
            
        Returns:
            Dict containing vision sensor data
        """
        try:
            # Basic frame information
            height, width = frame.shape[:2]
            
            # For now, just publish basic frame metadata
            # In future versions, this could include:
            # - Face detection results
            # - Object detection
            # - Scene analysis
            # - Motion detection
            
            return {
                "timestamp": timestamp,
                "frame_size": {"width": width, "height": height},
                "status": "active",
                "fps_estimate": getattr(self._camera, 'frames_total', 0) / max(1, time.time() - timestamp + 1)
            }
            
        except Exception as e:
            logger.error(f"Error processing vision frame: {e}")
            return {
                "timestamp": timestamp,
                "status": "error",
                "error": str(e)
            }
    
    def stop(self):
        """Stop the vision sensor."""
        self._running = False
        logger.info("Vision sensor stop requested")
