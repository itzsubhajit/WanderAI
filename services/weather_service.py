
import requests

from datetime import date, timedelta


WEATHER_URL = "https://api.open-meteo.com/v1/forecast"


WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail"
}


def get_weather_forecast(
    latitude,
    longitude,
    start_date,
    end_date
):

    today = date.today()

    last_forecast_date = today + timedelta(days=15)

    if start_date < today:

        return {
            "available": False,
            "message": (
                "Forecasts for past travel dates are not "
                "available through this forecast service."
            )
        }

    if end_date > last_forecast_date:

        return {
            "available": False,
            "message": (
                "The selected trip is outside the available "
                "16-day weather forecast window. "
                "Check again closer to your travel date."
            )
        }

    params = {
        "latitude": latitude,
        "longitude": longitude,

        "daily": (
            "weather_code,"
            "temperature_2m_max,"
            "temperature_2m_min,"
            "precipitation_probability_max,"
            "precipitation_sum,"
            "wind_speed_10m_max"
        ),

        "timezone": "auto",

        "forecast_days": 16,

        "start_date": start_date.isoformat(),

        "end_date": end_date.isoformat()
    }

    try:

        response = requests.get(
            WEATHER_URL,
            params=params,
            timeout=25
        )

        response.raise_for_status()

        data = response.json()

        daily = data.get("daily", {})

        dates = daily.get("time", [])

        if not dates:

            return {
                "available": False,
                "message": "No weather information was returned."
            }

        forecast = []

        for index, forecast_date in enumerate(dates):

            code = daily["weather_code"][index]

            weather_description = WEATHER_CODES.get(
                code,
                "Weather information unavailable"
            )

            max_temp = daily["temperature_2m_max"][index]

            min_temp = daily["temperature_2m_min"][index]

            rain_probability = daily.get(
                "precipitation_probability_max",
                []
            )

            precipitation = daily.get(
                "precipitation_sum",
                []
            )

            max_wind = daily.get(
                "wind_speed_10m_max",
                []
            )

            rain_chance = (
                rain_probability[index]
                if index < len(rain_probability)
                else None
            )

            rain_amount = (
                precipitation[index]
                if index < len(precipitation)
                else None
            )

            wind_speed = (
                max_wind[index]
                if index < len(max_wind)
                else None
            )

            if (
                (rain_chance is not None and rain_chance >= 60)
                or code in [95, 96, 99]
                or (rain_amount is not None and rain_amount >= 5)
            ):

                suggestion = (
                    "Consider indoor activities and keep outdoor "
                    "plans flexible."
                )

            elif rain_chance is not None and rain_chance >= 35:

                suggestion = (
                    "Carry rain protection and consider "
                    "a flexible sightseeing schedule."
                )

            elif max_temp is not None and max_temp >= 35:

                suggestion = (
                    "Prefer outdoor sightseeing during cooler "
                    "morning and evening hours."
                )

            else:

                suggestion = (
                    "Conditions appear broadly suitable for "
                    "outdoor activities. Recheck the forecast."
                )

            forecast.append({

                "date": forecast_date,

                "weather_code": code,

                "condition": weather_description,

                "max_temperature": max_temp,

                "min_temperature": min_temp,

                "rain_probability": rain_chance,

                "precipitation_mm": rain_amount,

                "max_wind_speed": wind_speed,

                "suggestion": suggestion

            })

        return {

            "available": True,

            "timezone": data.get("timezone", "Local time"),

            "forecast": forecast,

            "source": "Open-Meteo Weather Forecast API"

        }

    except requests.RequestException as error:

        return {
            "available": False,
            "message": f"Weather service error: {error}"
        }

    except (KeyError, IndexError, TypeError, ValueError) as error:

        return {
            "available": False,
            "message": f"Unable to process weather data: {error}"
        }
