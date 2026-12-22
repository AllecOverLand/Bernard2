# Phase 2 Enhancement - Vision API Integration

## Overview
Enhance Bernard's vision capabilities by integrating OpenAI's ChatGPT image recognition with existing MediaPipe and SmolVLM data for superior scene understanding and reasoning.

## Current Vision System
* **MediaPipe**: Face identification, pose detection, hand gesture recognition
* **SmolVLM**: General scene description (sometimes inaccurate, struggles with text)
* **Database**: Stores timestamped vision data from both sources

## Problem Statement
SmolVLM provides useful context but has limitations:
- Misidentifies objects (calls arcade cabinet a "kiosk", "TV", or "monitor")
- Poor text recognition capabilities
- Inconsistent object classification over time

OpenAI's GPT-4 Vision excels at:
- Accurate object identification
- Text reading and OCR
- Detailed scene understanding
- Contextual reasoning

## Proposed Enhancement

### Flow for Vision Intents
1. **Intent Detection**: User asks vision-related question
2. **Snapshot Capture**: Take current camera frame
3. **Data Retrieval**: Pull recent MediaPipe + SmolVLM data from database
4. **API Call**: Send combined data to GPT-4 Vision with structured prompt

### Bernard's Vision Analysis Prompt
```
You are Bernard. You can see through your camera system, which provides you with multiple types of visual information:

1. MEDIAPIPE DATA: Your facial recognition, pose detection, and hand gesture analysis (highly reliable)
2. REAL-TIME OBSERVATIONS: Your continuous scene analysis from the last 20 seconds:
   {live_smolvlm_data}
3. CURRENT SNAPSHOT: What you see right now at this exact moment

Your real-time observations show some variations - this is normal as you continuously analyze the scene. The snapshot represents one clear moment from these observations. If there are discrepancies between your ongoing observations and the snapshot, trust what you see in the snapshot as it's your clearest current view.

Describe what you see naturally, as Bernard. Don't reference data sources or diagnostics as such, those bits are there for you to craft the response - just tell what you observe.
```

### Expected Bernard Response
```
I can see a Mortal Kombat II arcade cabinet right in front of me. My ongoing observations over the past few moments were picking up different aspects of it - the display screen, the cabinet structure, the game title - which is why I was describing it as various things like a kiosk or monitor. But looking clearly now, it's definitely a classic stand-up arcade machine.
```

## Implementation Tasks

### 1. Snapshot Capture Module
```python
class VisionSnapshotService:
    async def capture_current_frame(self) -> bytes:
        """Capture current camera frame as image bytes"""
        
    async def prepare_vision_context(self) -> dict:
        """Combine MediaPipe + SmolVLM + snapshot data"""
```

### 2. Enhanced Intent Router Integration
- Detect vision-specific intents (`"what do you see"`, `"describe this"`, etc.)
- Trigger snapshot capture for vision intents
- Route to enhanced vision handler

### 3. Vision Context Assembly
```python
async def build_vision_prompt(
    mediapipe_data: list,
    smolvlm_data: list, 
    snapshot_bytes: bytes
) -> dict:
    """Build structured prompt with all vision sources"""
```

### 4. Memory Integration
- Store GPT vision insights alongside existing data
- Create cross-references between SmolVLM and GPT identifications
- Build object consistency mapping over time

## User Experience Benefits

### Before (Current)
- User: "What's behind me?"
- Bernard: "SmolVLM says there's a kiosk... or maybe a TV... not sure"
- **Inconsistent, unreliable responses**

### After (Enhanced)
- User: "What's behind me?"  
- Bernard: "I can see a Mortal Kombat II arcade cabinet behind you. My previous observations of a 'kiosk' or 'TV' were referring to this same arcade machine."
- **Accurate, confident, contextually aware responses**

## Technical Considerations

### API Costs
- GPT-4 Vision calls only triggered by vision intents
- Batch multiple vision questions to reduce API calls
- Cache recent snapshot analysis (5-10 minutes)

### Performance
- Async snapshot capture (~100ms)
- Vision API call (~1-2s)
- Total latency: ~2s for vision intents (acceptable for complex analysis)

### Error Handling
- Fallback to SmolVLM-only if API fails
- Graceful degradation for camera access issues
- Retry logic for temporary API failures

## Acceptance Criteria
- [ ] Vision intents trigger automatic snapshot capture
- [ ] Combined data sent to GPT-4 Vision with structured prompt
- [ ] GPT responses stored and cross-referenced with existing vision data
- [ ] Object identification accuracy >95% vs SmolVLM's ~70%
- [ ] Text recognition capability added (signs, screens, documents)
- [ ] Consistent object tracking across multiple observations
- [ ] API costs kept reasonable through intelligent caching

## Future Extensions
- Real-time object tracking using snapshot comparisons
- Facial expression analysis via GPT-4 Vision
- Document/text reading capabilities
- Scene change detection and alerts
