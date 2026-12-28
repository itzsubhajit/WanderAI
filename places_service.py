
import requests


GEOCODING_URL = (
    "https://api.geoapify.com/v1/geocode/search"
)

PLACES_URL = (
    "https://api.geoapify.com/v2/places"
)


def geocode_destination(destination, api_key):

    params = {
        "text": destination,
        "format": "json",
        "limit": 1,
        "apiKey": api_key
    }

    response = requests.get(
        GEOCODING_URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    results = data.get("results", [])

    if not results:
        raise ValueError(
            f"Could not locate destination: {destination}"
        )

    result = results[0]

    return {
        "name": result.get("formatted", destination),
        "latitude": result["lat"],
        "longitude": result["lon"]
    }


def search_nearby_places(
    latitude,
    longitude,
    api_key,
    categories,
    radius=20000,
    limit=30
):

    params = {
        "categories": ",".join(categories),
        "filter": (
            f"circle:{longitude},{latitude},{radius}"
        ),
        "bias": (
            f"proximity:{longitude},{latitude}"
        ),
        "limit": limit,
        "apiKey": api_key
    }

    response = requests.get(
        PLACES_URL,
        params=params,
        timeout=25
    )

    response.raise_for_status()

    data = response.json()

    features = data.get("features", [])

    places = []

    seen = set()

    for feature in features:

        properties = feature.get(
            "properties", {}
        )

        name = (
            properties.get("name")
            or properties.get("address_line1")
        )

        if not name:
            continue

        geometry = feature.get(
            "geometry", {}
        )

        coordinates = geometry.get(
            "coordinates", []
        )

        place_latitude = properties.get("lat")
        place_longitude = properties.get("lon")

        if (
            place_latitude is None
            or place_longitude is None
        ):

            if (
                geometry.get("type") == "Point"
                and len(coordinates) >= 2
            ):

                place_longitude = coordinates[0]
                place_latitude = coordinates[1]

            else:
                continue

        place_id = properties.get("place_id", "")

        unique_key = (
            place_id
            or f"{name}_{place_latitude}_{place_longitude}"
        )

        if unique_key in seen:
            continue

        seen.add(unique_key)

        categories_found = properties.get(
            "categories", []
        )

        if not isinstance(categories_found, list):
            categories_found = []

        places.append({
            "name": name,
            "address": properties.get(
                "formatted",
                properties.get("address_line1", "Address unavailable")
            ),
            "latitude": float(place_latitude),
            "longitude": float(place_longitude),
            "categories": categories_found,
            "place_id": place_id,
            "website": properties.get("website", ""),
            "opening_hours": properties.get("opening_hours", ""),
            "cuisine": (
                properties.get("cuisine")
                or properties.get("catering", "")
            )
        })

    return places


def get_destination_places(destination, api_key):

    location = geocode_destination(
        destination,
        api_key
    )

    latitude = location["latitude"]
    longitude = location["longitude"]

    attractions = search_nearby_places(
        latitude=latitude,
        longitude=longitude,
        api_key=api_key,
        categories=[
            "tourism.sights",
            "tourism.attraction",
            "entertainment.museum",
            "leisure.park"
        ],
        radius=20000,
        limit=40
    )

    restaurants = search_nearby_places(
        latitude=latitude,
        longitude=longitude,
        api_key=api_key,
        categories=[
            "catering.restaurant",
            "catering.cafe",
            "catering.fast_food"
        ],
        radius=20000,
        limit=30
    )

    return {
        "location": location,
        "attractions": attractions,
        "restaurants": restaurants
    }
