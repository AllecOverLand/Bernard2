import json
import logging
import os
import sys
from datetime import datetime
from typing import Dict, List, Any, Optional, Union

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('websearch_debug.log')
    ]
)
logger = logging.getLogger('bernard.websearch')

def perform_web_search(query: str, max_retries: int = 3) -> str:
    """
    Use OpenAI's built-in web search capability to return relevant, up-to-date results.
    
    Args:
        query: The search query string
        max_retries: Maximum number of retry attempts on failure
        
    Returns:
        str: Search results or error message
    """
    logger.info(f"Initiating web search for query: '{query}'")
    
    # Load environment variables
    try:
        load_dotenv("config.env")
        api_key = os.environ.get("OpenAiKey")
        if not api_key:
            error_msg = "OpenAI API key not found in environment variables"
            logger.error(error_msg)
            return f"Error: {error_msg}"
    except Exception as e:
        error_msg = f"Failed to load environment variables: {str(e)}"
        logger.error(error_msg)
        return f"Error: {error_msg}"
    
    # Initialize OpenAI client
    try:
        client = OpenAI(api_key=api_key)
        logger.debug("Successfully initialized OpenAI client")
    except Exception as e:
        error_msg = f"Failed to initialize OpenAI client: {str(e)}"
        logger.error(error_msg)
        return f"Error: {error_msg}"
    
    # Get current time formatted
    current_time = datetime.now().strftime('%B %d, %Y at %I:%M %p')
    logger.debug(f"Current time: {current_time}")
    
    # Prepare system message
    system_message = (
        f"You are a helpful assistant with access to real-time web search. "
        f"Today is {current_time}. Please return only the most recent and relevant information. "
        "Your response will be used in a text-to-speech application, so keep it conversational "
        "and never include links or URLs."
    )
    
    logger.info(f"Searching the web for: '{query}'")
    logger.debug(f"System message: {system_message}")
    
    # Retry logic
    for attempt in range(max_retries):
        try:
            logger.debug(f"Sending request to OpenAI API (attempt {attempt + 1}/{max_retries})")
            response = client.chat.completions.create(
                model="gpt-4o-search-preview",
                web_search_options={"max_results": 5},
                messages=[
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": query}
                ],
                timeout=30  # 30 second timeout
            )
            
            # Extract and log response
            if response and hasattr(response, 'choices') and response.choices:
                search_result = response.choices[0].message.content
                logger.info("Successfully received search results")
                logger.debug(f"Raw search result: {search_result[:200]}...")
                
                # Log token usage if available
                if hasattr(response, 'usage'):
                    usage = response.usage
                    logger.debug(
                        f"Token usage - Prompt: {getattr(usage, 'prompt_tokens', 'N/A')}, "
                        f"Completion: {getattr(usage, 'completion_tokens', 'N/A')}, "
                        f"Total: {getattr(usage, 'total_tokens', 'N/A')}"
                    )
                
                return search_result
            else:
                error_msg = "Empty or invalid response from API"
                logger.warning(error_msg)
                
        except OpenAIError as e:
            error_msg = f"OpenAI API error: {str(e)}"
            if attempt < max_retries - 1:
                logger.warning(f"{error_msg} - Retrying... ({attempt + 1}/{max_retries})")
                continue
            logger.error(error_msg, exc_info=True)
            return f"Error: {error_msg}"
            
        except Exception as e:
            error_msg = f"Unexpected error during web search: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return f"Error: {error_msg}"
    
    return "Error: Failed to complete web search after multiple attempts"


def main(search_query):
    search_query = search_query.strip()
    if not search_query:
        return "Please provide a search query."

    return perform_web_search(search_query)


if __name__ == "__main__":
    # Configure console logging for the test
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console.setFormatter(formatter)
    logger.addHandler(console)
    
    try:
        # More accurate test query
        today = datetime.now().strftime('%B %d, %Y')
        test_query = f"What are today's top technology news headlines? It is currently {today}."
        
        logger.info("Starting web search test...")
        logger.debug(f"Test query: {test_query}")
        
        result = perform_web_search(test_query)
        
        print("\n" + "=" * 80)
        print("SEARCH RESULTS:")
        print("=" * 80)
        print(result)
        print("=" * 80)
        
        logger.info("Web search test completed successfully")
        
    except Exception as e:
        logger.critical(f"Critical error in main: {str(e)}", exc_info=True)
        sys.exit(1)
