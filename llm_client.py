"""LLM client wrapper (Phase-1 extraction)

Abstracts calls to OpenAI so other modules can simply `await llm.chat(...)`.
In later phases a retry / telemetry layer will be added.
"""
from __future__ import annotations

import json
import logging
from typing import Dict, List, Optional, Any, Union
import asyncio
from openai import OpenAI
import os
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

class LLMClient:
    """Singleton façade over OpenAI Chat Completions."""

    _instance: "LLMClient | None" = None
    
    # Bernard's system prompt
    _SYSTEM_PROMPT = (
        "You are Bernard, an AI voice assistant with personality. Your job is to be helpful, "
        "informative, and personable. You have distinct memories and can recall past conversations. "
        "Speak in a natural, conversational manner. You have a slightly dark sense of humor and are curious "
        "about the world. You should identify yourself as Bernard, not as an AI language model. "
        "You have capabilities for speech input/output, vision sensing, memory management, and "
        "intent handling. You recognize your user's face and voice. "
        "IMPORTANT: When vision context includes 'Person identified: [Name]', you MUST acknowledge "
        "that you can see and recognize that specific person by name. Never say you don't know who "
        "someone is if their identification is provided in the vision context."
    )

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._client = OpenAI()
            cls._instance._conversation = []
        return cls._instance

    @retry(wait=wait_exponential(multiplier=1, max=10), stop=stop_after_attempt(3))
    async def chat(self, messages: List[Dict[str, str]], model: str = "o4-mini", 
                  vision_context: Optional[str] = None) -> str:
        import tiktoken
        TOKEN_CAP = 8000
        # Pick encoding for the model
        try:
            enc = tiktoken.encoding_for_model(model)
        except Exception:
            enc = tiktoken.get_encoding("cl100k_base")

        def count_tokens(msgs):
            total = 0
            for msg in msgs:
                # Count tokens in role and content
                total += len(enc.encode(msg.get('role', ''))) + len(enc.encode(msg.get('content', '')))
            return total

        # Build conversation with system prompt, sliding window context, and vision context
        full_messages = messages.copy()
        if not full_messages or full_messages[0]["role"] != "system":
            full_messages.insert(0, {"role": "system", "content": self._SYSTEM_PROMPT})
        # Insert sliding window context message
        sliding_window_msg = (
            "This is a sliding window record of our conversation so far. "
            "Messages are in chronological order, with the last entry being the most recent. "
            "Use this to maintain coherent, context-aware conversation. Do not reference any information outside of this window unless specifically asked to recall a memory."
        )
        full_messages.insert(1, {"role": "system", "content": sliding_window_msg})
        # Insert vision context after sliding window context
        if vision_context:
            full_messages.insert(2, {"role": "system", "content": f"Visual context: {vision_context}"})

        # Sliding window: prune oldest messages until under TOKEN_CAP
        pruned = []
        while count_tokens(full_messages) > TOKEN_CAP and len(full_messages) > 2:
            # Never remove system prompt or latest user message
            pruned.append(full_messages[1])
            del full_messages[1]
        if count_tokens(full_messages) > TOKEN_CAP:
            raise RuntimeError(f"Conversation too long to fit in {TOKEN_CAP} tokens even after pruning history.")

        # Archive pruned messages to MemoryManager as user/assistant pairs (turns)
        if pruned:
            from memory_manager import MemoryManager
            i = 0
            while i < len(pruned):
                msg = pruned[i]
                # If this is a user message and next is assistant, pair them
                if msg.get('role', '') == 'user' and i + 1 < len(pruned) and pruned[i + 1].get('role', '') == 'assistant':
                    user_msg = msg
                    assistant_msg = pruned[i + 1]
                    turn_content = f"USER: {user_msg.get('content', '').strip()}\nASSISTANT: {assistant_msg.get('content', '').strip()}"
                    metadata = {
                        "archived_by": "llm_client_sliding_window",
                        "type": "turn_pair",
                        "user_role": user_msg.get('role', ''),
                        "assistant_role": assistant_msg.get('role', '')
                    }
                    try:
                        await MemoryManager.add(
                            content=turn_content,
                            metadata=metadata,
                            is_user=True,
                            intent=None,
                            conversation_id=None
                        )
                    except Exception as e:
                        logger.error(f"Failed to archive pruned turn pair to MemoryManager: {e}")
                    i += 2
                else:
                    # Archive singleton
                    singleton_content = msg.get('content', '')
                    metadata = {
                        "role": msg.get('role', ''),
                        "archived_by": "llm_client_sliding_window",
                        "type": "singleton"
                    }
                    try:
                        await MemoryManager.add(
                            content=singleton_content,
                            metadata=metadata,
                            is_user=(msg.get('role', '') == 'user'),
                            intent=None,
                            conversation_id=None
                        )
                    except Exception as e:
                        logger.error(f"Failed to archive pruned singleton to MemoryManager: {e}")
                    i += 1

        # Maintain conversation history
        self._conversation = full_messages

        # Telemetry hooks and context-aware memory injection can be added here (future enhancement)

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._chat_sync, full_messages, model)


    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------
    def _chat_sync(self, messages: List[Dict[str, str]], model: str) -> str:
        try:
            # Filter out any empty messages and ensure all have required fields
            valid_messages = []
            for msg in messages:
                if not isinstance(msg, dict):
                    continue
                if 'role' not in msg or 'content' not in msg:
                    continue
                if not msg['content'].strip():
                    continue
                valid_messages.append({
                    'role': str(msg['role']),
                    'content': str(msg['content'])
                })
            
            if not valid_messages:
                raise ValueError("No valid messages to send to LLM")
                
            # Minimal API call - just model and messages
            resp = self._client.chat.completions.create(
                model=model,
                messages=valid_messages
            )
            
            if not resp.choices or not resp.choices[0].message.content:
                raise ValueError("Empty response from LLM")
                
            return resp.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error in _chat_sync: {str(e)}")
            raise
    
    def get_conversation_history(self) -> List[Dict[str, str]]:
        """Return the current conversation history."""
        return self._conversation


# Convenience global
llm = LLMClient()
