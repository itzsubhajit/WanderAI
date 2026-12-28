
import json
import re

from groq import Groq


MODEL_NAME = "openai/gpt-oss-20b"


def clean_json_response(response):

    response = response.strip()

    response = re.sub(
        r"^```(?:json)?\s*",
        "",
        response,
        flags=re.IGNORECASE
    )

    response = re.sub(
        r"\s*```$",
        "",
        response
    )

    start = response.find("{")
    end = response.rfind("}")

    if start == -1 or end == -1:
        raise ValueError(
            "The chatbot did not return a valid JSON object."
        )

    return response[start:end + 1]


def build_trip_context(
    trip,
    current_plan,
    place_data,
    weather_data,
    route_data
):

    attractions = place_data.get(
        "attractions", []
    ) if place_data else []

    restaurants = place_data.get(
        "restaurants", []
    ) if place_data else []

    attraction_list = [
        {
            "name": item["name"],
            "address": item["address"],
            "latitude": item["latitude"],
            "longitude": item["longitude"]
        }
        for item in attractions[:25]
    ]

    restaurant_list = [
        {
            "name": item["name"],
            "address": item["address"],
            "cuisine": item.get("cuisine", "")
        }
        for item in restaurants[:15]
    ]

    weather_summary = None

    if weather_data and weather_data.get("available"):

        weather_summary = weather_data.get(
            "forecast", []
        )

    route_summary = {}

    if route_data:

        for day, route in route_data.items():

            if route.get("available"):

                route_summary[day] = {
                    "distance_km": route.get("distance_km"),
                    "duration_minutes": route.get("duration_minutes"),
                    "ordered_places": [
                        place["name"]
                        for place in route.get("ordered_places", [])
                    ]
                }

    context = {
        "trip_details": {
            "destination": trip["destination"],
            "start_date": str(trip["start_date"]),
            "end_date": str(trip["end_date"]),
            "duration": trip["duration"],
            "budget_inr": trip["budget"],
            "travellers": trip["travellers"],
            "interests": trip["travel_styles"],
            "food_preference": trip["food_preference"],
            "travel_pace": trip["travel_pace"]
        },

        "current_itinerary": current_plan,

        "verified_place_provider_listings": attraction_list,

        "nearby_restaurant_listings": restaurant_list,

        "available_weather_forecast": weather_summary,

        "available_route_information": route_summary
    }

    return context


def generate_chat_response(
    user_message,
    api_key,
    trip,
    current_plan,
    conversation_history,
    place_data=None,
    weather_data=None,
    route_data=None
):

    client = Groq(
        api_key=api_key
    )

    context = build_trip_context(
        trip,
        current_plan,
        place_data or {},
        weather_data,
        route_data
    )

    context_json = json.dumps(
        context,
        ensure_ascii=False,
        default=str
    )

    system_prompt = """
You are WanderAI, an intelligent personal travel assistant.

You are helping a user who already has a generated travel itinerary.

Your responsibilities:

1. Answer questions about the current trip.
2. Suggest suitable activities.
3. Explain attractions and local food.
4. Explain available weather and route information.
5. Help users manage their travel budget.
6. Modify the existing travel itinerary when requested.

You will receive the current trip information, itinerary,
available places, restaurants, weather and route information.

IMPORTANT RULES:

- Always consider the current trip information.
- Do not ask the user to repeat information already provided.
- Do not invent verified opening hours or live availability.
- Do not claim that estimated prices are verified.
- Do not invent restaurant menus or confirmed food availability.
- Clearly distinguish actual provider listings from AI suggestions.
- Keep recommendations relevant to the destination.
- Respect the user's food preference and budget.
- Do not silently change the destination or travel dates.
- Do not modify the itinerary unless the user requests a change.
- Do not invent weather forecasts when none are available.
- Do not claim live traffic information from an approximate route.

OUTPUT FORMAT:

You MUST return one valid JSON object.

It must follow this structure:

{
    "message": "Your conversational response",

    "plan_updated": false,

    "updated_plan": null
}

WHEN THE USER ONLY ASKS A QUESTION:

- Answer in the message field.
- Set plan_updated to false.
- Set updated_plan to null.

WHEN THE USER REQUESTS AN ITINERARY CHANGE:

- Set plan_updated to true.
- Return the COMPLETE updated itinerary in updated_plan.
- Preserve every required itinerary field.
- Include every requested trip day.
- Use sequential day numbers starting from 1.
- Do not remove unaffected days.
- Preserve the destination and trip duration.
- Update costs when the changes affect expenses.
- Keep all estimated costs non-negative.
- Keep the budget categories reasonably consistent.
- Respect existing food preferences.
- Preserve the original structure.

The updated_plan must use this structure:

{
    "destination": "Destination name",
    "trip_summary": "Updated trip summary",

    "days": [
        {
            "day": 1,
            "theme": "Day theme",

            "activities": [
                {
                    "time_of_day": "Morning",
                    "place_name": "Attraction name",
                    "description": "Activity description",
                    "estimated_duration": "2 hours",
                    "estimated_cost_inr": 100,
                    "category": "Historical"
                }
            ]
        }
    ],

    "food_recommendations": [
        {
            "name": "Food name",
            "description": "Description",
            "meal_type": "Breakfast",
            "estimated_price_inr": 100,
            "where_to_try": "Suggested area"
        }
    ],

    "budget_breakdown": {
        "accommodation": 0,
        "food": 0,
        "local_transport": 0,
        "activities": 0,
        "miscellaneous": 0,
        "total_estimated": 0
    },

    "travel_tips": [
        "Travel tip"
    ]
}

ADDITIONAL INSTRUCTIONS:

- For an updated itinerary, the number of days MUST match
  the duration supplied in the trip details.
- Never return only the changed day.
- Always return the complete updated_plan.
- If the user asks to modify only Day 2, preserve all
  unaffected days.
- If the request is ambiguous, ask a clarification in
  the message and do not modify the plan.
- If an unavailable or unsafe request cannot be fulfilled,
  explain this in the message and do not modify the plan.

Return JSON only. Do not use markdown code fences.
"""

    messages = [
        {
            "role": "system",
            "content": system_prompt
        },

        {
            "role": "user",
            "content": (
                "CURRENT TRIP CONTEXT:\n"
                + context_json
            )
        }
    ]

    for item in conversation_history[-8:]:

        if item.get("role") in ["user", "assistant"]:

            messages.append({
                "role": item["role"],
                "content": item["content"]
            })

    messages.append({
        "role": "user",
        "content": user_message
    })

    response = client.chat.completions.create(
        model=MODEL_NAME,

        messages=messages,

        response_format={
            "type": "json_object"
        },

        max_completion_tokens=7000
    )

    result = response.choices[0].message.content

    if not result:

        raise ValueError(
            "The AI assistant returned an empty response."
        )

    parsed_result = json.loads(
        clean_json_response(result)
    )

    if not isinstance(parsed_result, dict):

        raise ValueError(
            "The AI assistant returned an invalid response."
        )

    if not isinstance(
        parsed_result.get("message"),
        str
    ):

        raise ValueError(
            "The chatbot response is missing its message."
        )

    if not isinstance(
        parsed_result.get("plan_updated"),
        bool
    ):

        raise ValueError(
            "The chatbot response has an invalid update status."
        )

    if parsed_result["plan_updated"]:

        if not isinstance(
            parsed_result.get("updated_plan"),
            dict
        ):

            raise ValueError(
                "The updated itinerary was not returned correctly."
            )

    else:

        parsed_result["updated_plan"] = None

    return parsed_result
