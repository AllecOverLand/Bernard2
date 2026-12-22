"""Intent Router extracted in Phase-1 Pass 2.

Provides an async API to classify user text and route to tools.  Currently this
is a thin wrapper around the existing logic in *main.py* so that behaviour is
unchanged; *main.py* will be refactored to import this class.

Later phases will introduce a fast local ONNX classifier and fallback LLM as per
`Responsibility_Intent_Routing.md`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import time
from typing import Dict, Any, List, Optional, Tuple

# Import the centralized LLM client instead of direct OpenAI
from llm_client import llm

# Import the ONNX intent classifier
from intent_onnx import ONNXIntentClassifier

# Configure logging
logger = logging.getLogger('bernard.intent_router')
logger.setLevel(logging.DEBUG)  # Debug to file, but we'll control console output


class IntentRouter:
    """Classify user text and optionally invoke a tool."""

    SUPPORTED_INTENTS = {
        "internet",
        "question",
        "task",
        "command",
        "news",
        "recall",
        "digest",
        "dictate",
        "save",
        "chat",
        "code",
        "look",
        "switch_to_keyboard",
        "switch_to_microphone",
    }
    
    # Configure confidence thresholds for the ONNX model
    ONNX_CONFIDENCE_THRESHOLD = 0.6  # Threshold below which we'll fall back to LLM
    
    # Singleton instance of the ONNX classifier
    _onnx_classifier = None
    
    @classmethod
    def get_onnx_classifier(cls):
        """Get or create the ONNX classifier singleton instance."""
        if cls._onnx_classifier is None:
            try:
                cls._onnx_classifier = ONNXIntentClassifier()
                logger.info("ONNX intent classifier initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize ONNX classifier: {e}")
                cls._onnx_classifier = None
        return cls._onnx_classifier
    
    # Map of intents to their corresponding actions
    INTENT_ACTIONS = {
        "internet": "web_search",
        "command": "execute_command",
        "code": "run_code",
        "exit": "exit_application",
        "switch_to_keyboard": "switch_input_mode",
        "switch_to_microphone": "switch_input_mode"
    }

    @classmethod
    async def _get_web_search_results(cls, query: str) -> str:
        """Get web search results for news queries."""
        try:
            # Add current date to ensure fresh results
            current_date = datetime.datetime.now().strftime("%Y-%m-%d")
            query = f"{query} after:{current_date}"
            
            # Use a more reliable search method
            search_results = await WebSearch.search_web(query, num_results=3)
            
            if not search_results:
                return "No recent news found. The information may be too recent or the query too specific."
                
            # Format results with source and date
            formatted_results = []
            for i, result in enumerate(search_results, 1):
                title = result.get('title', 'No title')
                snippet = result.get('snippet', 'No description available')
                url = result.get('link', '#')
                formatted_results.append(
                    f"{i}. {title}\n   {snippet}\n   Source: {url}\n"
                )
                
            return "\n".join(formatted_results)
            
        except Exception as e:
            logger.error(f"Error in web search: {str(e)}")
            return "I encountered an error while searching for news. Please try again later."

    @classmethod
    async def _get_web_search_results(cls, query: str) -> str:
        """Get web search results for news queries."""
        try:
            # Add current date to ensure fresh results
            current_date = datetime.datetime.now().strftime("%Y-%m-%d")
            query = f"{query} after:{current_date}"
            
            # Use a more reliable search method
            search_results = await WebSearch.search_web(query, num_results=3)
            
            if not search_results:
                return "No recent news found. The information may be too recent or the query too specific."
                
            # Format results with source and date
            formatted_results = []
            for i, result in enumerate(search_results, 1):
                title = result.get('title', 'No title')
                snippet = result.get('snippet', 'No description available')
                url = result.get('link', '#')
                formatted_results.append(
                    f"{i}. {title}\n   {snippet}\n   Source: {url}\n"
                )
                
            return "\n".join(formatted_results)
            
        except Exception as e:
            logger.error(f"Error in web search: {str(e)}")
            return "I encountered an error while searching for news. Please try again later."

    @classmethod
    async def classify(cls, text: str, history: Optional[List[Dict]] = None, state: Optional[Dict] = None) -> Dict[str, Any]:
        """Classify the intent of the given text.
        
        Args:
            text: The user input text to classify
            history: Optional conversation history for context
            state: Optional system state for context
            
        Returns:
            Dict containing 'intent' and 'confidence' keys
        """
        logger.debug(f"Classifying intent for text: {text}")
        try:
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(None, cls._classify_sync, text)
            
            # Only log intent info to console, full details to file
            intent = result.get('intent', 'chat')
            confidence = result.get('confidence', 0.0)
            method = result.get('method', 'unknown')
            print(f"\n[Intent] {intent} (confidence: {confidence:.2f}, method: {method})")
            
            if 'error' in result:
                logger.error(f"Error in intent classification: {result.get('error')}")
                
            return result
            
        except Exception as e:
            error_msg = f"Error classifying intent: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {"intent": "chat", "confidence": 0.0, "error": error_msg, "method": "fallback"}

    @classmethod
    def _classify_sync(cls, text: str) -> Dict[str, Any]:
        """Synchronous implementation of intent classification.
        
        This implementation first tries to classify using the fast local ONNX model.
        If the confidence is below the threshold or if there's an error, it falls back to LLM.
        """
        try:
            # Direct exit handling without LLM or ONNX
            exit_phrases = ["exit", "quit", "goodbye", "bye", "see you"]
            if any(phrase in text.lower() for phrase in exit_phrases):
                logger.info("Exit command detected")
                return {"intent": "exit", "confidence": 1.0, "method": "rule-based"}
                
            logger.info(f"Classifying intent for: {text}")
            
            # Try ONNX model first for fast classification
            start_time = time.time()
            try:
                onnx_classifier = cls.get_onnx_classifier()
                if onnx_classifier:
                    onnx_result = onnx_classifier.classify(text)
                    intent = onnx_result.get('intent', '')
                    confidence = onnx_result.get('score', 0.0)
                    elapsed_ms = (time.time() - start_time) * 1000
                    
                    logger.info(f"ONNX classification: {intent} (confidence: {confidence:.2f}) in {elapsed_ms:.1f}ms")
                    
                    # If intent is supported and confidence is high enough, use the ONNX result
                    if intent in cls.SUPPORTED_INTENTS and confidence >= cls.ONNX_CONFIDENCE_THRESHOLD:
                        return {"intent": intent, "confidence": confidence, "method": "onnx", "latency_ms": elapsed_ms}
                    else:
                        logger.info(f"ONNX confidence too low ({confidence:.2f}), falling back to LLM")
                else:
                    logger.warning("ONNX classifier not available, falling back to LLM")
            except Exception as e:
                logger.error(f"Error using ONNX classifier: {str(e)}", exc_info=True)
                logger.info("Falling back to LLM due to ONNX error")
            
            # Fall back to LLM classification if ONNX result wasn't usable
            llm_start_time = time.time()
            
            # Intent classification prompt from main.py
            system_message = """Classify the following as one of, and only one of the following, 'internet', 'question', 'task','command', 'news', 'recall', 'digest', 'dictate', 'code', 'look', 'exit', 'switch_to_keyboard', or 'switch_to_microphone'. 
            'Command' are requests to run computer applications. 'internet' would be any prompt that would require internet access to answer, only if internet is actually required. 
            'Questions' about history/geography/literature/art/philosophy/legend/myth/humanities/historical science/etc should be classified as 'question'. 
            'tasks' are prompts where you are asked to generate content that is not code. 
            'news' would be any prompts asking for general news updates. 
            'recall' would be any requests to recall older conversations. 
            'digest' would be any request to digest, condense, summarize content. 
            'dictate' classification for any requests to dictate speech. 
            'code' when asked to generate specific code. 
            'look' for any prompt that would require vision to answer. 
            'switch_to_keyboard' for requests to switch to keyboard/text input mode. 
            'switch_to_microphone' for requests to switch to microphone/voice input mode. 
            'exit' is any request to exit or quit the program."""
            
            # Add explicit instruction for JSON response
            system_msg = system_message + "\n\nRespond with a JSON object containing 'intent' and 'confidence' fields."
            
            # Use centralized LLM client (no temperature parameter)
            messages = [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": f"Classify this input as JSON: {text}"}
            ]
            
            # Use async LLM client in sync context
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                resp = loop.run_until_complete(llm.chat(messages, model="gpt-4o-mini"))
            finally:
                loop.close()
                
            # Parse and validate response (LLM client returns string directly)
            try:
                result = resp  # LLM client returns content string directly
                logger.debug(f"Raw intent response: {result}")
                
                # Handle case where response might be wrapped in markdown code blocks
                if '```json' in result:
                    result = result.split('```json')[1].split('```')[0].strip()
                elif '```' in result:
                    # Handle case where it's just wrapped in code blocks without json specifier
                    result = result.split('```')[1].split('```')[0].strip()
                
                # Parse the JSON
                result = json.loads(result)
                intent = result.get('intent', 'chat').lower().strip()
                confidence = float(result.get('confidence', 0.0))
                
                # Validate intent is supported
                if intent not in cls.SUPPORTED_INTENTS:
                    logger.warning(f"Unsupported intent '{intent}' returned, defaulting to 'chat'")
                    intent = 'chat'
                
                # Ensure confidence is between 0 and 1
                confidence = max(0.0, min(1.0, confidence))
                
                elapsed_ms = (time.time() - llm_start_time) * 1000
                total_ms = (time.time() - start_time) * 1000
                logger.info(f"LLM classified intent: {intent} (confidence: {confidence:.2f}) in {elapsed_ms:.1f}ms (total: {total_ms:.1f}ms)")
                return {"intent": intent, "confidence": confidence, "method": "llm", "latency_ms": total_ms}
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                logger.debug(f"Raw response that failed to parse: {resp if resp else 'No content'}")
                return {"intent": "chat", "confidence": 0.0, "error": f"JSON parse error: {str(e)}", "method": "fallback"}
                
            except Exception as e:
                logger.error(f"Error in intent classification: {str(e)}", exc_info=True)
                return {"intent": "chat", "confidence": 0.0, "error": str(e), "method": "fallback"}
                
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse classification response: {e}")
            return {"intent": "chat", "confidence": 0.0, "error": "Invalid response format", "method": "fallback"}
        except Exception as e:
            logger.error(f"Error in intent classification: {e}", exc_info=True)
            return {"intent": "chat", "confidence": 0.0, "error": str(e), "method": "fallback"}

    @staticmethod
    async def route(text: str):
        result = await IntentRouter.classify(text)
        return result  # routing to tools will be added in later phases
