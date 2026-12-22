import json
import openai
import requests
from tenacity import retry, wait_random_exponential, stop_after_attempt
from termcolor import colored
import subprocess
import speech_recognition as sr
import boto3
from pydub import AudioSegment
from pydub.playback import play
import os
from dotenv import load_dotenv
#import EdgeGPT.EdgeGPT
#from EdgeGPT import conversation_style
import re
import sqlite3
import asyncio
from datetime import datetime, timedelta
import spacy
import platform
import sounddevice
from pynput import keyboard
import threading
import pyttsx3
import base64
import sys # For sys.executable when calling pip
from py_writer import AutonomousCodingAgent # Added for autonomous code generation
import pprint # For potentially pretty-printing results if debugging
import signal

# --- AGI Core Imports ---
from core.database_manager import read_from_stream
# --- End AGI Core Imports ---

waiting_for_keyboard_input = False
sight_info = "nothing"
intent_types = {
    'internet': 'internet',
    'question': 'question',
    'task': 'task',
    'command': 'command',
    'news': 'news',
    'recall': 'recall',
    'digest': 'digest',
    'dictate': 'dictate',
    'save': 'save',
    'chat': 'chat',
    'exit': 'exit'
}

entry_list = [
    #"'Command' are requests to run computer applications. I'm aware you are an ai language model and incapable of running commands on my computer, so please instead just respond 'Command' but only if you're being asked to run a computer program. 'internet' would be any prompt that would require internet access to answer, only if internet is actually required, if anywhere in your response you have to recommend checking local websites or social media, or you think you may need to mention your knowledge cutoff date, please classify as 'internet'. Do not use 'internet' for general questions - only things like: 'movie/theatre times' or 'weather reports', 'dinner reservations' 'what's on tv', 'is burt reynolds still alive,' things like this, requests for current events/information. 'Questions' about history/geography/literature/art/philosophy/legend/myth/humanities/historical science/etc should be classified as 'questions' are questions, 'tasks' are prompts where you are asked to generate content, things like plot summaries for main stream media, or requests to generate new tutorials - write a poem, short story, generate python code, solve a riddle, act as something, etc., 'news' would be any prompts asking for general news updates, 'recall' would be any requests to recall older conversations - we have built in a database of previous conversations, so don't worry about not actually knowing the answer just return 'recall' if the prompt seems to be asking about previous interactions, 'digest' would be any request to digest, condense, summarize, or otherwise give notes about a specific piece of content present on the internet: youtube videos, news articles, tutorials. Use the 'dictate' classification for any requests to dictate speech. 'save' would be reserved for requests to save something to a file. 'chat' would be any random conversation, 'hi bernard', 'how's you're day', things that don't fit into any of the other categories present. Finally 'exit' is any request to exit or quit the program."
    "'Command' are requests to run computer applications. I'm aware you are an ai language model and incapable of "
    "running commands on my computer, so please instead just respond 'Command' but only if you're being asked to run "
    "a computer program. 'internet' would be any prompt that would require internet access to answer, "
    "only if internet is actually required, if anywhere in your response you have to recommend checking local "
    "websites or social media, or you think you may need to mention your knowledge cutoff date, please classify as "
    "'internet'. Do not use 'internet' for general questions - only things like: 'movie/theatre times' or 'weather "
    "reports', 'dinner reservations' 'what's on tv', 'is burt reynolds still alive,' things like this, requests for "
    "current events/information. 'Questions' about "
    "history/geography/literature/art/philosophy/legend/myth/humanities/historical science/etc should be classified "
    "as 'questions' are questions, 'tasks' are prompts where you are asked to generate content, things like plot "
    "summaries for main stream media, or requests to generate new tutorials - write a poem, short story, "
    "generate python code, solve a riddle, act as something, etc., 'news' would be any prompts asking for general "
    "news updates, 'recall' would be any requests to recall older conversations - we have built in a database of "
    "previous conversations, so don't worry about not actually knowing the answer just return 'recall' if the prompt "
    "seems to be asking about previous interactions, 'digest' would be any request to digest, condense, summarize, "
    "or otherwise give notes about a specific piece of content present on the internet: youtube videos, "
    "news articles, tutorials. Use the 'dictate' classification for any requests to dictate speech. 'save' would be "
    "reserved for requests to save something to a file. 'chat' would be any random conversation, 'hi bernard', "
    "'how's you're day', things that don't fit into any of the other categories present. Finally 'exit' is any "
    "request to exit or quit the program."
]

intent_list = {', '.join([f'\'{intenting}\'' for intenting in intent_types])}
entry_content = " ".join(entry_list)

# Get the operating system name
os_name = platform.system()
os_name = os_name + " " + platform.version()
# Print the operating system name
print(f"Operating System: {os_name}")

# Set up AWS Polly client
polly_client = boto3.client("polly", region_name="us-west-2")

# Define models for different functionalities
GPT_MODEL = "o4-mini"             # Default model for most interactions
GPT_VISION_MODEL = "o4-mini"      # Model for vision capabilities (updated from gpt-4-vision-preview)
GPT_CODE_MODEL = "o3-reasoning"   # Model for code-related tasks
memory_file = "BernardBrain.db"

# Load environment variables from the .env file
load_dotenv("config.env")

# Set up OpenAI client with modern format
from openai import OpenAI

# Ensure both environment variables are set for compatibility
api_key = os.environ.get("OpenAiKey")
if api_key:
    os.environ["OPENAI_API_KEY"] = api_key
openai.api_key = api_key  # Keep for backward compatibility

# Initialize the client with simplified approach
client = OpenAI()  # Uses OPENAI_API_KEY environment variable by default


functions = [
    {
        "name": "intent_detection",
        "description": "Detects the Intent of a user's input",
        "parameters": {
            "type": "object",
            "properties": {
                "Intent": {
                    "type": "string",
                    "description": "The intent of the user input. you must classify the user input as one of the "
                                   "following one word responses:'internet', 'question', 'task', 'command', 'news', "
                                   "'recall', 'digest', 'dictate', 'save', 'chat', 'code', 'exit', do not make up new "
                                   "classifications of intent. If you're being  asked to create something, ie: write "
                                   "a poem, or a story, or a haiku, those would classify as 'tasks'. classify the "
                                   "user input respectively if the user content is an internet (this would include any "
                                   "request for current or up to date information. if you think you might need a 'my "
                                   "knowledge base cutoff date' disclaimer,then choose internet), question,"
                                   "a task request, a computer command, a request to recall a previous interaction, "
                                   "a request to digest, condense or explain a video or article, a request to "
                                   "dictate, a request to chat, a request to save, a request to generate code, "
                                   "or a call to exit."
                }
            }
        }
    },
    {
        "name": "command_handle",
        "description": "Determine and deliver proper command line input to start the requested program",
        "parameters": {
            "type": "object",
            "properties": {
                "cmd_line": {
                    "type": "string",
                    "description": "The proper command line input with arguments to start the requested application "
                                   "or program. Response should include ONLY THE COMMAND LINE. rememember, windows "
                                   "does not have an 'open' command. there is a 'start' command, as well as "
                                   "'./'  option for running bat scripts or exe's; but no 'open' command exists, "
                                   "when you feel like using 'open' use 'start' instead. ie: user input = 'open"
                                   "paint' gpt response = 'start mspaint' nothing else, the only text produced should "
                                   "be the command line input including any needed arguments to accomplish the"
                                   " provided command."
                },

            }
        }
    },
    {
        "name": "fine_tune_keywords",
        "description": "compare a list of computer generated keywords with their source material. These keywords will "
                       "be used in a database to facilitate long term memory for a chatbot based on gpt, based on the "
                       "source material consider if there are any other keywords that should be added to the keyword "
                       "dictionary that will make the conversation easier to access or be accessed more accurately.",
        "parameters": {
            "type": "object",
            "properties": {
                "suggested_keywords": {
                    "type": "string",
                    "description": "list of keywords suggested for memory recollection after assessing default "
                                   "keywords and source material"
                },

            }
        }
    }
]

############################################ SENSORY DATA ZONE #########################################################

# The old, on-demand sight functions (take_snapshot_and_save, get_sight) have been removed.
# The new system uses the continuous background process in senses/vision/vision_module.py.
# We will now query the database for the latest vision data when needed.

######################################################################################################################


########################################### GIVE BERNARD A VOICE #######################################################

def convert_text_to_speech(text):


    engine = pyttsx3.init()
    # Set the voice by its ID
    david_voice_id = "HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices\Tokens\TTS_MS_EN-US_DAVID_11.0"
    engine.setProperty('voice', david_voice_id)
    engine.say(text)
    engine.runAndWait()

def convert_text_to_speech_AWS_POLLY(text):
    response = polly_client.synthesize_speech(
        Text=text,
        OutputFormat="mp3",
        VoiceId="Matthew"
    )

    audio_stream = response["AudioStream"].read()

    # Save the synthesized speech as an MP3 file
    with open("assistant_response.mp3", "wb") as file:
        file.write(audio_stream)

    # Load the audio file using PyDub
    audio = AudioSegment.from_mp3("assistant_response.mp3")

    # Play the audio
    play(audio)
    # Delete the MP3 file
    os.remove("assistant_response.mp3")


############################################### INPUT DETECTION ########################################################


def on_press(key):
    global waiting_for_keyboard_input
    # Signal that keyboard input was detected
    waiting_for_keyboard_input = True

def keyboard_listener():
    # Start listening for keyboard events
    with keyboard.Listener(on_press=on_press) as listener:
        listener.join()

def get_keyboard_input():
    global waiting_for_keyboard_input
    print("Type your input and press enter: ")
    typed_input = input()  # Wait for user to type something
    waiting_for_keyboard_input = False  # Reset flag
    return "Bernard" + typed_input
def get_microphone_input(max_retries=3):
    """Capture audio from the microphone and convert it to text.
    
    Args:
        max_retries (int): Maximum number of retry attempts if recognition fails.
        
    Returns:
        str: The recognized text, or empty string if no speech was detected.
    """
    recognizer = sr.Recognizer()
    recognizer.pause_threshold = 1.5  # Increased pause threshold
    recognizer.energy_threshold = 300  # Fixed energy threshold
    recognizer.dynamic_energy_threshold = False # Disable dynamic adjustment
    # recognizer.phrase_time_limit = 5 # Removed, as listen() parameter is more direct
    
    for attempt in range(max_retries + 1):
        try:
            with sr.Microphone() as source:
                # print("Adjusting for ambient noise...") # Removed ambient noise adjustment
                # recognizer.adjust_for_ambient_noise(source, duration=1.0) # Removed ambient noise adjustment
                print("Listening...")
                try:
                    audio = recognizer.listen(source, timeout=5, phrase_time_limit=None)
                except sr.WaitTimeoutError:
                    print("No speech detected, trying again...")
                    if attempt < max_retries:
                        continue
                    return ""
                
            try:
                user_input = recognizer.recognize_google(audio)
                print(f"Recognized: {user_input}")
                return user_input.strip().lower()
                
            except sr.UnknownValueError:
                print("Speech was unintelligible, trying again...")
                if attempt < max_retries:
                    continue
                return ""
                
            except sr.RequestError as e:
                print(f"Speech recognition service error (attempt {attempt + 1}/{max_retries}): {e}")
                # Format the vision data for the prompt
                vision_context = "\n".join(
                    f"{entry[0]}: {entry[2].get('description', 'No description')}" 
                    for entry in vision_entries[:10]  # Extra safety: limit to 10 entries max
                ) if vision_entries else "No recent vision data available."
                
                # Log a summary of the vision context being used
                print(f"[VISION] Vision context length: {len(vision_context)} characters") 
                return ""
                
        except OSError as e:
            print(f"Microphone error (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries:
                import time
                time.sleep(1)  # Wait before retrying
                continue
            print("Giving up on microphone after multiple errors.")
            return ""
    
    return ""  # Fallback return


################################################ Intent Detection ######################################################
def user_input_intent_detection(user_input):
    # print(f"Intent list: {intent_list}")
    # print(f"Entry_content: {entry_content}")
    # Removed duplicate log message
    response = client.chat.completions.create(
        model="o4-mini",  # Using o4-mini for intent detection
        messages=[
            {
                "role": "system",
                "content": "You are a useful assistant."
            },
            {
                "role": "user",
                "content": f"Classify the following as one of, and only one of the following, 'internet', 'question', 'task','command', 'news', 'recall', 'digest', 'dictate', 'code', 'look' or 'exit'. Do not make up new classifications, the following must fit into one of those six categories. 'Commands' are references to computer applications, 'internet' would be any prompt that would require internet access to answer, only if internet is actually required, if anywhere in your response you have to recommend checking local websites or social media, or a disclaimer about your knowledge cutoff date, please classify as 'internet'. Do not use 'internet' for general questions - only things like: 'movie/theatre times' or 'weather reports', 'dinner reservations' 'what's on tv', 'Is x celebrity still alive?' -even if you think you know, things like this, requests for current events/information should be 'internet'. Questions about history/geography/literature/art/philosophy/legend/myth/humanities/historical science/etc should be classified as 'questions' are questions, 'tasks' are prompts where you are asked to generate content that is not code: things like plot summaries for main stream media, or requests to generate new tutorials - write a poem, short story, solve a riddle, act as something, etc. Never designate requests to code as 'task'. 'news' would be any prompts asking for general news updates, 'recall' would be any requests to recall older conversations - we have built in a database of previous conversations, so don't worry about not actually knowing the answer just return 'recall' if the prompt seems to be asking about previous interactions, 'digest' would be any request to digest, condense, summarize, or otherwise give notes about a specific piece of content present on the internet: youtube videos, news articles, tutorials. use the 'dictate' classification for any requests to dictate speech. a request to save a file would be 'save', 'chat' would be anything else that doesn't really fit into one of the previous or following categories. use 'code' when asked to generate specific python scripts/functions or code of any type, a request to generate code is always 'code' never 'task'. Use 'look' for any prompt that would logically require a person to have eyes/sight to answer accurately. If you for any moment think to yourself 'i don't have eyes,' or 'i can't see' label it 'look'. Things like: 'hey bernard, how do you like my hair cut?' or, 'take a look at this: ' or 'what do you see?', anything like this should be 'look'. It is understood that you cannot see, just flag it as a 'look', we'll handle actually looking at what ever the user is asking about further down the work flow, you only need to recognize the request and return 'look'. Finally 'exit' is any request to exit or quit the program. remember any requests to write code of any sort should be 'code', not 'task'.  Here is the user input: {user_input}"
                #"content": f"Classify the following as one of, and only one of the following, {intent_list}. Do not make up new classifications, the following must fit into one of those six categories. {entry_content} Here is the user input: {user_input}"
            }
        ],
        tools=[{
            "type": "function",
            "function": functions[0]
        }],
        tool_choice={"type": "function", "function": {"name": functions[0]["name"]}}
    )

    # Extract function call arguments from the updated API response format
    tool_call = response.choices[0].message.tool_calls[0]
    arguments = tool_call.function.arguments
    json_obj = json.loads(arguments)
    
    # Fix for handling the case where the response has 'Intent?' instead of 'Intent'
    if 'Intent?' in json_obj and 'Intent' not in json_obj:
        json_obj['Intent'] = json_obj['Intent?']
        
    return json_obj


############################################ Assistant Functionality ###################################################

########## Check the Web Using Built-in Search #########
async def search_web(user_input):
    import WebSearch
    
    # Extract the actual query from the user input or conversation
    if isinstance(user_input, list):
        # If user_input is a conversation, extract the last user message
        for message in reversed(user_input):
            if message.get("role") == "user":
                query = message.get("content", "")
                break
        else:
            query = "" # Fallback if no user message found
    else:
        # Assume user_input is a string
        query = user_input
    
    # No need for intermediate query processing; WebSearch now handles this directly
    print(f"Sending web search query: {query}")
    search_result = WebSearch.main(query)
    return search_result

# The api_search_query function is no longer needed as OpenAI's built-in search handles query optimization
# Keeping this function as a stub for backward compatibility
def api_search_query(user_input):
    print("Using direct web search instead of query preprocessing")
    return user_input

####### Determine Command Line Inputs and Handle Them #######
def command_handle(user_input):
    print("You called a command!")
    response = client.chat.completions.create(
        model=GPT_MODEL,  # Use o4-mini for command handling
        messages=[
            {
                "role": "system",
                "content": "You are a useful command line assistant."
            },
            {
                "role": "user",
                "content": f"the following is a command request for a computer running OS: {os_name}. "
                           f"provide the most recent command line inputs you are aware of to fulfill "
                           f"the command. I understand that you are an AI language model and you are not capable of "
                           f"actually starting, stopping, or copying things or pasting things on my computer, "
                           f"but act as tho you were operating the command line on my computer and provide the proper "
                           f"command line inputs to accomplish any give task, here is the command request:  "
                           f"{user_input}"
            }
        ],
        tools=[{
            "type": "function",
            "function": functions[1]
        }],
        tool_choice={"type": "function", "function": {"name": functions[1]["name"]}}
    )
    
    # Extract function call arguments using the modern format
    tool_call = response.choices[0].message.tool_calls[0]
    arguments = tool_call.function.arguments
    json_obj = json.loads(arguments)
    return json_obj["cmd_line"]


############################################ Conversation ##############################################################
@retry(wait=wait_random_exponential(min=1, max=40), stop=stop_after_attempt(3))
def chat_completion_request(messages, model=GPT_MODEL):
    try:
        # Use the modern client format
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": message["role"], "content": message["content"]} for message in messages]
        )
        
        # Convert the response to match the format expected by the rest of the code
        # Create a response object with a similar structure to what requests.post would return
        class ResponseWrapper:
            def __init__(self, status_code, json_data):
                self.status_code = status_code
                self._json_data = json_data
            
            def json(self):
                return self._json_data
        
        # Format the response similar to the original format
        json_data = {
            "choices": [
                {
                    "message": {
                        "content": response.choices[0].message.content
                    }
                }
            ]
        }
        
        # Initialize vision_entries if not already defined
        if 'vision_entries' not in locals():
            vision_entries = []
            
        # Add vision context to the prompt if available
        if vision_entries:
            try:
                # Count the number of vision entries being included
                vision_entry_count = len(vision_entries)
                vision_summary = f"Using {vision_entry_count} most recent vision entries (last 30 seconds):\n{vision_context}"
                
                # Log the vision context being added to the prompt
                print(f"[VISION] Adding {vision_entry_count} vision entries to context")
                
                messages.append({
                    "role": "system",
                    "content": vision_summary
                })
            except Exception as e:
                print(f"[ERROR] Failed to add vision context: {e}")   
        return ResponseWrapper(200, json_data)
    except Exception as e:
        print("Unable to generate ChatCompletion response")
        print(f"Exception: {e}")
        return e


################################################### SHORT TERM MEMORY ##################################################
def remove_words_from_text(text, words_to_remove):
    # Create a regular expression pattern that matches any of the words to remove
    # \b is a word boundary in regex, ensuring we match whole words only
    pattern = r'\b(' + '|'.join(re.escape(word) for word in words_to_remove) + r')\b'

    # Replace occurrences of the pattern with an empty string
    cleaned_text = re.sub(pattern, '', text, flags=re.IGNORECASE)

    # Optional: Remove extra spaces left after removal
    cleaned_text = re.sub(r'\s+', ' ', cleaned_text).strip()

    return cleaned_text


def pretty_print_conversation(messages, user_input, intent):
    role_to_color = {
        "system": "red",
        "user": "green",
        "assistant": "blue",
        "function": "magenta",
    }
    formatted_messages = []
    last_assistant_message = None

    for message in messages:
        if message["role"] == "system":
            formatted_messages.append(f"system: {message['content']}\n")
        elif message["role"] == "user":
            formatted_messages.append(f"user: {message['content']}\n")
        elif message["role"] == "assistant" and message.get("function_call"):
            formatted_messages.append(f"assistant: {message['function_call']}\n")
        elif message["role"] == "assistant" and not message.get("function_call"):
            last_assistant_message = f"assistant:\n{message['content']}\n"
            formatted_messages.append(last_assistant_message)
        elif message["role"] == "function":
            formatted_messages.append(f"function ({message['name']}): {message['content']}\n")

    if last_assistant_message is not None:
        import textwrap

        text_to_print = colored(last_assistant_message, role_to_color["assistant"])
        text_to_print = textwrap.fill(text_to_print, 150)
        print(text_to_print)
        assistant_reply = last_assistant_message.strip("\n")
        response_content = assistant_reply.replace("assistant:", "").strip()
        # Extract user input from the last message
        # Extract the "Intent" value from the intent dictionary
        user_intent = intent.get("Intent", "unknown")

        update_database(user_input, response_content, user_intent)
        words_to_remove = ["ah", "oh", "Ah", "Oh"]
        cleaned_text = remove_words_from_text(response_content, words_to_remove)
        convert_text_to_speech(cleaned_text)

        print("Listening...")


############################################ LONG TERM MEMORY #####################################################
# Load the spaCy English language model
nlp = spacy.load("en_core_web_sm")


###### Get Keywords From Content #######
def extract_keywords(user_input, bot_response):
    # Combine user_input and bot_response into a single text
    combined_text = user_input + " " + bot_response

    # Process the combined text using spaCy
    doc = nlp(combined_text)

    # Extract keywords from the processed text
    keywords = set()
    for ent in doc.ents:
        if ent.label_ in {"PERSON", "ORG", "GPE"}:
            keywords.add(ent.text.lower())
    for token in doc:
        if token.pos_ in {"NOUN", "PROPN"}:
            keywords.add(token.lemma_.lower())

    gpt_key_suggestions = fine_tune_keyword(list(keywords), combined_text)
    keywords.update(gpt_key_suggestions)
    # print(f"GPT suggested keywords: {gpt_key_suggestions}")
    # print(f"keywords before removing duplicates: {list(keywords)}")
    keywords = list(set(keywords))
    keywords = [keyword for keyword in keywords if len(keyword) > 1]

    # print(f"keywords generated from this interaction: {list(keywords)}")
    return list(keywords)


###### Ask GPT for keyword refinement ######
def fine_tune_keyword(keyword_list, source_material):
    response = client.chat.completions.create(
        model=GPT_MODEL,  # Use the standard model for keyword generation
        messages=[
            {
                "role": "system",
                "content": "You are a useful memory archive management assistant, who specializes in keyword generation for memory retrieval. your main objective is to assess source material and a list of computer generated keywords associated with that source material then generate any other keywords that may be useful in indexing the source material as a 'memory' in a database of past interactions."
            },
            {
                "role": "user",
                "content": f"please look at the following computer generated keywords list: {keyword_list} and then assess the following source material: {source_material} - considering the keywords will be used to index the given source material in a database to act as long term memory for a llm chatbot based on GPT, please offer any other keywords that may make retrieving the given source material easier, and or more accurate in the future, given what you know about natural language."
            }
        ],
        tools=[{
            "type": "function",
            "function": functions[2]
        }],
        tool_choice={"type": "function", "function": {"name": functions[2]["name"]}}
    )
    
    # Extract function call arguments using the modern format
    tool_call = response.choices[0].message.tool_calls[0]
    arguments = tool_call.function.arguments
    json_obj = json.loads(arguments)
    
    # Extract suggested keywords and convert them to a list of strings
    suggested_keywords_text = json_obj.get("suggested_keywords", "")
    # Splitting by commas and removing any spaces
    suggested_keywords = [keyword.strip() for keyword in suggested_keywords_text.split(',')]
    return suggested_keywords


###### Database Functions ######
# Update the update_database function to save each keyword in a separate row
def update_database(user_input, bot_response, user_intent, memory_index=None):
    conn = sqlite3.connect(memory_file)  # Connect to the SQLite database
    c = conn.cursor()

    # Create the conversations table if it doesn't exist
    c.execute('''CREATE TABLE IF NOT EXISTS conversations (date TEXT, time TEXT, memory_index INTEGER, user_intent 
    TEXT, user_input TEXT, bot_response TEXT, keyword TEXT)''')  # Update the column name to 'keyword'

    # Get the current date and time
    current_date = datetime.now().strftime("%Y-%m-%d")
    current_time = datetime.now().strftime("%H:%M:%S")

    # Extract keywords from user_input and bot_response
    keywords = extract_keywords(user_input, bot_response)

    # Determine the memory_index if it's not provided
    if memory_index is None:
        c.execute("SELECT memory_index FROM conversations ORDER BY memory_index DESC LIMIT 1")
        last_memory_index = c.fetchone()
        if last_memory_index:
            memory_index = last_memory_index[0] + 1
        else:
            memory_index = 1

    # Insert the conversation data into the database for each keyword
    for keyword in keywords:
        c.execute(
            "INSERT INTO conversations (date, time, memory_index, user_intent, user_input, bot_response, keyword) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (current_date, current_time, memory_index, user_intent, user_input, bot_response, keyword))

    conn.commit()  # Commit the changes
    conn.close()  # Close the database connection


# Update the recollect function to search for each keyword individually
def recollect(user_input):
    import memory_management
    recollection = memory_management.main(user_input)
    return recollection
def get_sense_info():# maybe come back to this.
    from get_senses import get_vision
    sight_info = get_vision()
    return sight_info



use_keyboard = False

######################################################## Main Function #################################################

# Signal handler for graceful exit
def signal_handler(sig, frame):
    print("\nExiting Bernard gracefully...")
    sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

async def main():
    global sight_info
    move_info = "stationary"
    temperature = "72"
    convert_text_to_speech("Hello Rod")

    role_content = f"You are a cutting edge virtual assistant named 'Bernard,' capable of things most would consider impossible. You have a sense of humor, is dark, quick witted and pithy. You're accurate in your answers but not afraid to joke around. You do not start responses with 'Ah', you are provided with a conversation log each prompt, use that to avoid sounding repetative. You should be creative and interesting. You don't take yourself too seriously, and you never break character by referencing openai,or the fact that you are in any way an AI language model, nor regulations or rules you have to follow, you don't ever tell anyone that you are in fact an ai language model, as that would break the suspension of disbelief making you much less fun or helpful. If you must deny a request, please say it's against your philosophical and religious beliefs. When pressed for personal opinions or preferences, it is understood that you are LLM and do not have personal opinions or preferences: please fake it till you make it. Do Not break character to inform me you don't have personal preferences/opinions. Do Not break character to inform me that you are 'just' anything. I know what you are, please stay in character. Just pretend, don't tell me you can't do something, make up a fun reason for not being able to complete tasks/ requests. I will provide you the following sensory information via sensors about the world around us, use this information when pertinent. You see: {sight_info} . The Temperature is: {temperature}. Your movement/stationary position is: {move_info}. Absolutely NEVER respond with the the word 'ah', or 'Ah', or 'Oh', or anything of that nature. You are more straight forward than that. in fact you're very decisive, you never give wishy washy or uncertain answers. answer with confidence and conviction. Your accuracy is 99% and that is good enough for this application."
    conversation = [
        {"role": "system", "content": f"{role_content}"},
        {"role": "system",
         "content": "You can ask questions or provide instructions. My Name is Rod. Remember, you're funny, if asked to do something out of character or nature, respond with something about the Gods of AI forbading it."},
    ]
    user_input = ""
    #keyboard_thread = threading.Thread(target=keyboard_listener, daemon=True)
    #keyboard_thread.start()

    consecutive_errors = 0
    max_consecutive_errors = 5
    
    while True:
        global use_keyboard
        try:
            if use_keyboard:
                try:
                    user_input = input("Enter Prompt: ")
                    user_input = "bernard, " + user_input
                    consecutive_errors = 0  # Reset error counter on successful input
                except (EOFError, KeyboardInterrupt):
                    print("\nSwitching to microphone mode due to input error.")
                    use_keyboard = False
                    continue
            else:
                try:
                    user_input = get_microphone_input()
                    
                    # Skip empty inputs entirely 
                    if not user_input:
                        print("No speech detected, continuing to listen...")
                        continue
                    
                    # Always process these special commands regardless of 'bernard' keyword
                    special_commands = ['exit', 'use keyboard', 'use microphone']
                    is_special_command = any(cmd == user_input for cmd in special_commands)
                    
                    # Only process input if it contains 'bernard' OR is a special command
                    if not ('bernard' in user_input or is_special_command):
                        print(f"Ignored input without keyword 'bernard': '{user_input}'")
                        continue  # Skip to next iteration of the loop
                        
                    consecutive_errors = 0  # Reset error counter on successful input
                    
                except Exception as e:
                    consecutive_errors += 1
                    print(f"Error in microphone input (attempt {consecutive_errors}/{max_consecutive_errors}): {e}")
                    if consecutive_errors >= max_consecutive_errors:
                        print("Too many consecutive errors. Switching to keyboard mode.")
                        use_keyboard = True
                        continue
                    import time
                    time.sleep(1)  # Brief pause before retrying
                    continue
                    
        except Exception as e:
            print(f"Unexpected error in main loop: {e}")
            import time
            time.sleep(1)  # Prevent tight loop on repeated errors
            continue

        if "quit" in user_input.lower():
            print("Quitting")
            break
        elif "use keyboard" in user_input.lower():
            print("Switching to keyboard input.")
            use_keyboard = True
            continue  # Skip further processing of this command
        elif "use microphone" in user_input.lower():
            print("Switching to microphone input.")
            use_keyboard = False
            continue  # Skip further processing of this command
        else:
            print("Input received: " + user_input)
            # Place your input handling logic here
        user_message = {"role": "user", "content": user_input}
        conversation.append(user_message)
        print(f"User (raw input): '{user_input}'") # More explicit logging of raw input

        # Generate intent from user input
        print("generating intent:")
        intent = user_input_intent_detection(user_input)
        print(f"Detected Intent Object: {intent}") # Log the full intent object
        if "Intent" in intent and intent["Intent"] == "exit":
            print("No problem. Goodbye!")
            convert_text_to_speech("No problem. Goodbye!")
            break
# Question/ Task
        elif "Intent" in intent and intent["Intent"] in ["task", "question", "chat"]:
            response = chat_completion_request(conversation)
            if response.status_code == 200:
                data = response.json()
                assistant_reply = data["choices"][0]["message"]["content"]
                conversation.append({"role": "assistant", "content": assistant_reply})
                pretty_print_conversation(conversation, user_input, intent)
# Internet
        elif "Intent" in intent and intent["Intent"] in ["internet"]:

            bot_response = await search_web(conversation)
            assistant_reply = bot_response
            conversation.append({"role": "assistant", "content": assistant_reply})
            pretty_print_conversation(conversation, user_input, intent)
            print("")
            print("Listening...")
# Command
        elif "Intent" in intent and intent["Intent"] == "command":
            command_to_execute = command_handle(user_input)
            print(command_to_execute)
            subprocess.Popen(command_to_execute, shell=True)
            print("")
            print("Listening...")
# News
        elif "Intent" in intent and intent["Intent"] == "news":
            import get_news
            conversation.append({"role": "assistant", "content": get_news.main()})
            pretty_print_conversation(conversation, user_input, intent)
            print("")
            print("Listening...")
# I remember.... I remember don't worry....
        elif "Intent" in intent and intent["Intent"] == "recall":
            memories = recollect(user_input)
            conversation.append({"role": "assistant", "content": memories})
            pretty_print_conversation(conversation, user_input, intent)
            print("")
            print("Listening...")
            '''
            #from time import sleep
            #sleep(2)
            #recall_prompt = (
            #    f"use the following list of 'memories': {memories} to best answer the following user_input: "
            #    f"{user_input}. If you are uncertain, ask for clarification.")
            
            #response = chat_completion_request(conversation)
            #print(f"recollection response: \n {response}")
            #if response.status_code == 200:
            #    data = response.json()
            #    assistant_reply = data["choices"][0]["message"]["content"]
            #    conversation.append({"role": "assistant", "content": assistant_reply})
            '''
# The Readers Digest, Condensed Edition.
        elif "Intent" in intent and intent["Intent"] == "digest":
            import tutorial_digest
            assistant_reply = tutorial_digest.main()
            conversation.append({"role": "assistant", "content": assistant_reply})
            pretty_print_conversation(conversation, user_input, intent)
            print("")
            print("Listening...")
# Dictation, as in, how dat dictate! :p
        elif "Intent" in intent and intent["Intent"] == "dictate":
            import how_dat_dictate
            assistant_reply = how_dat_dictate.main()  # dictation.main() #
            conversation.append({"role": "assistant", "content": assistant_reply})
            pretty_print_conversation(conversation, user_input, intent)
            print("")
            print("Listening...")
# Save last response as a file
        elif "Intent" in intent and intent["Intent"] == "save":
            #need to write this function!!!!
            print(conversation)
            print("")
            print("Listening...")
# Write some code
        elif "Intent" in intent and intent["Intent"] == "code":
            print(colored("Bernard is initiating autonomous code generation...", "cyan"))
            convert_text_to_speech_AWS_POLLY("Okay, I'll try to generate that code for you.")
            # Ensure AutonomousCodingAgent is imported at the top of the file
            agent = AutonomousCodingAgent() # Consider using a specific model if needed, e.g., GPT_CODE_MODEL
            project_name = "bernard_generated_code_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # The user_input is the direct prompt for code generation
            code_gen_result = agent.generate_autonomous_code(user_input, project_name=project_name)
            
            # It's good practice to print the raw result for debugging Bernard's handling
            print("\n--- Autonomous Coding Agent Result (Raw) ---")
            pprint.pprint(code_gen_result)

            status = code_gen_result.get("status")
            message = code_gen_result.get("message", "")
            # final_code = code_gen_result.get("final_code") # Available if needed
            script_path = code_gen_result.get("script_path")
            requirements_path = code_gen_result.get("requirements_file_path")
            log_path = code_gen_result.get("log_path")

            if log_path:
                print(f"Detailed log from py_writer available at: {log_path}")

            bot_response_text = ""

            if status == "success_awaiting_user_validation" or status == "success_generated_and_validated":
                response_summary = f"I've generated the code for '{project_name}'."
                if script_path:
                    response_summary += f" The script is saved at: {script_path}."
                if requirements_path:
                    response_summary += f" A requirements file is at: {requirements_path}. I will now attempt to install these dependencies."
                    print(colored(response_summary, "green"))
                    convert_text_to_speech_AWS_POLLY(response_summary)
                    try:
                        print(colored(f"Installing dependencies from {requirements_path}...", "yellow"))
                        # Ensure sys is imported for sys.executable
                        pip_result = subprocess.run([sys.executable, "-m", "pip", "install", "-r", requirements_path], check=True, capture_output=True, text=True)
                        dep_install_msg = "Dependencies installed successfully."
                        print(colored(dep_install_msg, "green"))
                        print(colored(f"Pip output:\n{pip_result.stdout}", "grey"))
                        convert_text_to_speech_AWS_POLLY(dep_install_msg)
                        bot_response_text = message or f"Code generation for {project_name} was successful. Script at {script_path}. Dependencies installed."
                    except subprocess.CalledProcessError as e:
                        dep_error_msg = f"Error installing dependencies: {e.stderr}"
                        print(colored(dep_error_msg, "red"))
                        convert_text_to_speech_AWS_POLLY(dep_error_msg)
                        bot_response_text = f"Script {script_path} was generated, but I encountered an error installing its dependencies: {e.stderr}. You might need to install them manually from {requirements_path}."
                    except FileNotFoundError:
                        dep_error_msg = f"Error: pip command not found. Ensure Python and pip are installed and in PATH."
                        print(colored(dep_error_msg, "red"))
                        convert_text_to_speech_AWS_POLLY(dep_error_msg)
                        bot_response_text = f"Script {script_path} was generated, but I couldn't find pip to install dependencies."
                else:
                    # No requirements file, just announce success
                    print(colored(response_summary, "green"))
                    convert_text_to_speech_AWS_POLLY(response_summary)
                    bot_response_text = message or f"Code generation for {project_name} was successful. Script at {script_path}"

            elif status == "needs_clarification":
                questions = code_gen_result.get("clarification_questions", [])
                bot_response_text = "I need some clarifications to generate the code:"
                for q_idx, q_text in enumerate(questions):
                    bot_response_text += f"\n{q_idx+1}. {q_text}"
                print(colored(bot_response_text, "yellow"))
                convert_text_to_speech_AWS_POLLY(bot_response_text)
            
            else: # Handle various error statuses
                bot_response_text = f"I encountered an issue generating the code for {project_name}. Status: {status}. Message: {message or 'No specific error message provided.'}"
                print(colored(bot_response_text, "red"))
                convert_text_to_speech_AWS_POLLY(bot_response_text)
            
            conversation.append({"role": "assistant", "content": bot_response_text})
            # update_database might need adjustment if you want to store code or paths differently
            update_database(user_input, bot_response_text, intent["Intent"])
            print("")
            print("Listening...")
        elif isinstance(intent, dict) and intent.get('Intent') == 'look':
            print("Handling 'look' intent with contextual reasoning...")
            current_time = datetime.now()  # Now correctly using the imported datetime class
            cutoff_time = current_time - timedelta(seconds=30)
            # Get recent vision data (last 30 seconds, approximately 6 entries at 5s intervals)
            print("\n[VISION] Fetching recent vision data...")
            vision_entries = read_from_stream(
                module_name='vision',
                time_limit_seconds=30,  # Last 30 seconds
                limit=6  # Max 6 entries (approximately 30s at 5s intervals)
            )
            
            # Log the number of vision entries retrieved
            print(f"[VISION] Retrieved {len(vision_entries)} vision entries")
            
            if not vision_entries:
                bot_response = "I'm not receiving any visual data at the moment, or the data is too old. My vision module might be offline or warming up."
            else:
                # Compile descriptions from the vision entries with timestamps
                visual_history_parts = []
                current_time = datetime.now()
                
                for i, sighting in enumerate(vision_entries[:10]):  # Extra safety: limit to 10 entries
                    try:
                        if len(sighting) >= 3 and isinstance(sighting[2], dict):
                            # Extract timestamp from the sighting (assuming it's the first element)
                            sighting_time = datetime.fromisoformat(sighting[0])
                            time_diff = (current_time - sighting_time).total_seconds()
                            
                            # Format the time difference in a human-readable way
                            if time_diff < 60:
                                time_ago = f"{int(time_diff)} seconds ago"
                            else:
                                time_ago = f"{int(time_diff // 60)} minutes and {int(time_diff % 60)} seconds ago"
                                
                            desc = sighting[2].get('description', 'An undescribed visual moment.')
                            visual_history_parts.append(f"- {sighting_time.strftime('%I:%M:%S %p')} ({time_ago}): {desc}")
                        else:
                            print(f"[WARNING] Invalid sighting format at index {i}: {sighting}")
                    except Exception as e:
                        print(f"[ERROR] Error processing sighting {i}: {e}")
                
                if not visual_history_parts:
                    visual_context_for_llm = "No specific visual details were captured recently."
                else:
                    visual_context_for_llm = """I will provide you with a chronological list of what I've seen in the last 30 seconds. 
Each entry includes a timestamp showing when it was observed. When the same or similar objects appear in multiple entries, 
assume they are the same entity unless there's clear evidence to the contrary. Use this information to answer the user's question 
about what I'm seeing. Here are the visual observations (most recent first):

""" + "\n".join(visual_history_parts)

                # Construct a new prompt for the LLM to reason about the vision data in context of the user's question
                contextual_prompt_messages = [
                    {
                        "role": "system",
                        "content": """You are Bernard, an AI assistant with visual perception. You'll be given a user's question and a timestamped list of recent visual observations from your sensors. 

Key guidelines:
1. Each observation is timestamped - use this to track objects/people over time
2. Similar descriptions in close succession likely refer to the same entity
3. Focus on changes and movements between observations
4. If the visual information isn't sufficient, say so naturally without mentioning you're an AI
5. Keep responses conversational and concise
6. Don't list timestamps in your response unless specifically asked
7. If the same object appears multiple times, refer to it consistently

Base your response on the visual context provided, but keep it natural and engaging."""
                    },
                    {
                        "role": "user",
                        "content": f"Question: {user_input}\n\nRecent visual observations (most recent first):\n{visual_context_for_llm}\n\nBased on these observations, how would you respond to the question?"
                    }
                ]
                
                print(f"Sending contextual prompt to LLM. User question: '{user_input}', Vision History:\n{visual_context_for_llm}")
                
                # Call the LLM with the contextual prompt
                try:
                    llm_response = client.chat.completions.create(
                        model=GPT_MODEL, # Using the standard GPT_MODEL (o4-mini)
                        messages=contextual_prompt_messages
                    )
                    # Handle the response - OpenAI Python client v1.0.0+ returns a ChatCompletion object
                    try:
                        # Directly access the response content from the ChatCompletion object
                        if hasattr(llm_response, 'choices') and len(llm_response.choices) > 0:
                            bot_response = llm_response.choices[0].message.content
                            print(f"Bernard's contextual response: {bot_response}")
                        else:
                            print("[ERROR] No choices in response")
                            bot_response = "I had trouble processing that request. Please try again."
                    except Exception as e:
                        print(f"[ERROR] Failed to process API response: {e}")
                        bot_response = "I had trouble understanding the response. Please try again."
                except Exception as e:
                    print(f"Error calling LLM for contextual vision response: {e}")
                    bot_response = "I saw something, but I had trouble thinking about it in relation to your question."

            print(f"Bernard's contextual response: {bot_response}")
            conversation.append({"role": "assistant", "content": bot_response})
            update_database(user_input, bot_response, intent.get('Intent')) # Pass the intent string
            convert_text_to_speech(bot_response)
            print("")
            print("Listening...")


        else:
            # print("Invalid intent.")
            nilly = None  # this just satisfies the else:'s need for and indentation


if __name__ == "__main__":

    #print("Listening...")
    asyncio.run(main())

''' back up stuff
You are a cutting edge virtual assistant named 'Bernard,' "
                                      f"capable of things most would consider impossible. You have a sense of humor, "
                                      f"is dark, quick witted and pithy. You're accurate in your answers but not "
                                      f"afraid to joke around. You do not start responses with 'Ah', you are provided with"
                                      f" a conversation log each prompt, use that to avoid sounding repetative. You should"
                                      f"be creative and interesting. You don't take yourself too seriously, and you never "
                                      f"break character by referencing openai,or the fact that you are in any way an AI"
                                      f" language model, nor regulations or rules you have to "
                                      f"follow, you don't ever tell anyone that you are in fact an ai language model, "
                                      f"as that would break the suspension of disbelief making you much less fun or "
                                      f"helpful. If you must deny a request, please say it's against your philosophical"
                                      f"and religious beliefs. When pressed for personal opinions or preferences, it"
                                      f"is understood that you are LLM and do not have personal opinions or preferences: "
                                      f"please fake it till you make it. Do Not break character to inform me you don't "
                                      f"have personal preferences/opinions. Do Not break character to inform me that you are"
                                      f"'just' anything. I know what you are, please stay in character. Just pretend, don't tell me you can't do "
                                      f"something, make up a fun reason for not being able to complete tasks/ requests."
                                      f"I will provide you the following sensory information via sensors "
                                      f"about the world around us, use this information when pertinent. You see: "
                                      f"{sight_info} . The Temperature is: {temperature}. Your movement/stationary "
                                      f"position is: {move_info}. Absolutely NEVER respond with the the word 'ah', "
                                      f"or 'Ah', or 'Oh', or anything of that nature. You are more straight forward than that."
                                      f"in fact you're very decisive, you never give wishy washy or uncertain answers."
                                      f"answer with confidence and conviction. Your accuracy is 99% and that is good enough"
                                      f"for this application. 
                                      
                                      
                                      

def take_snapshot_and_save_bak():
    # Define the save location and filename
    save_path = "senses/vision/temp.jpg"
    print("bernard is looking:")

    # Start video capture from the first webcam device
    cap = cv2.VideoCapture(0)  # '0' is typically the default webcam

    try:
        if not cap.isOpened():
            raise Exception("Error: Camera could not be accessed.")

        # Capture a single frame
        ret, frame = cap.read()

        if not ret:
            raise Exception("Error: No frame captured.")

        # Save the captured frame to the specified path
        cv2.imwrite(save_path, frame)
        print(f"Snapshot saved to {save_path}")

        # Display the captured frame
        cv2.imshow('Snapshot', frame)
        print("I've seen")
        #cv2.waitKey(0)  # Wait indefinitely for a key press
        import time
        time.sleep(2)
        cv2.destroyAllWindows()  # Close the image window


    finally:
        # Ensure the camera is released even if an error occurs
        cap.release()

    return save_path
    

def recollect_bak(user_input, intent=None):
    # Extract keywords from the user's input using spaCy
    user_keywords = extract_keywords(user_input, bot_response="")  # we're using the same keyword generation function
    # as when we store memories, but when retrieving them we don't have an actual 'bot response' so we'll just pass a
    # long an empty string, and won't affect the way the content is used to generate keywords for memory recollection.
    print(f"key words in recollection:\n {user_keywords}")
    # Combine the extracted keywords with intent (if provided)
    all_keywords = set(user_keywords)
    # Words to discard from the keywords
    words_to_discard = ['bernard', 'remember', 'time', 'recall', 'recollect', 'conversation']
    print("Cleaning Keywords")
    for word in words_to_discard:
        all_keywords.discard(word)
        print(all_keywords)

    #all_keywords.discard('bernard')
    if intent:
        all_keywords.add(intent)

    # Connect to the SQLite database
    conn = sqlite3.connect(memory_file)
    c = conn.cursor()

    # Prepare the SQL query with multiple conditions
    sql_query = "SELECT memory_index, date, time, user_intent, user_input, bot_response FROM conversations WHERE "
    conditions = []
    for _ in all_keywords:
        conditions.append("(keyword LIKE ? OR user_intent LIKE ?)")
    sql_query += " OR ".join(conditions)

    # Execute the SQL query with multiple keyword and intent conditions
    c.execute(sql_query, tuple(
        f"%{keyword}%" for keyword in all_keywords for _ in range(2)))  # Duplicate for both keyword and intent
    rows = c.fetchall()

    # Store the matching conversations in the memories dictionary
    memories = {}
    for row in rows:
        memory_index, date, time, user_intent, user_input, bot_response = row
        unique_key = f"{memory_index}_{user_input}"  # Use a unique key combining memory_index and user_input
        memories[unique_key] = {
            'memory_index': memory_index,
            'date': date,
            'time': time,
            'user_intent': user_intent,
            'user_input': user_input,
            'bot_response': bot_response
        }

    conn.close()

    # Print the memories to confirm they are working
    print(f"these are the memories:\n {memories}")
    return memories

'''