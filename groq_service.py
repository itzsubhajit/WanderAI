
from groq import Groq

MODEL_NAME = "openai/gpt-oss-20b"


def generate_travel_response(prompt, api_key):

    client = Groq(api_key=api_key)

    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": """
                You are WanderAI, an intelligent AI travel planner.

                Your job is to generate personalized travel plans.

                Follow the user's travel preferences and the
                real-world place information supplied to you.

                Return valid JSON only.

                Never invent verified opening hours, prices,
                restaurant availability or travel durations.

                Clearly distinguish estimates from verified data.
                """
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        response_format={
            "type": "json_object"
        },
        max_completion_tokens=6000
    )

    result = response.choices[0].message.content

    if not result:
        raise ValueError("Groq returned an empty response.")

    return result.strip()
