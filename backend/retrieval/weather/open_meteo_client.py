"""
Module 3: Weather Retrieval -- the concrete implementation.

Uses Open-Meteo (free, no API key) via two calls:
1. Geocoding API -- turns a city name into latitude/longitude.
2. Forecast API -- turns lat/lon + date range into a daily forecast.

Both calls are wrapped in a timeout and a manual retry with exponential
backoff. This is written out explicitly (rather than reaching for a
library like `tenacity` immediately) so the mechanics are visible -- once
you understand what's happening here, swapping in `tenacity` later is a
one-line decorator, not a new concept.
"""

import asyncio
from datetime import date, timedelta

import httpx

from backend.retrieval.weather.models import (
    DailyForecast,
    WeatherSummary,
    WeatherProviderTimeoutError,
    WeatherProviderBadResponseError,
)
from backend.retrieval.weather.provider import WeatherProvider

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Curated, hand-verified coordinates for common Indian travel destinations.
# Keys are lowercase for case-insensitive matching.
#
# WHY THIS EXISTS: a first attempt at this module trusted the geocoding
# API's top result, which silently returned the wrong "Manali" (a Chennai
# industrial locality instead of the Himachal Pradesh hill station). A
# second attempt tried disambiguating by registered population -- and
# STILL picked the wrong one, because population and "tourist fame" are
# only weakly correlated: the Chennai locality is a populated urban
# suburb, while the actual hill station is a small town with a tiny
# resident population despite being globally famous. Neither heuristic is
# reliable for this exact kind of case.
#
# The fix that actually works for a product scoped to Indian destinations:
# don't guess at all for common places -- look them up in a small,
# hand-verified table. Live geocoding + the population heuristic is kept
# ONLY as a best-effort fallback for destinations outside this list, where
# it's better than nothing but not guaranteed correct.
KNOWN_DESTINATION_COORDINATES: dict[str, tuple[float, float]] = {
    "manali": (32.2432, 77.1892),
    "shimla": (31.1048, 77.1734),
    "leh": (34.1526, 77.5771),
    "goa": (15.2993, 74.1240),
    "jaipur": (26.9124, 75.7873),
    "udaipur": (24.5854, 73.7125),
    "jodhpur": (26.2389, 73.0243),
    "rishikesh": (30.0869, 78.2676),
    "darjeeling": (27.0410, 88.2663),
    "ooty": (11.4102, 76.6950),
    "munnar": (10.0889, 77.0595),
    "agra": (27.1767, 78.0081),
    "varanasi": (25.3176, 82.9739),
    "delhi": (28.7041, 77.1025),
    "mumbai": (19.0760, 72.8777),
    "kochi": (9.9312, 76.2673),
    "pondicherry": (11.9416, 79.8083),
    "amritsar": (31.6340, 74.8723),
    "mysore": (12.2958, 76.6394),
}

# Precipitation probability above this threshold flips is_rain_risk to
# True, which is what triggers the "bad weather alternative" branch
# downstream. A single constant here means the threshold is defined once,
# not re-guessed in the prompt builder or post-processing.
RAIN_RISK_THRESHOLD_PCT = 50.0

REQUEST_TIMEOUT_SECONDS = 5.0
MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 1.0

# Open-Meteo's forecasts are only genuinely reliable roughly this many
# days out -- beyond that, treat the "forecast" as a low-confidence
# placeholder rather than a real prediction. This is a reasonable
# industry rule of thumb, not an exact guarantee Open-Meteo publishes.
RELIABLE_FORECAST_HORIZON_DAYS = 15


class OpenMeteoWeatherProvider(WeatherProvider):
    """
    Concrete adapter for Open-Meteo. Nothing outside this file should ever
    reference "Open-Meteo," "geocoding-api," or any of these URLs -- that
    knowledge is fully encapsulated here.
    """

    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        # Accepting an optional injected client is what makes this class
        # testable: a test can pass in a fake/mocked httpx.AsyncClient and
        # never touch the real network. If none is given, we create our
        # own for real usage.
        self._client = http_client or httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS
        )

    async def get_forecast(
        self, city: str, start_date: date, num_days: int
    ) -> WeatherSummary:
        latitude, longitude = await self._geocode_city(city)
        end_date = start_date + timedelta(days=num_days - 1)

        payload = await self._fetch_with_retry(
            FORECAST_URL,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_mean,weathercode",
                "timezone": "auto",
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
        )

        try:
            daily = payload["daily"]
            forecasts = [
                DailyForecast(
                    forecast_date=date.fromisoformat(daily["time"][i]),
                    min_temp_c=daily["temperature_2m_min"][i],
                    max_temp_c=daily["temperature_2m_max"][i],
                    precipitation_probability_pct=daily[
                        "precipitation_probability_mean"
                    ][i],
                    condition=_weathercode_to_text(daily["weathercode"][i]),
                )
                for i in range(len(daily["time"]))
            ]
        except (KeyError, IndexError) as exc:
            raise WeatherProviderBadResponseError(
                f"Unexpected forecast payload shape for {city!r}: {exc}"
            ) from exc

        is_rain_risk = any(
            f.precipitation_probability_pct >= RAIN_RISK_THRESHOLD_PCT
            for f in forecasts
        )

        days_ahead = (start_date - date.today()).days
        is_forecast_reliable = days_ahead <= RELIABLE_FORECAST_HORIZON_DAYS

        return WeatherSummary(
            city=city,
            daily_forecasts=forecasts,
            is_rain_risk=is_rain_risk,
            is_forecast_reliable=is_forecast_reliable,
        )

    async def _geocode_city(self, city: str) -> tuple[float, float]:
        # Fast path: known, hand-verified destination -- no network call
        # at all, and guaranteed correct (unlike anything the live API
        # could give us for an ambiguous name).
        normalized = city.strip().lower()
        if normalized in KNOWN_DESTINATION_COORDINATES:
            return KNOWN_DESTINATION_COORDINATES[normalized]

        # Fallback path: city not in our curated list. Best-effort live
        # geocoding with a population-based tiebreak. Known limitation:
        # this can still pick the wrong candidate for small-but-famous
        # places, exactly as documented above -- which is precisely why
        # the curated table is checked FIRST, not used as a supplement.
        payload = await self._fetch_with_retry(
            GEOCODING_URL,
            params={"name": city, "count": 5, "country_code": "IN"},
        )

        results = payload.get("results")
        if not results:
            # Deliberately NOT retried by the caller -- a city that
            # doesn't exist won't exist on retry #2 either. This is why
            # it's a distinct exception type from the timeout error.
            raise WeatherProviderBadResponseError(
                f"Could not geocode city: {city!r}"
            )

        best_match = max(
            results, key=lambda candidate: candidate.get("population") or 0
        )
        return best_match["latitude"], best_match["longitude"]

    async def _fetch_with_retry(self, url: str, params: dict) -> dict:
        last_error: Exception | None = None

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = await self._client.get(url, params=params)
                response.raise_for_status()
                return response.json()
            except httpx.TimeoutException as exc:
                last_error = exc
            except httpx.HTTPStatusError as exc:
                # A 4xx (bad request) will never succeed on retry -- only
                # retry on 5xx (server-side, potentially transient).
                if exc.response.status_code < 500:
                    raise WeatherProviderBadResponseError(
                        f"Provider rejected request: {exc.response.status_code}"
                    ) from exc
                last_error = exc

            if attempt < MAX_RETRIES:
                # Exponential backoff: 1s, 2s, 4s -- gives a struggling
                # service room to recover instead of being hammered
                # immediately three times in a row.
                await asyncio.sleep(BASE_BACKOFF_SECONDS * (2 ** (attempt - 1)))

        raise WeatherProviderTimeoutError(
            f"Weather provider did not respond after {MAX_RETRIES} attempts: {last_error}"
        )

    async def aclose(self) -> None:
        """Call this on app shutdown to release the underlying HTTP connection pool."""
        await self._client.aclose()


def _weathercode_to_text(code: int) -> str:
    """
    Open-Meteo returns a WMO numeric weather code, not a human-readable
    string. This is the complete set of codes Open-Meteo actually reports
    (per their own documentation) -- not the full WMO code table (which
    has ~100 entries total), but every value this API can realistically
    return. Verified against Open-Meteo's docs rather than assumed --
    the Manali geocoding bug already taught us that unverified assumptions
    about "obviously correct" data are exactly how bugs like that happen.
    """
    mapping = {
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
        61: "Light rain",
        63: "Moderate rain",
        65: "Heavy rain",
        66: "Light freezing rain",
        67: "Heavy freezing rain",
        71: "Light snow",
        73: "Moderate snow",
        75: "Heavy snow",
        77: "Snow grains",
        80: "Light rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        85: "Light snow showers",
        86: "Heavy snow showers",
        95: "Thunderstorm",
        96: "Thunderstorm with light hail",
        99: "Thunderstorm with heavy hail",
    }
    return mapping.get(code, "Unknown conditions")
