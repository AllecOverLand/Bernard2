"""
Grounded Recall Output Guardrails for Bernard
Validates LLM responses to prevent hallucination in recall mode.
"""

import re
from typing import List, Tuple, Optional


class RecallGuardrails:
    """Output validation system to prevent hallucination in recall responses."""
    
    # Phrases that indicate hallucination/speculation
    HALLUCINATION_INDICATORS = [
        "i think", "i believe", "probably", "maybe", "perhaps", "likely",
        "it seems", "appears to be", "might be", "could be", "should be",
        "i imagine", "i assume", "presumably", "supposedly", "allegedly",
        "based on my knowledge", "from what i understand", "as far as i know",
        "generally speaking", "typically", "usually", "in my experience"
    ]
    
    # Phrases that reference internal systems (breaking character)
    SYSTEM_REFERENCES = [
        "the user", "my database", "my memory system", "my training",
        "according to my data", "my programming", "the system", "my files",
        "my knowledge base", "the database", "my records", "my logs"
    ]
    
    # Acceptable recall phrases that Bernard should use
    ACCEPTABLE_RECALL_PHRASES = [
        "i recall", "i remember", "i don't recall", "i don't remember",
        "from what i remember", "as i recall", "i have no memory of",
        "i cannot recall", "my memory of", "in my memory"
    ]
    
    @staticmethod
    def validate_recall_response(response: str, retrieved_memories: List[str]) -> Tuple[bool, Optional[str]]:
        """
        Validate that a recall response is grounded in retrieved memories.
        
        Args:
            response: The LLM's response to validate
            retrieved_memories: The memories that were provided as context
            
        Returns:
            Tuple of (is_valid, reason_if_invalid)
        """
        response_lower = response.lower()
        
        # Check for hallucination indicators
        for indicator in RecallGuardrails.HALLUCINATION_INDICATORS:
            if indicator in response_lower:
                return False, f"Contains speculative language: '{indicator}'"
        
        # Check for system references (breaking character)
        for reference in RecallGuardrails.SYSTEM_REFERENCES:
            if reference in response_lower:
                return False, f"References internal systems: '{reference}'"
        
        # If no memories were provided, ensure response indicates lack of recall
        if not retrieved_memories:
            if not any(phrase in response_lower for phrase in [
                "don't recall", "don't remember", "no memory", "cannot recall"
            ]):
                return False, "Should indicate lack of memory when no memories retrieved"
        
        # Check if response contains information not in retrieved memories
        # This is a basic check - could be enhanced with semantic similarity
        else:
            if not RecallGuardrails._content_grounded_in_memories(response, retrieved_memories):
                return False, "Response contains information not found in retrieved memories"
        
        return True, None
    
    @staticmethod
    def _content_grounded_in_memories(response: str, memories: List[str]) -> bool:
        """
        Enhanced check if response content is grounded in retrieved memories.
        Uses fuzzy matching and phrase detection for better accuracy.
        """
        if not memories:
            return False
            
        # Combine all memories into searchable text
        memory_text = ' '.join(memories).lower()
        response_lower = response.lower()
        
        # Extract key phrases and entities from response
        # Look for specific mentions that should be in memories
        key_phrases = []
        
        # Game titles and franchises
        if 'final fantasy' in response_lower or 'ff' in response_lower:
            key_phrases.extend(['final fantasy', 'ff'])
            # Extract specific FF games (VI, 6, etc.)
            ff_matches = re.findall(r'final fantasy (?:vi|6|six|iv|4|four|vii|7|seven)', response_lower)
            key_phrases.extend(ff_matches)
            
        # Character names, places, concepts
        # Look for capitalized words that might be proper nouns
        proper_nouns = re.findall(r'\b[A-Z][a-z]+\b', response)
        key_phrases.extend([noun.lower() for noun in proper_nouns if len(noun) > 2])
        
        # If no key phrases found, be more lenient (might be general conversation)
        if not key_phrases:
            # Just check for basic word overlap with lower threshold
            response_words = set(re.findall(r'\w+', response_lower))
            memory_words = set(re.findall(r'\w+', memory_text))
            
            content_words = response_words - {
                'i', 'me', 'my', 'we', 'us', 'our', 'the', 'a', 'an', 'and', 'or', 'but', 
                'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'as', 'is', 
                'was', 'are', 'were', 'be', 'been', 'have', 'has', 'had', 'do', 'does', 
                'did', 'will', 'would', 'could', 'should', 'may', 'might', 'can', 'that',
                'this', 'been', 'get', 'got', 'say', 'said', 'know', 'think', 'see',
                'look', 'come', 'go', 'want', 'like', 'just', 'now', 'time', 'way'
            }
            
            if not content_words:
                return True  # Generic response, probably safe
                
            overlap = len(content_words & memory_words) / len(content_words)
            return overlap > 0.3  # More lenient threshold for general content
        
        # For responses with key phrases, check if they appear in memories
        found_phrases = 0
        for phrase in key_phrases:
            if phrase in memory_text or any(word in memory_text for word in phrase.split()):
                found_phrases += 1
                
        # If most key phrases are found, consider it grounded
        return found_phrases / len(key_phrases) > 0.5
    
    @staticmethod
    def sanitize_response(response: str, retrieved_memories: List[str]) -> str:
        """
        Attempt to sanitize a response by removing problematic phrases.
        Returns sanitized response or a safe fallback.
        """
        sanitized = response
        
        # Remove hallucination indicators
        for indicator in RecallGuardrails.HALLUCINATION_INDICATORS:
            sanitized = re.sub(rf'\b{re.escape(indicator)}\b', '', sanitized, flags=re.IGNORECASE)
        
        # Replace system references with acceptable alternatives
        replacements = {
            "the user": "you",
            "my database": "my memory",
            "my memory system": "my memory",
            "according to my data": "as I recall",
            "my programming": "my nature",
            "my knowledge base": "my memory"
        }
        
        for old_phrase, new_phrase in replacements.items():
            sanitized = re.sub(rf'\b{re.escape(old_phrase)}\b', new_phrase, sanitized, flags=re.IGNORECASE)
        
        # Clean up any double spaces or awkward phrasing
        sanitized = re.sub(r'\s+', ' ', sanitized).strip()
        
        # If sanitization resulted in too much content removal, return safe fallback
        if len(sanitized) < len(response) * 0.5:
            if retrieved_memories:
                return "I recall some information about this, but I want to be precise. Let me think about what I clearly remember..."
            else:
                return "I don't recall having specific information about this topic."
        
        return sanitized


def apply_recall_guardrails(response: str, retrieved_memories: List[str]) -> str:
    """
    Main function to apply guardrails to a recall response.
    
    Args:
        response: The LLM's response
        retrieved_memories: Memories that were retrieved for context
        
    Returns:
        Validated and potentially sanitized response
    """
    is_valid, reason = RecallGuardrails.validate_recall_response(response, retrieved_memories)
    
    if is_valid:
        return response
    
    print(f"[!] RECALL GUARDRAIL TRIGGERED: {reason}")
    
    # Attempt sanitization
    sanitized = RecallGuardrails.sanitize_response(response, retrieved_memories)
    
    # Re-validate sanitized response
    is_valid, _ = RecallGuardrails.validate_recall_response(sanitized, retrieved_memories)
    
    if is_valid:
        print("[+] Response sanitized successfully")
        return sanitized
    
    # Fallback to safe response if sanitization fails
    if retrieved_memories:
        return "I have some memories about this topic, but I want to be careful about the details. Let me recall what I'm certain about..."
    else:
        return "I don't recall having information about this specific topic."
