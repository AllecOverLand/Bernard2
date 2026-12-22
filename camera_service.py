"""Camera Service - Phase 2 Implementation

Provides unified async camera access for all vision modules.
Eliminates cv2.VideoCapture contention by using a single producer
with zero-copy fan-out to multiple consumers.

Features:
- Async singleton pattern
- Frame grabber task with pub/sub queuing
- Error handling with reconnect logic
- Performance monitoring
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import AsyncIterator, Optional, Tuple, Dict, Any
import numpy as np
import cv2
from collections import deque
from threading import Lock

logger = logging.getLogger(__name__)

class CameraUnavailableError(Exception):
    """Raised when camera cannot be accessed or has failed."""
    pass

class CameraService:
    """Async camera service providing unified webcam access."""
    
    _instance: Optional["CameraService"] = None
    _instance_lock = asyncio.Lock()
    
    def __init__(self):
        """Private constructor - use CameraService.instance() instead."""
        self._capture: Optional[cv2.VideoCapture] = None
        self._frame_grabber_task: Optional[asyncio.Task] = None
        self._current_frame: Optional[np.ndarray] = None
        self._current_timestamp: float = 0.0
        self._frame_lock = asyncio.Lock()
        self._subscribers: Dict[str, asyncio.Queue] = {}
        self._subscriber_counter = 0
        self._running = False
        
        # Performance metrics
        self.frames_total = 0
        self.frames_dropped = 0
        self._consecutive_failures = 0
        self._last_success_time = time.time()
        
        # Configuration
        self._webcam_index = 0
        self._target_fps = 30
        self._reconnect_delay = 1.0  # seconds
        self._max_failures = 5
        self._offline_timeout = 30.0  # seconds
    
    @classmethod
    async def instance(cls) -> "CameraService":
        """Get singleton CameraService instance."""
        if cls._instance is None:
            async with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
                    await cls._instance._initialize()
        return cls._instance
    
    async def _initialize(self) -> None:
        """Initialize camera and start frame grabber task."""
        logger.info("Initializing CameraService...")
        
        try:
            # Try to open camera
            self._capture = cv2.VideoCapture(self._webcam_index)
            if not self._capture.isOpened():
                raise CameraUnavailableError(f"Cannot open camera {self._webcam_index}")
            
            # Configure camera
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self._capture.set(cv2.CAP_PROP_FPS, self._target_fps)
            
            # Start frame grabber
            self._running = True
            self._frame_grabber_task = asyncio.create_task(self._frame_grabber_loop())
            
            logger.info("CameraService initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize camera: {e}")
            await self._cleanup()
            raise CameraUnavailableError(f"Camera initialization failed: {e}")
    
    async def _frame_grabber_loop(self) -> None:
        """Main frame grabbing loop running in background task."""
        logger.debug("Frame grabber loop starting...")
        
        frame_interval = 1.0 / self._target_fps
        
        while self._running:
            try:
                start_time = time.time()
                
                if self._capture is None or not self._capture.isOpened():
                    await self._handle_camera_failure()
                    continue
                
                # Grab frame
                ret, frame = self._capture.read()
                
                if not ret or frame is None:
                    self._consecutive_failures += 1
                    logger.warning(f"Failed to read frame (consecutive failures: {self._consecutive_failures})")
                    
                    if self._consecutive_failures >= self._max_failures:
                        await self._handle_camera_failure()
                        continue
                    
                    # Short delay before retry
                    await asyncio.sleep(0.1)
                    continue
                
                # Success - reset failure counter
                self._consecutive_failures = 0
                self._last_success_time = time.time()
                
                # Update current frame (no copy for performance)
                timestamp = time.time()
                async with self._frame_lock:
                    self._current_frame = frame  # Direct reference, no copy
                    self._current_timestamp = timestamp
                    self.frames_total += 1
                
                # Distribute to subscribers
                await self._distribute_frame(frame, timestamp)
                
                # Maintain target FPS
                elapsed = time.time() - start_time
                sleep_time = max(0, frame_interval - elapsed)
                if sleep_time > 0:
                    await asyncio.sleep(sleep_time)
                    
            except Exception as e:
                logger.error(f"Error in frame grabber loop: {e}")
                self._consecutive_failures += 1
                await asyncio.sleep(0.1)
        
        logger.debug("Frame grabber loop stopped")
    
    async def _handle_camera_failure(self) -> None:
        """Handle camera failure and attempt reconnection."""
        logger.warning("Handling camera failure...")
        
        # Check if we've been offline too long
        if time.time() - self._last_success_time > self._offline_timeout:
            logger.error("Camera offline timeout exceeded")
            # Continue trying but mark as offline
        
        # Cleanup existing capture
        if self._capture:
            self._capture.release()
            self._capture = None
        
        # Wait before attempting reconnect
        await asyncio.sleep(self._reconnect_delay)
        
        # Attempt to reconnect
        try:
            self._capture = cv2.VideoCapture(self._webcam_index)
            if self._capture.isOpened():
                logger.info("Camera reconnected successfully")
                self._consecutive_failures = 0
                self._last_success_time = time.time()
            else:
                logger.warning("Camera reconnection failed")
        except Exception as e:
            logger.error(f"Camera reconnection error: {e}")
    
    async def _distribute_frame(self, frame: np.ndarray, timestamp: float) -> None:
        """Distribute frame to all subscribers with minimal copying."""
        if not self._subscribers:
            return
        
        # Only copy once for all subscribers (shared frame)
        frame_copy = frame.copy()
        frame_data = (frame_copy, timestamp)
        
        # Send to all subscriber queues (non-blocking)
        for subscriber_id, queue in list(self._subscribers.items()):
            try:
                if queue.full():
                    # Drop oldest frame if queue is full
                    try:
                        queue.get_nowait()
                        self.frames_dropped += 1
                    except asyncio.QueueEmpty:
                        pass
                
                queue.put_nowait(frame_data)
                
            except Exception as e:
                logger.warning(f"Failed to distribute frame to subscriber {subscriber_id}: {e}")
    
    async def get_frame(self) -> Tuple[np.ndarray, float]:
        """
        Get the latest frame from camera with optimized performance.
        
        Returns:
            tuple: (BGR frame as numpy array, unix timestamp)
            
        Raises:
            CameraUnavailableError: If camera is not available
        """
        if not self._running:
            raise CameraUnavailableError("Camera service not running")
        
        # Quick check without lock first
        if self._current_frame is None:
            # Wait briefly for first frame (reduced timeout)
            for _ in range(5):  # Wait up to 0.5 seconds
                await asyncio.sleep(0.1)
                if self._current_frame is not None:
                    break
            else:
                raise CameraUnavailableError("No frames available")
        
        # Fast frame access with minimal lock time
        async with self._frame_lock:
            if self._current_frame is None:
                raise CameraUnavailableError("No frames available")
            return self._current_frame.copy(), self._current_timestamp
    
    def subscribe(self) -> AsyncIterator[Tuple[np.ndarray, float]]:
        """
        Subscribe to camera frames.
        
        Returns:
            AsyncIterator yielding (frame, timestamp) tuples
        """
        return self._FrameSubscription(self)
    
    def _create_subscription(self) -> Tuple[str, asyncio.Queue]:
        """Create a new subscription queue."""
        subscriber_id = f"sub_{self._subscriber_counter}"
        self._subscriber_counter += 1
        queue = asyncio.Queue(maxsize=1)  # Back-pressure: only keep latest frame
        self._subscribers[subscriber_id] = queue
        logger.debug(f"Created subscription: {subscriber_id}")
        return subscriber_id, queue
    
    def _remove_subscription(self, subscriber_id: str) -> None:
        """Remove a subscription."""
        if subscriber_id in self._subscribers:
            del self._subscribers[subscriber_id]
            logger.debug(f"Removed subscription: {subscriber_id}")
    
    async def shutdown(self) -> None:
        """Shutdown camera service and cleanup resources."""
        logger.info("Shutting down CameraService...")
        
        self._running = False
        
        # Cancel frame grabber task
        if self._frame_grabber_task:
            self._frame_grabber_task.cancel()
            try:
                await self._frame_grabber_task
            except asyncio.CancelledError:
                pass
        
        await self._cleanup()
        logger.info("CameraService shutdown complete")
    
    async def _cleanup(self) -> None:
        """Cleanup camera resources."""
        if self._capture:
            self._capture.release()
            self._capture = None
        
        # Clear subscribers
        self._subscribers.clear()
        
        # Reset state
        self._current_frame = None
        self._current_timestamp = 0.0
    
    class _FrameSubscription:
        """Async iterator for frame subscription."""
        
        def __init__(self, service: "CameraService"):
            self._service = service
            self._subscriber_id: Optional[str] = None
            self._queue: Optional[asyncio.Queue] = None
        
        def __aiter__(self) -> AsyncIterator[Tuple[np.ndarray, float]]:
            return self
        
        async def __anext__(self) -> Tuple[np.ndarray, float]:
            if self._queue is None:
                # First call - create subscription
                self._subscriber_id, self._queue = self._service._create_subscription()
            
            try:
                # Wait for next frame
                frame_data = await self._queue.get()
                return frame_data
            except Exception as e:
                # Cleanup on error
                if self._subscriber_id:
                    self._service._remove_subscription(self._subscriber_id)
                raise StopAsyncIteration from e
        
        def __del__(self):
            """Cleanup subscription when iterator is garbage collected."""
            if self._subscriber_id:
                self._service._remove_subscription(self._subscriber_id)

# Convenience function for easy access
async def get_camera() -> CameraService:
    """Get the camera service instance."""
    return await CameraService.instance()
