import os
import json
import requests
import boto3
from pydub import AudioSegment
from pydub.playback import play
from dotenv import load_dotenv
from eventregistry import EventRegistry, QueryArticlesIter, QueryItems
from datetime import datetime
import openai
import textwrap
import random
from openai import OpenAI

# Load environment variables from the .env file
load_dotenv("config.env")
# Access the OpenAI key from the environment variable
openai.api_key = os.environ.get("OpenAiKey")
# Load environment variables from the .env file
client = OpenAI()

# Access the OpenAI key from the environment variable
api_key = os.environ.get("news_api_key")
# Set up AWS Polly client
polly_client = boto3.client("polly", region_name="us-west-2")

# Function to convert text to speech using AWS Polly

def convert_text_to_speech(text):
    response = polly_client.synthesize_speech(
        Text=text,
        OutputFormat="mp3",
        VoiceId="Matthew"
    )

    audio_stream = response["AudioStream"].read()

    # Save the synthesized speech as an MP3 file
    with open("news_update.mp3", "wb") as file:
        file.write(audio_stream)

    # Load the audio file using PyDub
    audio = AudioSegment.from_mp3("news_update.mp3")

    # Play the audio
    play(audio)

    # Delete the MP3 file
    os.remove("news_update.mp3")

# Function to fetch news updates from the News API





def fetch_articles(api_key):
    er = EventRegistry(apiKey=api_key)

    # URIs for major categories
    business_uri = er.getCategoryUri("business")
    tech_uri = er.getCategoryUri("tech")
    entertainment_uri = er.getCategoryUri("entertainment")
    health_uri = er.getCategoryUri("health")
    science_uri = er.getCategoryUri("science")
    politics_uri = er.getCategoryUri("politics")

    # Query for articles in English from the USA, excluding sports-related articles
    q = QueryArticlesIter(
        locationUri=er.getLocationUri("United States"),
        lang="eng",
        categoryUri=QueryItems.OR([business_uri, tech_uri, entertainment_uri, health_uri, science_uri, politics_uri]),
        ignoreKeywords=QueryItems.OR(['sports', 'sport'])
    )

    articles = []
    for art in q.execQuery(er, sortBy="date", maxItems=25):  # Fetch top 25 articles
        # Check if article with the same title is already in the list
        if art['title'] not in [a['title'] for a in articles]:
            articles.append(art)

    # Select 5 random articles from the top 25 articles
    random_articles = random.sample(articles, 5)

    return random_articles




def chat_completion_request(user_input):

    response = client.chat.completions.create(
        model="o4-mini",  # Use o4-mini model
        messages=[
            {
                "role": "system",
                "content": "You are a useful assistant."
            },
            {
                "role": "user",
                "content": f"{user_input}"
            }
        ]
    )

    # Get the response content
    response_content = response.choices[0].message.content#"choices"][0]["message"]["content"]

    # Add line breaks every 120 characters or at the nearest space to 120 characters
    wrapped_response_content = textwrap.fill(response_content, width=120)

    return response_content # wrapped_response_content

def chat_completion_request_bak(user_input):
    # This is the backup implementation using the older API format
    # It's kept for reference but not actively used
    response = openai.ChatCompletion.create(
        model="o4-mini",
        messages=[
            {
                "role": "system",
                "content": "You are a useful assistant."
            },
            {
                "role": "user",
                "content": f"{user_input}"
            }
        ]
    )
    return response["choices"][0]["message"]["content"]
def main():
    try:
        # Fetch the latest news updates
        news_updates = fetch_articles(api_key)
        
        # Check if we got any news updates
        if not news_updates or len(news_updates) == 0:
            fallback_message = "I'm sorry, I couldn't fetch any news articles at this time. Please try again later."
            print(fallback_message)
            return fallback_message
        
        all_headlines = []
        # Process each news update
        for news_update in news_updates:
            try:
                date = datetime.strptime(news_update["date"], '%Y-%m-%d')  # Convert date string to datetime object
                url = news_update["url"]
                date_str = date.strftime("%Y-%m-%d")  # Format date as string
                description = chat_completion_request(f"please summarize the following news article in a few sentences: '{news_update['body']}'")
                from time import sleep
                sleep(1)
                print("*****************************************************************************************************")
                print(f"Date: {date_str} -'{news_update['title']}'")
                print("-----------------------------------------------------------------------------------------------------")
                wrapped_description = textwrap.fill(description, width=120)
                print(wrapped_description)
                print("_____________________________________________________________________________________________________")
                print("")
                print("")

                headline = f"'{news_update['title']}' {description}"
                all_headlines.append(headline)
                # convert_text_to_speech(headline)  # Uncomment this line if you want speech output
            except Exception as e:
                print(f"Error processing news article: {e}")
                continue
        
        # Return a summary of all headlines
        if all_headlines:
            return "\n\n".join(all_headlines)
        else:
            return "I'm sorry, I couldn't process any news articles at this time. Please try again later."
    
    except Exception as e:
        error_message = f"Error fetching news: {e}\nPlease make sure your news_api_key is valid in config.env"
        print(error_message)
        return error_message
if __name__ == "__main__":

    main()