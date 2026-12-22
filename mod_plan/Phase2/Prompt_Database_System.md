# Phase 2 Enhancement - Prompt Database System

## Overview
Create a centralized database for storing, versioning, and managing all of Bernard's prompts to enable dynamic prompt evolution and self-improvement capabilities.

## Current State
- Prompts are **hardcoded** in various Python files
- System prompt scattered across multiple modules
- No versioning or experimentation capability
- Character definition embedded in static strings

## Vision: Dynamic Prompt Management
Bernard should eventually be able to:
- **Store and retrieve** specialized prompts for different contexts
- **Version and A/B test** prompt variations
- **Self-improve** by analyzing prompt effectiveness
- **Maintain character consistency** across all interactions

## Database Schema

### Core Tables
```sql
-- Main prompt storage
CREATE TABLE prompts (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,           -- 'system_base', 'vision_analysis', 'intent_classification'
    category TEXT NOT NULL,              -- 'system', 'tool', 'vision', 'character'
    version INTEGER DEFAULT 1,
    content TEXT NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    modified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    performance_score REAL DEFAULT 0.0,  -- Success rate tracking
    usage_count INTEGER DEFAULT 0
);

-- Prompt templates with variables
CREATE TABLE prompt_templates (
    id INTEGER PRIMARY KEY,
    prompt_id INTEGER REFERENCES prompts(id),
    template TEXT NOT NULL,              -- "You are {character_name}, {context_data}..."
    variables TEXT NOT NULL              -- JSON: ["character_name", "context_data"]
);

-- A/B testing results
CREATE TABLE prompt_experiments (
    id INTEGER PRIMARY KEY,
    prompt_a_id INTEGER REFERENCES prompts(id),
    prompt_b_id INTEGER REFERENCES prompts(id),
    test_start TIMESTAMP,
    test_end TIMESTAMP,
    a_success_rate REAL,
    b_success_rate REAL,
    winner_id INTEGER REFERENCES prompts(id)
);
```

## Core Prompt Categories

### 1. System Prompts
- **Base Identity**: Core Bernard personality and capabilities
- **Context Injection**: How to integrate memory, vision, sensor data
- **Response Style**: Tone, verbosity, character consistency

### 2. Tool-Specific Prompts  
- **Intent Classification**: How to categorize user requests
- **Vision Analysis**: How to interpret visual data coherently
- **Memory Retrieval**: How to surface relevant past information
- **Tool Routing**: How to select appropriate actions

### 3. Character Development
- **Personality Traits**: Stored as prompt fragments
- **Speaking Style**: Voice patterns and mannerisms
- **Knowledge Base**: What Bernard "knows" about himself
- **Emotional State**: How mood affects responses

## Implementation Phases

### Phase 2A: Basic Database
```python
class PromptManager:
    async def get_prompt(self, name: str, **variables) -> str:
        """Retrieve and populate prompt template"""
        
    async def store_prompt(self, name: str, content: str, category: str):
        """Store new prompt version"""
        
    async def activate_prompt(self, name: str, version: int):
        """Switch to specific prompt version"""
```

### Phase 2B: Template System
```python
# Example usage:
character_prompt = await prompt_manager.get_prompt(
    "character_base",
    name="Bernard",
    mood=state.mood,
    energy_level=state.energy
)

vision_prompt = await prompt_manager.get_prompt(
    "vision_analysis", 
    mediapipe_data=mp_data,
    smolvlm_observations=recent_observations,
    snapshot_context="This is what I see right now"
)
```

### Phase 2C: Performance Tracking
- Track prompt success rates by context
- Identify which prompts lead to better user satisfaction
- Automatic prompt optimization suggestions

## Character Development Integration

### Character Profile Storage
```sql
CREATE TABLE character_traits (
    id INTEGER PRIMARY KEY,
    trait_name TEXT NOT NULL,            -- 'humor_style', 'curiosity_level', 'formality'
    trait_value TEXT NOT NULL,           -- 'slightly_dark', 'high', 'casual'
    strength REAL DEFAULT 1.0,           -- How strongly this trait influences responses
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Dynamic Character Prompt
```python
# Auto-generated from character_traits table:
character_context = """
You are Bernard. Your personality traits:
- Humor: slightly dark and witty
- Curiosity: high - you ask follow-up questions
- Formality: casual but respectful
- Memory: you remember past conversations and reference them naturally
- Awareness: you can see faces, gestures, and your environment
"""
```

## Self-Improvement Integration
- Bernard analyzes conversation success rates
- Identifies patterns in failed interactions
- Suggests prompt modifications
- Eventually: auto-experiments with prompt variations

## Migration Strategy
1. **Extract existing prompts** from codebase into database
2. **Replace hardcoded prompts** with `prompt_manager.get_prompt()` calls
3. **Add character trait system** for personality consistency
4. **Implement A/B testing** for prompt optimization
5. **Enable self-modification** capabilities

## Benefits
- **Consistent character** across all interactions
- **Easy prompt experimentation** without code changes
- **Performance tracking** and optimization
- **Foundation for self-improvement** capabilities
- **Centralized personality management**

## Security Considerations
- Prompt injection attack prevention
- Version control and rollback capabilities
- Audit trail for all prompt modifications
- Safeguards against self-modification going wrong

This system transforms Bernard from having **static personality** to **evolving character** that can improve and adapt while maintaining core identity consistency.
