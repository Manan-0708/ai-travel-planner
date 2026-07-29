"""
Unit test for OpenMeteoWeatherProvider.

This is the payoff of the adapter pattern: we test the ENTIRE module --
geocoding, forecast parsing, rain-risk logic -- without a single real
network call. We do this by injecting a fake object in place of
httpx.AsyncClient that returns canned, hardcoded responses.

Run with:
    pytest tests/unit/test_open_meteo_client.py -v
"""

from datetime import date

import pytest

from backend.retrieval.weather.open_meteo_client import OpenMeteoWeatherProvider
from backend.retrieval.weather.models import WeatherProviderBadResponseError


class FakeResponse:
    """Mimics the shape of an httpx.Response enough for our client's needs."""

    def __init__(self, json_data: dict, status_code: int = 200):
        self._json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError(
                "error", request=None, response=self  # type: ignore[arg-type]
            )

    def json(self):
        return self._json_data


class FakeHttpClient:
    """
    Stands in for httpx.AsyncClient. Routes based on the URL so it can
    return different canned data for the geocoding call vs the forecast
    call -- exactly like the real two-step flow.
    """

    def __init__(self, geocode_response: dict, forecast_response: dict):
        self._geocode_response = geocode_response
        self._forecast_response = forecast_response

    async def get(self, url: str, params: dict):
        if "geocoding" in url:
            return FakeResponse(self._geocode_response)
        return FakeResponse(self._forecast_response)


@pytest.mark.asyncio
async def test_get_forecast_returns_structured_summary():
    fake_client = FakeHttpClient(
        geocode_response={
            "results": [{"latitude": 32.24, "longitude": 77.19}]
        },
        forecast_response={
            "daily": {
                "time": ["2026-08-01", "2026-08-02"],
                "temperature_2m_min": [15.0, 14.0],
                "temperature_2m_max": [24.0, 22.0],
                "precipitation_probability_mean": [10.0, 70.0],
                "weathercode": [1, 61],
            }
        },
    )
    provider = OpenMeteoWeatherProvider(http_client=fake_client)  # type: ignore[arg-type]

    summary = await provider.get_forecast(
        city="Manali", start_date=date(2026, 8, 1), num_days=2
    )

    assert summary.city == "Manali"
    assert len(summary.daily_forecasts) == 2
    assert summary.daily_forecasts[1].condition == "Light rain"
    # Day 2 has 70% rain probability, above the 50% threshold
    assert summary.is_rain_risk is True


@pytest.mark.asyncio
async def test_get_forecast_raises_on_unknown_city():
    fake_client = FakeHttpClient(
        geocode_response={"results": []},  # no matches -- simulates a bad city name
        forecast_response={},
    )
    provider = OpenMeteoWeatherProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(WeatherProviderBadResponseError):
        await provider.get_forecast(
            city="Zzzqqxyznotarealplace", start_date=date.today(), num_days=3
        )


@pytest.mark.asyncio
async def test_geocode_uses_curated_table_for_known_destinations_no_network_call():
    """
    Manali is in KNOWN_DESTINATION_COORDINATES. This test deliberately
    gives the fake HTTP client WRONG geocoding data (the old Chennai bug)
    to prove the provider never even looks at it for a curated city --
    the curated table is checked first and short-circuits the network
    call entirely.
    """
    fake_client = FakeHttpClient(
        geocode_response={
            "results": [{"latitude": 13.1667, "longitude": 80.2667}]  # wrong, on purpose
        },
        forecast_response={
            "daily": {
                "time": ["2026-08-01"],
                "temperature_2m_min": [15.0],
                "temperature_2m_max": [24.0],
                "precipitation_probability_mean": [10.0],
                "weathercode": [1],
            }
        },
    )
    provider = OpenMeteoWeatherProvider(http_client=fake_client)  # type: ignore[arg-type]

    latitude, longitude = await provider._geocode_city("Manali")

    # Must match the curated Himachal Pradesh coordinates, NOT the fake
    # (wrong) geocoding response above.
    assert (latitude, longitude) == (32.2432, 77.1892)


@pytest.mark.asyncio
async def test_geocode_falls_back_to_live_api_for_uncurated_city():
    """
    A city NOT in the curated table must fall through to the live
    geocoding call and use the population-based tiebreak among whatever
    candidates the (fake, here) API returns.
    """
    fake_client = FakeHttpClient(
        geocode_response={
            "results": [
                {"latitude": 1.0, "longitude": 1.0, "population": 500},
                {"latitude": 2.0, "longitude": 2.0, "population": 50000},
            ]
        },
        forecast_response={
            "daily": {
                "time": ["2026-08-01"],
                "temperature_2m_min": [15.0],
                "temperature_2m_max": [24.0],
                "precipitation_probability_mean": [10.0],
                "weathercode": [1],
            }
        },
    )
    provider = OpenMeteoWeatherProvider(http_client=fake_client)  # type: ignore[arg-type]

    latitude, longitude = await provider._geocode_city("SomeUncuratedTown")

    assert (latitude, longitude) == (2.0, 2.0)


@pytest.mark.asyncio
async def test_no_rain_risk_when_all_days_are_dry():
    fake_client = FakeHttpClient(
        geocode_response={"results": [{"latitude": 28.6, "longitude": 77.2}]},
        forecast_response={
            "daily": {
                "time": ["2026-08-01"],
                "temperature_2m_min": [20.0],
                "temperature_2m_max": [30.0],
                "precipitation_probability_mean": [5.0],
                "weathercode": [0],
            }
        },
    )
    provider = OpenMeteoWeatherProvider(http_client=fake_client)  # type: ignore[arg-type]

    summary = await provider.get_forecast(
        city="Delhi", start_date=date(2026, 8, 1), num_days=1
    )

    assert summary.is_rain_risk is False
    assert summary.daily_forecasts[0].condition == "Clear sky"
