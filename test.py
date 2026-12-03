import os
import openai
from dotenv import load_dotenv

load_dotenv()

openai.api_key = os.getenv("MTUO_API_KEY")

if not openai.api_key:
    print("Error: Environment variable MTUO_API_KEY not set.")
    exit()


# Set the custom API base URL from the mtuo.ai documentation
openai.base_url = "https://api.mtuo.ai/v1/"

# A list to store the conversation history
messages = [
    {
        "role": "system",
        "content": "You are a helpful assistant. Keep your responses brief and concise.",
    }
]

print("Type 'quit' to exit the chat.")
# Main conversational loop
while True:
    try:
        user_input = input("You: ")
        if user_input.lower() == "quit":
            break

        # Append the user's message to the history
        messages.append({"role": "user", "content": user_input})

        # Make the API call to mtuo.ai
        response = openai.chat.completions.create(
            model="chatgpt-4o-latest",  
            messages=messages,
        )

        # Get the assistant's message and print it
        assistant_message = response.choices[0].message.content
        print(f"Assistant: {assistant_message}")

        # Append the assistant's message to the history for context
        messages.append({"role": "assistant", "content": assistant_message})

    except openai.OpenAIError as e:
        print(f"An API error occurred: {e}")
        break