
import re

from models.itinerary_model import TravelPlan


def validate_itinerary(raw_response, expected_days):

    response = raw_response.strip()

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

    plan = TravelPlan.model_validate_json(response)

    generated_days = sorted(
        day.day for day in plan.days
    )

    expected_day_numbers = list(
        range(1, expected_days + 1)
    )

    if generated_days != expected_day_numbers:

        raise ValueError(
            f"Expected {expected_days} itinerary days, "
            f"but received {generated_days}."
        )

    plan.days.sort(key=lambda day: day.day)

    return plan
