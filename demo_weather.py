"""
demo_weather.py — throwaway script to see Module 3 (Weather Retrieval)
actually hit the real internet and come back with a structured forecast.

Run from the project root:
    python demo_weather.py
"""

import asyncio
from datetime import date

from backend.retrieval.weather.open_meteo_client import OpenMeteoWeatherProvider
from backend.retrieval.weather.models import WeatherProviderBadResponseError


async def main() -> None:
    provider = OpenMeteoWeatherProvider()

    try:
        print("=== Fetching real forecast for Manali ===")
        summary = await provider.get_forecast(
            city="Manali",
            start_date=date.today(),
            num_days=5,
        )
        print(summary.model_dump_json(indent=2))
        print(f"\nRain risk during trip: {summary.is_rain_risk}")
        print(f"Average max temp: {summary.average_max_temp_c:.1f}\u00b0C\n")

        print("=== Deliberately invalid city, expecting a clean error ===")
        try:
            await provider.get_forecast(
                city="Zzzqqxyznotarealplace",
                start_date=date.today(),
                num_days=3,
            )
        except WeatherProviderBadResponseError as exc:
            print(f"Correctly caught expected error: {exc}")

    finally:
        await provider.aclose()


if __name__ == "__main__":
    asyncio.run(main())
