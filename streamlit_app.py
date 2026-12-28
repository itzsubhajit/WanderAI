
import html
import json
import re
import time

from datetime import date, timedelta

import pandas as pd
import requests
import pydeck as pdk
import streamlit as st

from pydantic import ValidationError

from services.groq_service import generate_travel_response
from services.itinerary_service import validate_itinerary
from services.places_service import get_destination_places
from services.routing_service import optimize_route
from services.weather_service import get_weather_forecast
from services.chat_service import generate_chat_response

from services.database_service import (
    initialize_database,
    register_user,
    authenticate_user,
    save_trip,
    get_user_trips,
    load_trip,
    delete_trip,
    save_chat_message,
    get_chat_messages,
    clear_chat_messages
)


st.set_page_config(
    page_title="WanderAI | AI Tour Planner",
    page_icon="🧭",
    layout="wide"
)


initialize_database()


SESSION_DEFAULTS = {
    "auth_user": None,
    "trip_request": None,
    "ai_plan": None,
    "ai_raw": None,
    "place_data": None,
    "route_data": None,
    "weather_data": None,
    "chat_messages": [],
    "current_trip_id": None
}

for key, value in SESSION_DEFAULTS.items():

    if key not in st.session_state:
        st.session_state[key] = value


def clear_current_trip():

    st.session_state.trip_request = None
    st.session_state.ai_plan = None
    st.session_state.ai_raw = None
    st.session_state.place_data = None
    st.session_state.route_data = None
    st.session_state.weather_data = None
    st.session_state.chat_messages = []
    st.session_state.current_trip_id = None


def restore_saved_trip(record):

    trip_request = record["trip_request"]

    trip_request["start_date"] = date.fromisoformat(
        trip_request["start_date"]
    )

    trip_request["end_date"] = date.fromisoformat(
        trip_request["end_date"]
    )

    st.session_state.trip_request = trip_request
    st.session_state.ai_plan = record["itinerary"]
    st.session_state.ai_raw = None
    st.session_state.place_data = record["place_data"] or None
    st.session_state.route_data = record["route_data"] or None
    st.session_state.weather_data = record["weather_data"] or None
    st.session_state.current_trip_id = record["id"]

    st.session_state.chat_messages = get_chat_messages(
        st.session_state.auth_user["id"],
        record["id"]
    )


def save_current_trip():

    user = st.session_state.auth_user
    trip = st.session_state.trip_request
    plan = st.session_state.ai_plan

    if not user or not trip or not plan:
        return

    trip_id = save_trip(
        user_id=user["id"],
        trip_id=st.session_state.current_trip_id,
        trip_request=trip,
        itinerary=plan,
        place_data=st.session_state.place_data,
        route_data=st.session_state.route_data,
        weather_data=st.session_state.weather_data
    )

    st.session_state.current_trip_id = trip_id


def render_authentication():

    st.title("🧭 Welcome to WanderAI")

    st.subheader(
        "Your personal AI-powered travel planner"
    )

    st.write(
        "Create an account or log in to save your "
        "travel plans and conversations."
    )

    st.divider()

    login_tab, register_tab = st.tabs(
        ["🔐 Login", "📝 Create Account"]
    )

    with login_tab:

        st.subheader("Login to your account")

        with st.form("login_form"):

            login_username = st.text_input(
                "Username",
                key="login_username"
            )

            login_password = st.text_input(
                "Password",
                type="password",
                key="login_password"
            )

            login_submitted = st.form_submit_button(
                "Login",
                use_container_width=True
            )

        if login_submitted:

            if not login_username or not login_password:

                st.error(
                    "Please enter both your username and password."
                )

            else:

                user = authenticate_user(
                    login_username,
                    login_password
                )

                if user:

                    st.session_state.auth_user = user

                    st.success(
                        "Login successful!"
                    )

                    st.rerun()

                else:

                    st.error(
                        "Incorrect username or password."
                    )

    with register_tab:

        st.subheader("Create a new account")

        st.write(
            "Choose a username and a strong password."
        )

        with st.form("register_form"):

            new_username = st.text_input(
                "Choose a username",
                key="register_username"
            )

            new_password = st.text_input(
                "Create a password",
                type="password",
                key="register_password"
            )

            confirm_password = st.text_input(
                "Confirm password",
                type="password",
                key="confirm_password"
            )

            register_submitted = st.form_submit_button(
                "Create Account",
                use_container_width=True
            )

        if register_submitted:

            if new_password != confirm_password:

                st.error(
                    "Passwords do not match."
                )

            else:

                try:

                    user = register_user(
                        new_username,
                        new_password
                    )

                    st.session_state.auth_user = user

                    st.success(
                        "Your account has been created successfully!"
                    )

                    st.rerun()

                except ValueError as error:

                    st.error(str(error))


@st.cache_data(ttl=86400, show_spinner=False)
def get_cached_destination_places(destination, api_key):

    return get_destination_places(
        destination,
        api_key
    )


@st.cache_data(ttl=86400, show_spinner=False)
def get_cached_route(places):

    return optimize_route(places)


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_weather(
    latitude,
    longitude,
    start_date,
    end_date
):

    return get_weather_forecast(
        latitude,
        longitude,
        date.fromisoformat(start_date),
        date.fromisoformat(end_date)
    )


@st.cache_data(ttl=86400, show_spinner=False)
def search_commons_image(search_query):

    url = "https://commons.wikimedia.org/w/api.php"

    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": search_query,
        "gsrnamespace": 6,
        "gsrlimit": 5,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 900
    }

    headers = {
        "User-Agent": "WanderAI/1.0 (Educational Travel Planner)"
    }

    try:

        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=20
        )

        response.raise_for_status()

        data = response.json()

        pages = data.get(
            "query", {}
        ).get(
            "pages", {}
        )

        for page in pages.values():

            image_info_list = page.get(
                "imageinfo", []
            )

            if not image_info_list:
                continue

            image_info = image_info_list[0]

            if not image_info.get("mime", "").startswith("image/"):
                continue

            image_url = (
                image_info.get("thumburl")
                or image_info.get("url")
            )

            if not image_url:
                continue

            metadata = image_info.get(
                "extmetadata", {}
            )

            artist = clean_metadata(
                metadata.get("Artist", {}).get(
                    "value",
                    "Not specified"
                )
            )

            license_name = clean_metadata(
                metadata.get("LicenseShortName", {}).get(
                    "value",
                    "See original source"
                )
            )

            license_url = metadata.get(
                "LicenseUrl", {}
            ).get("value", "")

            return {
                "image_url": image_url,
                "artist": artist,
                "license": license_name,
                "license_url": license_url,
                "source_url": image_info.get(
                    "descriptionurl", ""
                )
            }

    except (requests.RequestException, ValueError, KeyError):

        return None

    return None


def clean_metadata(value):

    value = re.sub(
        r"<[^>]+>",
        " ",
        str(value)
    )

    value = html.unescape(value)

    return re.sub(
        r"\s+",
        " ",
        value
    ).strip()


def show_image(search_query):

    image = search_commons_image(search_query)

    if image:

        st.image(
            image["image_url"],
            use_container_width=True
        )

        st.caption(
            f"Photo: {image['artist']} | "
            f"License: {image['license']}"
        )

        if image["source_url"]:

            st.markdown(
                f"[View original image and attribution]({image['source_url']})"
            )

        if image["license_url"]:

            st.caption(
                f"License information: {image['license_url']}"
            )

    else:

        st.info(
            "No suitable photograph was found."
        )


def money(value):

    try:
        return f"₹{float(value):,.0f}"

    except (ValueError, TypeError):
        return "Not available"


def normalize_name(value):

    return re.sub(
        r"[^a-z0-9]",
        "",
        str(value).lower()
    )


def find_place_match(place_name, places):

    normalized = normalize_name(place_name)

    for place in places:

        if normalize_name(place["name"]) == normalized:
            return place

    return None


def get_trip_prompt(trip, place_data):

    attractions = place_data.get(
        "attractions", []
    )

    restaurants = place_data.get(
        "restaurants", []
    )

    attraction_context = [
        {
            "name": item["name"],
            "address": item["address"],
            "categories": item["categories"],
            "latitude": item["latitude"],
            "longitude": item["longitude"]
        }
        for item in attractions[:35]
    ]

    restaurant_context = [
        {
            "name": item["name"],
            "address": item["address"],
            "categories": item["categories"],
            "cuisine": item["cuisine"]
        }
        for item in restaurants[:25]
    ]

    context_json = json.dumps(
        {
            "destination_location": place_data.get("location"),
            "nearby_attraction_listings": attraction_context,
            "nearby_food_venue_listings": restaurant_context
        },
        ensure_ascii=False,
        indent=2
    )

    return f"""
Create a detailed personalized travel itinerary.

DESTINATION: {trip['destination']}
START DATE: {trip['start_date']}
END DATE: {trip['end_date']}
DURATION: {trip['duration']} days
TOTAL GROUP BUDGET: INR {trip['budget']}
NUMBER OF TRAVELLERS: {trip['travellers']}
INTERESTS: {trip['travel_styles']}
FOOD PREFERENCE: {trip['food_preference']}
TRAVEL PACE: {trip['travel_pace']}

REAL-WORLD PLACE INFORMATION:

{context_json}

Return ONLY valid JSON with these fields:

{{
    "destination": "Destination name",
    "trip_summary": "Trip summary",

    "days": [
        {{
            "day": 1,
            "theme": "Day theme",
            "activities": [
                {{
                    "time_of_day": "Morning",
                    "place_name": "Attraction name",
                    "description": "Activity description",
                    "estimated_duration": "2 hours",
                    "estimated_cost_inr": 100,
                    "category": "Historical"
                }}
            ]
        }}
    ],

    "food_recommendations": [
        {{
            "name": "Regional food name",
            "description": "Food description",
            "meal_type": "Breakfast",
            "estimated_price_inr": 100,
            "where_to_try": "Suggested local area"
        }}
    ],

    "budget_breakdown": {{
        "accommodation": 0,
        "food": 0,
        "local_transport": 0,
        "activities": 0,
        "miscellaneous": 0,
        "total_estimated": 0
    }},

    "travel_tips": [
        "Travel tip"
    ]
}}

IMPORTANT:

1. Generate exactly {trip['duration']} days.
2. Use sequential day numbers starting from 1.
3. Include morning, afternoon and evening activities.
4. Prefer attractions from the supplied place listings.
5. Preserve exact names of listed attractions.
6. Do not invent verified addresses or opening hours.
7. Respect the user's food preference.
8. Do not claim a restaurant serves an unverified dish.
9. All costs must be non-negative.
10. Budget values represent the entire group.
11. Consider the user's budget and travel pace.
12. Generate 4 to 6 regional food recommendations.
13. Return valid JSON only.
"""


def display_itinerary(plan, destination, attractions):

    days = plan.get("days", [])

    for day in sorted(
        days,
        key=lambda item: item["day"]
    ):

        st.markdown(
            f"### Day {day['day']} – {day['theme']}"
        )

        for activity in day.get("activities", []):

            place_name = activity.get(
                "place_name",
                "Recommended activity"
            )

            match = find_place_match(
                place_name,
                attractions
            )

            with st.container(border=True):

                col1, col2 = st.columns([1, 2])

                with col1:

                    show_image(
                        f"{place_name} {destination} landmark"
                    )

                with col2:

                    st.markdown(
                        f"#### 📍 {place_name}"
                    )

                    st.write(
                        f"**Time:** {activity.get('time_of_day', 'Flexible')}"
                    )

                    st.write(
                        activity.get(
                            "description",
                            "Explore this attraction."
                        )
                    )

                    st.caption(
                        f"Duration: {activity.get('estimated_duration', 'Not specified')}"
                    )

                    st.caption(
                        f"Estimated cost: "
                        f"{money(activity.get('estimated_cost_inr'))}"
                    )

                    if match:

                        st.success(
                            "Matched with a real-world place listing."
                        )

                        st.caption(
                            match["address"]
                        )

                        map_url = (
                            "https://www.openstreetmap.org/"
                            f"?mlat={match['latitude']}"
                            f"&mlon={match['longitude']}"
                            f"#map=17/{match['latitude']}/{match['longitude']}"
                        )

                        st.markdown(
                            f"[View on OpenStreetMap]({map_url})"
                        )

                    else:

                        st.warning(
                            "This AI suggestion was not matched "
                            "with the retrieved attraction listings."
                        )

        st.divider()


def display_places_and_map(place_data, destination):

    attractions = place_data.get(
        "attractions", []
    )

    restaurants = place_data.get(
        "restaurants", []
    )

    if not attractions:

        st.warning(
            "No mapped tourist attractions were retrieved."
        )

        return

    map_data = pd.DataFrame([
        {
            "latitude": item["latitude"],
            "longitude": item["longitude"]
        }
        for item in attractions + restaurants
    ])

    st.subheader(
        f"🗺️ Explore {destination}"
    )

    st.map(map_data)

    st.caption(
        "Place listings: Geoapify. "
        "OpenStreetMap-derived records require contributor attribution."
    )

    st.markdown(
        "[OpenStreetMap copyright](https://www.openstreetmap.org/copyright)"
    )

    st.divider()

    st.subheader(
        "📍 Tourist Attractions"
    )

    columns = st.columns(2)

    for index, place in enumerate(attractions[:12]):

        with columns[index % 2]:

            with st.container(border=True):

                show_image(
                    f"{place['name']} {destination} tourist attraction"
                )

                st.markdown(
                    f"### {place['name']}"
                )

                st.write(
                    place["address"]
                )

                map_url = (
                    "https://www.openstreetmap.org/"
                    f"?mlat={place['latitude']}"
                    f"&mlon={place['longitude']}"
                    f"#map=17/{place['latitude']}/{place['longitude']}"
                )

                st.markdown(
                    f"[View on map]({map_url})"
                )

                if place["website"]:

                    st.markdown(
                        f"[Listed website]({place['website']})"
                    )


def display_food_recommendations(
    food_items,
    restaurants,
    destination
):

    st.subheader(
        f"🍛 Famous Food of {destination}"
    )

    if not food_items:

        st.info(
            "No food recommendations were generated."
        )

    columns = st.columns(2)

    for index, food in enumerate(food_items):

        with columns[index % 2]:

            with st.container(border=True):

                food_name = food.get(
                    "name",
                    "Local specialty"
                )

                show_image(
                    f"{food_name} {destination} traditional food"
                )

                st.markdown(
                    f"### 🍽️ {food_name}"
                )

                st.write(
                    food.get(
                        "description",
                        "A regional food specialty."
                    )
                )

                st.caption(
                    f"Meal: {food.get('meal_type', 'Anytime')}"
                )

                st.caption(
                    f"Estimated price: "
                    f"{money(food.get('estimated_price_inr'))}"
                )

                st.caption(
                    f"Suggested area: {food.get('where_to_try', 'Local food markets')}"
                )

    st.divider()

    st.subheader(
        "🍴 Nearby Food Venues"
    )

    if not restaurants:

        st.info(
            "No nearby food venues were retrieved."
        )

        return

    columns = st.columns(2)

    for index, restaurant in enumerate(restaurants[:8]):

        with columns[index % 2]:

            with st.container(border=True):

                show_image(
                    f"{restaurant['name']} {destination} restaurant"
                )

                st.markdown(
                    f"#### {restaurant['name']}"
                )

                st.write(
                    restaurant["address"]
                )

                if restaurant["cuisine"]:

                    st.caption(
                        f"Listed cuisine: {restaurant['cuisine']}"
                    )

                if restaurant["opening_hours"]:

                    st.caption(
                        f"Listed hours: {restaurant['opening_hours']}"
                    )

                map_url = (
                    "https://www.openstreetmap.org/"
                    f"?mlat={restaurant['latitude']}"
                    f"&mlon={restaurant['longitude']}"
                    f"#map=17/{restaurant['latitude']}/{restaurant['longitude']}"
                )

                st.markdown(
                    f"[View on map]({map_url})"
                )


def display_budget(plan, user_budget):

    budget = plan.get(
        "budget_breakdown", {}
    )

    budget_items = {
        "Accommodation": budget.get("accommodation", 0),
        "Food": budget.get("food", 0),
        "Local Transport": budget.get("local_transport", 0),
        "Activities": budget.get("activities", 0),
        "Miscellaneous": budget.get("miscellaneous", 0)
    }

    calculated_total = sum(
        value
        for value in budget_items.values()
        if isinstance(value, (int, float))
    )

    ai_total = budget.get("total_estimated")

    st.metric(
        "Calculated Estimated Expense",
        money(calculated_total)
    )

    if isinstance(ai_total, (int, float)):

        if abs(ai_total - calculated_total) > max(
            100,
            calculated_total * 0.1
        ):

            st.warning(
                "The AI total differs from the calculated "
                "sum of expense categories."
            )

    chart_data = pd.DataFrame(
        {"Estimated expense": list(budget_items.values())},
        index=list(budget_items.keys())
    )

    st.bar_chart(chart_data)

    for category, value in budget_items.items():

        st.write(
            f"**{category}:** {money(value)}"
        )

    st.divider()

    st.write(
        f"**Your available budget:** {money(user_budget)}"
    )

    if calculated_total > user_budget:

        st.warning(
            f"Estimated expenses exceed the budget by "
            f"{money(calculated_total - user_budget)}."
        )

    else:

        st.success(
            f"Estimated remaining budget: "
            f"{money(user_budget - calculated_total)}."
        )


def match_day_attractions(day, attractions):

    matched = []

    seen = set()

    for activity in day.get("activities", []):

        place = find_place_match(
            activity.get("place_name", ""),
            attractions
        )

        if not place:
            continue

        key = (
            place.get("place_id")
            or f"{place['latitude']}_{place['longitude']}"
        )

        if key not in seen:

            seen.add(key)
            matched.append(place)

    return matched


def calculate_all_daily_routes(plan, attractions):

    results = {}

    route_days = [
        day for day in plan.get("days", [])
        if len(match_day_attractions(day, attractions)) >= 2
    ]

    for index, day in enumerate(route_days):

        if index > 0:
            time.sleep(1.1)

        matched_places = match_day_attractions(
            day,
            attractions
        )

        results[str(day["day"])] = get_cached_route(
            matched_places
        )

    for day in plan.get("days", []):

        key = str(day["day"])

        if key not in results:

            results[key] = {
                "available": False,
                "message": (
                    "At least two mapped itinerary attractions "
                    "are required to calculate a route."
                )
            }

    return results


def display_route_map(route):

    stops = route.get(
        "ordered_places", []
    )

    geometry = route.get(
        "geometry", []
    )

    if not stops or not geometry:

        st.warning(
            "Route map information is unavailable."
        )

        return

    path_layer = pdk.Layer(
        "PathLayer",
        data=[{"path": geometry}],
        get_path="path",
        get_color=[35, 110, 220],
        get_width=5,
        width_min_pixels=4,
        pickable=True
    )

    point_data = []

    for index, stop in enumerate(stops):

        point_data.append({
            "position": [
                stop["longitude"],
                stop["latitude"]
            ],
            "name": f"{index + 1}. {stop['name']}"
        })

    points_layer = pdk.Layer(
        "ScatterplotLayer",
        data=point_data,
        get_position="position",
        get_radius=75,
        get_fill_color=[230, 75, 65],
        radius_min_pixels=7,
        pickable=True
    )

    center_latitude = sum(
        stop["latitude"] for stop in stops
    ) / len(stops)

    center_longitude = sum(
        stop["longitude"] for stop in stops
    ) / len(stops)

    view_state = pdk.ViewState(
        latitude=center_latitude,
        longitude=center_longitude,
        zoom=11,
        pitch=35
    )

    deck = pdk.Deck(
        layers=[path_layer, points_layer],
        initial_view_state=view_state,
        map_style=(
            "https://basemaps.cartocdn.com/"
            "gl/positron-gl-style/style.json"
        ),
        tooltip={"text": "{name}"}
    )

    st.pydeck_chart(
        deck,
        use_container_width=True
    )


def display_route_results(route_data, plan):

    available_days = [
        str(day["day"])
        for day in plan.get("days", [])
        if route_data.get(
            str(day["day"]), {}
        ).get("available")
    ]

    if not available_days:

        st.info(
            "No valid daily routes are available yet."
        )

        for day in plan.get("days", []):

            result = route_data.get(
                str(day["day"]), {}
            )

            if not result.get("available"):

                st.caption(
                    f"Day {day['day']}: "
                    f"{result.get('message', 'Route unavailable')}"
                )

        return

    selected_day = st.selectbox(
        "Choose the day to view",
        available_days,
        format_func=lambda item: f"Day {item}"
    )

    route = route_data[selected_day]

    col1, col2 = st.columns(2)

    col1.metric(
        "Driving Distance",
        f"{route['distance_km']} km"
    )

    col2.metric(
        "Estimated Driving Time",
        f"{route['duration_minutes']} minutes"
    )

    st.caption(
        route["route_note"]
    )

    st.subheader(
        "Optimized Visiting Sequence"
    )

    for index, place in enumerate(
        route["ordered_places"],
        start=1
    ):

        st.write(
            f"**{index}. {place['name']}**"
        )

        st.caption(
            place["address"]
        )

    st.subheader(
        "🗺️ Daily Route Map"
    )

    display_route_map(route)

    if route.get("skipped_places"):

        st.warning(
            f"{len(route['skipped_places'])} stops were excluded "
            "because the prototype supports up to 10 route stops."
        )

    st.caption(
        "Approximate driving route without live traffic information."
    )


def display_weather(weather_data):

    if not weather_data:

        st.info(
            "Click Get Weather Forecast to retrieve weather information."
        )

        return

    if not weather_data.get("available"):

        st.warning(
            weather_data.get(
                "message",
                "Weather information is unavailable."
            )
        )

        return

    st.success(
        f"Forecast retrieved. Time zone: {weather_data['timezone']}"
    )

    forecast = weather_data.get(
        "forecast", []
    )

    if not forecast:

        st.info(
            "No forecast records are available."
        )

        return

    table_data = []

    for item in forecast:

        table_data.append({

            "Date": item["date"],
            "Weather": item["condition"],
            "Maximum °C": item["max_temperature"],
            "Minimum °C": item["min_temperature"],
            "Rain chance %": item["rain_probability"],
            "Rainfall mm": item["precipitation_mm"],
            "Maximum wind km/h": item["max_wind_speed"]

        })

    st.dataframe(
        pd.DataFrame(table_data),
        use_container_width=True,
        hide_index=True
    )

    st.subheader(
        "☂️ Daily Travel Suggestions"
    )

    for item in forecast:

        with st.container(border=True):

            st.markdown(
                f"**{item['date']} – {item['condition']}**"
            )

            st.write(
                item["suggestion"]
            )

    st.caption(
        "Forecasts are estimates and should be rechecked before travelling. "
        "Source: Open-Meteo."
    )


def generate_plan(trip):

    groq_key = st.secrets["GROQ_API_KEY"]

    geoapify_key = st.secrets.get(
        "GEOAPIFY_API_KEY",
        ""
    )

    place_data = {
        "location": None,
        "attractions": [],
        "restaurants": []
    }

    if geoapify_key:

        try:

            with st.spinner(
                "Finding real attractions and restaurants..."
            ):

                place_data = get_cached_destination_places(
                    trip["destination"],
                    geoapify_key
                )

            st.success(
                f"Found {len(place_data['attractions'])} attractions "
                f"and {len(place_data['restaurants'])} food venues."
            )

        except Exception as error:

            st.warning(
                "Live place information could not be retrieved. "
                "WanderAI will still attempt to create your itinerary."
            )

            st.caption(str(error))

    else:

        st.warning(
            "Geoapify API key is missing. "
            "Add GEOAPIFY_API_KEY to secrets.toml."
        )

    st.session_state.place_data = place_data

    prompt = get_trip_prompt(
        trip,
        place_data
    )

    with st.spinner(
        "WanderAI is generating your personalized itinerary..."
    ):

        raw_response = generate_travel_response(
            prompt,
            groq_key
        )

        validated_plan = validate_itinerary(
            raw_response,
            trip["duration"]
        )

        st.session_state.ai_raw = raw_response

        st.session_state.ai_plan = (
            validated_plan.model_dump()
        )

        st.session_state.route_data = None
        st.session_state.weather_data = None
        st.session_state.chat_messages = []
        st.session_state.current_trip_id = None

        save_current_trip()


def process_chat_message(user_message, trip):

    user = st.session_state.auth_user

    trip_id = st.session_state.current_trip_id

    previous_history = list(
        st.session_state.chat_messages
    )

    st.session_state.chat_messages.append({
        "role": "user",
        "content": user_message
    })

    save_chat_message(
        user["id"],
        trip_id,
        "user",
        user_message
    )

    try:

        response = generate_chat_response(
            user_message=user_message,
            api_key=st.secrets["GROQ_API_KEY"],
            trip=trip,
            current_plan=st.session_state.ai_plan,
            conversation_history=previous_history,
            place_data=st.session_state.place_data,
            weather_data=st.session_state.weather_data,
            route_data=st.session_state.route_data
        )

        assistant_message = response["message"]

        if response["plan_updated"]:

            updated_plan_json = json.dumps(
                response["updated_plan"],
                ensure_ascii=False
            )

            validated_plan = validate_itinerary(
                updated_plan_json,
                trip["duration"]
            )

            st.session_state.ai_plan = (
                validated_plan.model_dump()
            )

            st.session_state.ai_raw = updated_plan_json

            st.session_state.route_data = None

            assistant_message += (
                "\n\n✅ Your itinerary has been updated successfully. "
                "Your saved trip has also been updated. "
                "Recalculate the routes to view the new schedule."
            )

            save_current_trip()

    except (ValidationError, ValueError) as error:

        assistant_message = (
            "I could not apply that itinerary modification "
            "because the updated plan failed validation. "
            "Your previous itinerary has been preserved.\n\n"
            f"Details: {error}"
        )

    except KeyError:

        assistant_message = (
            "The Groq API key could not be found. "
            "Please check your secrets.toml file."
        )

    except Exception as error:

        assistant_message = (
            "I encountered an error while processing your message. "
            "Please try again.\n\n"
            f"Details: {error}"
        )

    st.session_state.chat_messages.append({
        "role": "assistant",
        "content": assistant_message
    })

    save_chat_message(
        user["id"],
        trip_id,
        "assistant",
        assistant_message
    )


def render_saved_trips(user_id):

    st.subheader(
        "📚 My Saved Trips"
    )

    st.write(
        "Open a previous trip and continue planning from where you left off."
    )

    saved_trips = get_user_trips(
        user_id
    )

    if not saved_trips:

        st.info(
            "You haven't saved any trips yet. "
            "Generate your first itinerary in the Plan a Trip section."
        )

        return

    st.write(
        f"You have saved {len(saved_trips)} trip(s)."
    )

    for trip in saved_trips:

        with st.container(border=True):

            st.markdown(
                f"### 🌍 {trip['destination']}"
            )

            st.write(
                f"**Travel dates:** "
                f"{trip['start_date']} to {trip['end_date']}"
            )

            st.caption(
                f"Last updated: {trip['updated_at']}"
            )

            col1, col2 = st.columns(2)

            with col1:

                if st.button(
                    "📂 Open Trip",
                    key=f"open_trip_{trip['id']}",
                    use_container_width=True
                ):

                    record = load_trip(
                        user_id,
                        trip["id"]
                    )

                    if record:

                        restore_saved_trip(
                            record
                        )

                        st.success(
                            "Saved trip loaded successfully."
                        )

                        st.rerun()

                    else:

                        st.error(
                            "Unable to load this trip."
                        )

            with col2:

                if st.button(
                    "🗑️ Delete Trip",
                    key=f"delete_trip_{trip['id']}",
                    use_container_width=True
                ):

                    deleted = delete_trip(
                        user_id,
                        trip["id"]
                    )

                    if deleted:

                        if (
                            st.session_state.current_trip_id
                            == trip["id"]
                        ):

                            clear_current_trip()

                        st.success(
                            "Trip deleted successfully."
                        )

                        st.rerun()

                    else:

                        st.error(
                            "Unable to delete this trip."
                        )


def render_chat_assistant(trip, destination):

    st.subheader(
        "🤖 Chat with WanderAI"
    )

    st.write(
        "Ask questions about your trip or request changes "
        "to your travel itinerary."
    )

    st.caption(
        "Your conversations are saved with this trip."
    )

    trip_id = st.session_state.current_trip_id

    if st.button(
        "🗑️ Clear Conversation",
        key="clear_chat_button"
    ):

        clear_chat_messages(
            st.session_state.auth_user["id"],
            trip_id
        )

        st.session_state.chat_messages = []

        st.rerun()

    st.divider()

    if not st.session_state.chat_messages:

        with st.chat_message("assistant"):

            st.markdown(
                f"""
                Hello! 👋 I am your WanderAI travel assistant.

                I am ready to help you with your **{destination} trip**.

                You can ask about attractions, local food,
                expenses, weather and routes.

                You can also ask me to modify your itinerary.
                """
            )

    for message in st.session_state.chat_messages:

        with st.chat_message(message["role"]):

            st.markdown(
                message["content"]
            )

    user_message = st.chat_input(
        "Ask WanderAI anything about your trip...",
        key="travel_chat_input"
    )

    if user_message:

        with st.spinner(
            "WanderAI is thinking..."
        ):

            process_chat_message(
                user_message,
                trip
            )

        st.rerun()


def render_sidebar():

    user = st.session_state.auth_user

    st.sidebar.title(
        "🧭 WanderAI"
    )

    st.sidebar.write(
        f"Welcome, **{user['username']}**!"
    )

    st.sidebar.caption(
        "Your personal AI-powered travel assistant."
    )

    st.sidebar.divider()

    st.sidebar.markdown(
        """
        ### Your Features

        - Plan your trip
        - Explore attractions
        - Discover regional food
        - View optimized routes
        - Check weather
        - Chat with WanderAI
        - Save your journeys
        """
    )

    st.sidebar.divider()

    if st.sidebar.button(
        "🚪 Log Out",
        use_container_width=True
    ):

        clear_current_trip()

        st.session_state.auth_user = None

        st.rerun()

    st.sidebar.caption(
        "Powered by Python, Streamlit and Groq."
    )


def render_trip_dashboard():

    if st.session_state.ai_plan is None:
        return

    plan = st.session_state.ai_plan

    trip = st.session_state.trip_request

    place_data = (
        st.session_state.place_data
        or {
            "location": None,
            "attractions": [],
            "restaurants": []
        }
    )

    attractions = place_data.get(
        "attractions", []
    )

    restaurants = place_data.get(
        "restaurants", []
    )

    destination = plan.get(
        "destination",
        trip["destination"]
    )

    st.divider()

    st.title(
        f"🌍 Your {destination} Travel Guide"
    )

    st.write(
        plan.get(
            "trip_summary",
            "Your personalized travel itinerary is ready."
        )
    )

    overview_tab, itinerary_tab, places_tab, food_tab, weather_route_tab, budget_tab, assistant_tab = st.tabs(
        [
            "🏞️ Overview",
            "📅 Itinerary",
            "📍 Places & Map",
            "🍛 Local Food",
            "🌦️ Weather & Routes",
            "💰 Budget & Tips",
            "🤖 AI Assistant"
        ]
    )

    with overview_tab:

        st.subheader(
            "Your Travel Overview"
        )

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Destination",
            destination
        )

        col2.metric(
            "Duration",
            f"{trip['duration']} Days"
        )

        col3.metric(
            "Travellers",
            trip["travellers"]
        )

        st.write(
            f"**Travel Dates:** {trip['start_date']} to {trip['end_date']}"
        )

        st.write(
            f"**Travel Budget:** {money(trip['budget'])}"
        )

        if place_data.get("location"):

            st.write(
                f"**Resolved Location:** "
                f"{place_data['location']['name']}"
            )

        st.write(
            f"**Attractions retrieved:** {len(attractions)}"
        )

        st.write(
            f"**Nearby food venues:** {len(restaurants)}"
        )

        st.write(
            f"**Saved Trip ID:** {st.session_state.current_trip_id}"
        )

        st.success(
            "Your trip is saved in your WanderAI account."
        )

    with itinerary_tab:

        st.subheader(
            "📅 Your Day-wise Travel Plan"
        )

        display_itinerary(
            plan,
            destination,
            attractions
        )

    with places_tab:

        display_places_and_map(
            place_data,
            destination
        )

    with food_tab:

        display_food_recommendations(
            plan.get("food_recommendations", []),
            restaurants,
            destination
        )

    with weather_route_tab:

        st.subheader(
            "🚗 Daily Route Optimization"
        )

        if st.button(
            "🗺️ Calculate Optimized Daily Routes",
            use_container_width=True
        ):

            try:

                with st.spinner(
                    "Calculating daily routes..."
                ):

                    st.session_state.route_data = (
                        calculate_all_daily_routes(
                            plan,
                            attractions
                        )
                    )

                    save_current_trip()

                st.success(
                    "Daily routes calculated and saved."
                )

            except Exception as error:

                st.error(
                    "Unable to calculate daily routes."
                )

                st.caption(str(error))

        if st.session_state.route_data:

            display_route_results(
                st.session_state.route_data,
                plan
            )

        else:

            st.info(
                "Calculate routes to see the optimized visiting sequence."
            )

        st.divider()

        st.subheader(
            "🌦️ Destination Weather Forecast"
        )

        location = place_data.get(
            "location"
        )

        if location:

            if st.button(
                "☀️ Get Weather Forecast",
                use_container_width=True
            ):

                try:

                    with st.spinner(
                        "Fetching destination weather..."
                    ):

                        st.session_state.weather_data = (
                            get_cached_weather(
                                location["latitude"],
                                location["longitude"],
                                trip["start_date"].isoformat(),
                                trip["end_date"].isoformat()
                            )
                        )

                        save_current_trip()

                except Exception as error:

                    st.error(
                        "Unable to retrieve weather information."
                    )

                    st.caption(str(error))

            display_weather(
                st.session_state.weather_data
            )

        else:

            st.warning(
                "Weather forecasts require a resolved destination location."
            )

    with budget_tab:

        st.subheader(
            "💰 Estimated Travel Expenses"
        )

        display_budget(
            plan,
            trip["budget"]
        )

        st.divider()

        st.subheader(
            "💡 Important Travel Tips"
        )

        for tip in plan.get("travel_tips", []):

            st.markdown(
                f"- {tip}"
            )

    with assistant_tab:

        render_chat_assistant(
            trip,
            destination
        )

    with st.expander(
        "View complete AI-generated itinerary JSON"
    ):

        st.json(plan)

    st.caption(
        "AI: Groq. Places: Geoapify. Routing: OSRM. "
        "Weather: Open-Meteo. Images: Wikimedia Commons."
    )




def render_global_styles():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@500;600;700;800&display=swap');

        :root {
            color-scheme: dark;
            --bg: #081321;
            --panel: #111f32;
            --panel-light: #172a40;
            --text: #f2f6fc;
            --muted: #a8b8ca;
            --accent: #38c8c2;
            --accent-2: #f5a65b;
            --border: rgba(167, 195, 222, 0.16);
        }

        html, body, [class*="css"] {
            font-family: 'DM Sans', sans-serif;
        }

        .stApp {
            background:
                radial-gradient(ellipse at 10% 5%, rgba(33, 132, 170, 0.22), transparent 35%),
                radial-gradient(ellipse at 90% 15%, rgba(80, 83, 180, 0.18), transparent 32%),
                linear-gradient(145deg, #071321 0%, #0b192b 48%, #101d32 100%);
            color: var(--text);
        }

        [data-testid="stHeader"] {
            background: transparent;
        }

        [data-testid="stToolbar"] {
            right: 1rem;
        }

        .block-container {
            max-width: 1180px;
            padding-top: 2.5rem;
            padding-bottom: 3rem;
        }

        h1, h2, h3, h4 {
            font-family: 'Manrope', sans-serif !important;
            color: #f5f8ff !important;
            letter-spacing: -0.035em;
        }

        p, label, li, .stMarkdown, .stCaption {
            color: #d2deeb;
        }

        [data-testid="stCaptionContainer"] {
            color: var(--muted);
        }

        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0a192a 0%, #102b40 100%);
            border-right: 1px solid var(--border);
        }

        [data-testid="stSidebar"] * {
            color: #edf5ff;
        }

        [data-testid="stSidebar"] [data-testid="stMetricValue"] {
            color: #ffffff;
        }

        div[data-testid="stForm"] {
            background: linear-gradient(145deg, rgba(22, 39, 59, 0.96), rgba(14, 29, 47, 0.96));
            border: 1px solid rgba(151, 190, 220, 0.22);
            border-radius: 22px;
            padding: 1.7rem;
            box-shadow: 0 24px 65px rgba(0, 0, 0, 0.28);
        }

        div[data-testid="stTabs"] [data-baseweb="tab-panel"] {
            padding-top: 1.5rem;
        }

        div[data-baseweb="tab-list"] {
            gap: 10px;
            background: rgba(12, 27, 44, 0.75);
            padding: 8px;
            border: 1px solid var(--border);
            border-radius: 15px;
        }

        button[data-baseweb="tab"] {
            border-radius: 11px;
            color: #b8c9da !important;
            font-weight: 700;
            transition: all 0.2s ease;
        }

        button[data-baseweb="tab"][aria-selected="true"] {
            background: linear-gradient(100deg, #167d91, #2865a0);
            color: #ffffff !important;
        }

        button[data-baseweb="tab"]:hover {
            color: #ffffff !important;
            background: rgba(56, 200, 194, 0.12);
        }

        .stTextInput label,
        .stNumberInput label,
        .stDateInput label,
        .stSelectbox label,
        .stMultiSelect label,
        .stTextArea label {
            color: #dce8f5 !important;
            font-weight: 600;
        }

        .stTextInput input,
        .stNumberInput input,
        .stDateInput input,
        .stTextArea textarea {
            background: #0b1929 !important;
            color: #f5f8ff !important;
            border: 1px solid #344b63 !important;
            border-radius: 11px !important;
            min-height: 45px;
        }

        .stTextInput input:focus,
        .stNumberInput input:focus,
        .stDateInput input:focus,
        .stTextArea textarea:focus {
            border-color: var(--accent) !important;
            box-shadow: 0 0 0 2px rgba(56, 200, 194, 0.18) !important;
        }

        .stTextInput input::placeholder,
        .stTextArea textarea::placeholder {
            color: #8297ad !important;
        }

        [data-baseweb="select"] > div {
            background: #0b1929 !important;
            color: #f5f8ff !important;
            border-color: #344b63 !important;
            border-radius: 11px !important;
        }

        [data-baseweb="popover"],
        [data-baseweb="menu"],
        [role="listbox"] {
            background: #14263a !important;
            color: #f5f8ff !important;
        }

        [role="option"] {
            color: #f5f8ff !important;
        }

        .stButton > button,
        .stFormSubmitButton > button {
            min-height: 2.9rem;
            border-radius: 12px;
            border: 1px solid rgba(76, 209, 199, 0.35);
            background: linear-gradient(105deg, #147f91, #2867a5);
            color: #ffffff !important;
            font-weight: 700;
            transition: all 0.22s ease;
        }

        .stButton > button:hover,
        .stFormSubmitButton > button:hover {
            transform: translateY(-2px);
            border-color: #70e5d8;
            box-shadow: 0 9px 25px rgba(30, 174, 180, 0.22);
        }

        .stButton > button:focus,
        .stFormSubmitButton > button:focus {
            box-shadow: 0 0 0 3px rgba(56, 200, 194, 0.22);
        }

        div[data-testid="stMetric"] {
            background: linear-gradient(145deg, #172b42, #102136);
            border: 1px solid var(--border);
            padding: 16px;
            border-radius: 17px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.15);
        }

        [data-testid="stMetricLabel"] {
            color: #aebfd1 !important;
        }

        [data-testid="stMetricValue"] {
            color: #ffffff !important;
        }

        div[data-testid="stAlert"] {
            border-radius: 13px;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-color: var(--border);
            border-radius: 17px;
        }

        hr {
            border-color: var(--border);
        }

        .wander-hero {
            position: relative;
            overflow: hidden;
            min-height: 340px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            padding: 46px;
            margin-bottom: 1.7rem;
            border-radius: 25px;
            color: #ffffff;
            background:
                linear-gradient(90deg, rgba(4, 17, 31, 0.94) 0%, rgba(4, 17, 31, 0.70) 55%, rgba(4, 17, 31, 0.16) 100%),
                url('https://images.unsplash.com/photo-1476514525535-07fb3b4ae5f1?auto=format&fit=crop&w=1800&q=85') center 52% / cover;
            box-shadow: 0 22px 55px rgba(0, 0, 0, 0.3);
        }

        .wander-hero .eyebrow {
            color: #65e0d5;
            font-size: 0.78rem;
            font-weight: 800;
            letter-spacing: 0.16em;
            text-transform: uppercase;
            margin-bottom: 12px;
        }

        .wander-hero h1 {
            color: #ffffff !important;
            font-size: clamp(2.2rem, 5vw, 3.7rem);
            line-height: 1.08;
            max-width: 650px;
            margin-bottom: 12px;
        }

        .wander-hero p {
            color: rgba(255,255,255,0.92);
            font-size: 1.04rem;
            line-height: 1.65;
            max-width: 590px;
        }

        .wander-hero .hero-pill {
            width: fit-content;
            margin-top: 22px;
            padding: 9px 14px;
            border: 1px solid rgba(255,255,255,0.3);
            border-radius: 30px;
            background: rgba(255,255,255,0.12);
            color: #ffffff;
            font-size: 0.82rem;
            font-weight: 700;
        }

        .section-kicker {
            color: #65d9d0;
            font-size: 0.75rem;
            font-weight: 800;
            letter-spacing: 0.13em;
            text-transform: uppercase;
            margin-bottom: 4px;
        }

        .destination-caption {
            color: #a8b8ca;
            font-size: 0.88rem;
        }

        a {
            color: #68dcd4 !important;
        }

        a:hover {
            color: #a2fff1 !important;
        }

        @media (max-width: 700px) {
            .block-container {
                padding: 1rem 1rem 2rem;
            }

            div[data-testid="stForm"] {
                padding: 1rem;
            }

            .wander-hero {
                min-height: 280px;
                padding: 25px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True
    )



def render_home_hero():
    st.markdown(
        """
        <section class="wander-hero">
            <div class="eyebrow">Your journey starts here</div>
            <h1>Travel more.<br>Discover deeper.</h1>
            <p>
                Build a trip that feels like yours. WanderAI brings together
                AI-powered itineraries, real places, local food, routes and
                practical travel insights in one place.
            </p>
            <div class="hero-pill">✦ Plan smarter · Explore freely · Travel better</div>
        </section>
        """,
        unsafe_allow_html=True
    )


def render_featured_destinations():
    st.markdown('<div class="section-kicker">A little inspiration</div>', unsafe_allow_html=True)
    st.subheader("Popular places to explore")
    st.caption("Start with an idea. You can enter any destination in the trip planner below.")

    destinations = [
        {
            "name": "Jaipur, India",
            "description": "Royal forts, colourful markets and Rajasthani food.",
            "image": "https://images.unsplash.com/photo-1603262110263-fb0112e7cc33?auto=format&fit=crop&w=900&q=80"
        },
        {
            "name": "Manali, India",
            "description": "Mountain views, peaceful valleys and adventure.",
            "image": "https://images.unsplash.com/photo-1626621341517-bbf3d9990a23?auto=format&fit=crop&w=900&q=80"
        },
        {
            "name": "Goa, India",
            "description": "Beaches, Portuguese heritage and coastal cafés.",
            "image": "https://images.unsplash.com/photo-1512343879784-a960bf40e7f2?auto=format&fit=crop&w=900&q=80"
        },
        {
            "name": "Varanasi, India",
            "description": "Historic ghats, spiritual culture and local cuisine.",
            "image": "https://images.unsplash.com/photo-1561361513-2d000a50f0dc?auto=format&fit=crop&w=900&q=80"
        }
    ]

    columns = st.columns(4)
    for column, destination in zip(columns, destinations):
        with column:
            st.image(destination["image"], use_container_width=True)
            st.markdown(f"**{destination['name']}**")
            st.markdown(
                f'<div class="destination-caption">{destination["description"]}</div>',
                unsafe_allow_html=True
            )



def main():

    render_global_styles()

    if not st.session_state.auth_user:

        render_authentication()

        st.stop()

    render_sidebar()

    user_id = st.session_state.auth_user["id"]

    render_home_hero()
    render_featured_destinations()

    planner_tab, saved_trips_tab = st.tabs(
        [
            "✈️ Plan a Trip",
            "📚 My Saved Trips"
        ]
    )

    with planner_tab:

        st.markdown('<div class="section-kicker">Make it your own</div>', unsafe_allow_html=True)
        st.subheader("Plan your next adventure")
        st.caption("Share a few details and let WanderAI build a personalised travel plan.")

        with st.form("trip_details_form"):

            st.markdown("#### 📍 Choose your destination")
            destination_options = [
                "Select a destination",
                "Kolkata, India",
                "Darjeeling, India",
                "Gangtok, India",
                "Puri, India",
                "Jaipur, India",
                "Udaipur, India",
                "Delhi, India",
                "Agra, India",
                "Varanasi, India",
                "Manali, India",
                "Shimla, India",
                "Goa, India",
                "Mumbai, India",
                "Kerala, India",
                "Bengaluru, India",
                "Other (enter manually)"
            ]

            destination_choice = st.selectbox(
                "Select a popular destination",
                destination_options
            )

            custom_destination = st.text_input(
                "Or enter your destination",
                placeholder="Example: Shillong, Meghalaya"
            )

            st.caption(
                "Choose a destination from the list or type any destination in the box. "
                "If you fill in the text box, it will be used."
            )

            col1, col2 = st.columns(2)

            with col1:

                start_date = st.date_input(
                    "Starting Date",
                    value=date.today() + timedelta(days=7),
                    min_value=date.today()
                )

            with col2:

                end_date = st.date_input(
                    "Ending Date",
                    value=date.today() + timedelta(days=11),
                    min_value=date.today()
                )

            col3, col4 = st.columns(2)

            with col3:

                budget = st.number_input(
                    "Total Budget (₹)",
                    min_value=1000,
                    max_value=10000000,
                    value=15000,
                    step=500
                )

            with col4:

                travellers = st.number_input(
                    "Number of Travellers",
                    min_value=1,
                    max_value=20,
                    value=2,
                    step=1
                )

            col5, col6 = st.columns(2)

            with col5:

                travel_styles = st.multiselect(
                    "What are you interested in?",
                    [
                        "History",
                        "Adventure",
                        "Nature",
                        "Food",
                        "Shopping",
                        "Relaxation",
                        "Wildlife",
                        "Photography",
                        "Culture"
                    ],
                    default=["History", "Food"]
                )

            with col6:

                food_preference = st.selectbox(
                    "Food Preference",
                    [
                        "No preference",
                        "Vegetarian",
                        "Non-vegetarian",
                        "Vegan",
                        "Jain"
                    ]
                )

            travel_pace = st.selectbox(
                "Preferred Travel Pace",
                [
                    "Relaxed",
                    "Moderate",
                    "Packed"
                ]
            )

            submitted = st.form_submit_button(
                "✨ Create My Trip",
                use_container_width=True
            )

        if submitted:

            if custom_destination.strip():
                destination = custom_destination.strip()
            elif destination_choice != "Select a destination" and destination_choice != "Other (enter manually)":
                destination = destination_choice
            else:
                destination = ""

            if not destination:

                st.error(
                    "Please select a destination or enter one manually."
                )

            elif end_date < start_date:

                st.error(
                    "Ending date cannot be before starting date."
                )

            else:

                clear_current_trip()

                st.session_state.trip_request = {

                    "destination": destination.strip(),

                    "start_date": start_date,

                    "end_date": end_date,

                    "duration": (end_date - start_date).days + 1,

                    "budget": budget,

                    "travellers": travellers,

                    "travel_styles": travel_styles,

                    "food_preference": food_preference,

                    "travel_pace": travel_pace

                }

        if st.session_state.trip_request is not None:

            trip = st.session_state.trip_request

            st.divider()

            st.subheader(
                "✅ Your Trip Details"
            )

            col1, col2, col3, col4 = st.columns(4)

            col1.metric(
                "Destination",
                trip["destination"]
            )

            col2.metric(
                "Duration",
                f'{trip["duration"]} Days'
            )

            col3.metric(
                "Total Budget",
                money(trip["budget"])
            )

            col4.metric(
                "Travellers",
                trip["travellers"]
            )

            budget_col1, budget_col2 = st.columns(2)

            budget_col1.metric(
                "Budget per Person",
                money(trip["budget"] / trip["travellers"])
            )

            budget_col2.metric(
                "Budget per Person / Day",
                money(
                    trip["budget"] /
                    (trip["travellers"] * trip["duration"])
                )
            )

            st.caption(
                "These figures are calculated from your total trip budget, "
                "number of travellers and trip duration."
            )

            st.write(
                f'**Travel Dates:** {trip["start_date"]:%d %B %Y} '
                f'– {trip["end_date"]:%d %B %Y}'
            )

            st.write(
                f'**Interests:** {", ".join(trip["travel_styles"]) or "Not specified"}'
            )

            st.write(
                f'**Food Preference:** {trip["food_preference"]}'
            )

            st.write(
                f'**Travel Pace:** {trip["travel_pace"]}'
            )

            if st.session_state.ai_plan is None:

                if st.button(
                    "✨ Generate My AI Travel Plan",
                    use_container_width=True,
                    type="primary"
                ):

                    try:

                        generate_plan(trip)

                        st.success(
                            "Your itinerary has been generated and saved!"
                        )

                        st.rerun()

                    except ValidationError as error:

                        st.error(
                            "The generated itinerary did not pass validation."
                        )

                        with st.expander("Validation details"):

                            st.write(
                                error.errors(include_url=False)
                            )

                    except ValueError as error:

                        st.error(str(error))

                    except KeyError:

                        st.error(
                            "Groq API key was not found. "
                            "Check your secrets.toml file."
                        )

                    except Exception as error:

                        st.error(
                            "Unable to generate your travel plan."
                        )

                        st.caption(str(error))

            else:

                st.success(
                    f"Saved to your account. Trip ID: "
                    f"{st.session_state.current_trip_id}"
                )

            render_trip_dashboard()

    with saved_trips_tab:

        render_saved_trips(
            user_id
        )


main()
