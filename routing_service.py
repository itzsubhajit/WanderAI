
import requests


OSRM_BASE_URL = "https://router.project-osrm.org"

MAX_ROUTE_STOPS = 10


def optimize_route(places):

    if len(places) < 2:

        return {
            "available": False,
            "message": "At least two mapped attractions are required."
        }

    unique_places = []
    seen = set()

    for place in places:

        key = place.get("place_id") or (
            f"{place['latitude']}_{place['longitude']}"
        )

        if key not in seen:
            seen.add(key)
            unique_places.append(place)

    places = unique_places

    if len(places) < 2:

        return {
            "available": False,
            "message": "Not enough unique locations to calculate a route."
        }

    skipped_places = places[MAX_ROUTE_STOPS:]

    selected_places = places[:MAX_ROUTE_STOPS]

    coordinates = ";".join(
        f"{place['longitude']},{place['latitude']}"
        for place in selected_places
    )

    url = (
        f"{OSRM_BASE_URL}/trip/v1/driving/{coordinates}"
    )

    params = {
        "roundtrip": "false",
        "source": "first",
        "destination": "any",
        "steps": "false",
        "geometries": "geojson",
        "overview": "full"
    }

    try:

        response = requests.get(
            url,
            params=params,
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        if data.get("code") != "Ok":

            return {
                "available": False,
                "message": data.get(
                    "message",
                    "OSRM could not calculate this route."
                )
            }

        trips = data.get("trips", [])

        if not trips:

            return {
                "available": False,
                "message": "No valid route was returned."
            }

        trip = trips[0]

        waypoints = data.get("waypoints", [])

        if len(waypoints) != len(selected_places):

            return {
                "available": False,
                "message": "Route waypoint information was incomplete."
            }

        ordered_pairs = []

        for index, waypoint in enumerate(waypoints):

            waypoint_index = waypoint.get(
                "waypoint_index"
            )

            if waypoint_index is None:

                return {
                    "available": False,
                    "message": "Unable to determine the optimized stop order."
                }

            ordered_pairs.append(
                (waypoint_index, selected_places[index])
            )

        ordered_pairs.sort(
            key=lambda item: item[0]
        )

        ordered_places = [
            place for _, place in ordered_pairs
        ]

        geometry = trip.get(
            "geometry", {}
        ).get(
            "coordinates", []
        )

        if not geometry:

            return {
                "available": False,
                "message": "Route geometry was unavailable."
            }

        return {
            "available": True,

            "ordered_places": ordered_places,

            "distance_km": round(
                trip.get("distance", 0) / 1000,
                2
            ),

            "duration_minutes": round(
                trip.get("duration", 0) / 60
            ),

            "geometry": geometry,

            "skipped_places": skipped_places,

            "profile": "Driving",

            "route_note": (
                "Approximate road route. "
                "Does not include live traffic conditions."
            )
        }

    except requests.RequestException as error:

        return {
            "available": False,
            "message": f"Routing service error: {error}"
        }

    except (KeyError, TypeError, ValueError) as error:

        return {
            "available": False,
            "message": f"Unable to process route data: {error}"
        }
