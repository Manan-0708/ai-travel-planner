"""
Unit tests for GoogleRestaurantsProvider and assign_restaurants_to_days.
Same fake-HTTP-client philosophy as Modules 3 and 4.
"""

import pytest

from backend.retrieval.restaurants.google_restaurants_client import (
    GoogleRestaurantsProvider,
)
from backend.retrieval.restaurants.models import (
    Restaurant,
    RestaurantProviderBadResponseError,
    RestaurantProviderConfigError,
    assign_restaurants_to_days,
)


class FakeResponse:
    def __init__(self, json_data: dict, status_code: int = 200):
        self._json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError("error", request=None, response=self)  # type: ignore

    def json(self):
        return self._json_data


class FakeHttpClient:
    def __init__(self, places_response: dict):
        self._places_response = places_response

    async def post(self, url: str, json: dict, headers: dict):
        return FakeResponse(self._places_response)


SAMPLE_RESTAURANT = {
    "id": "resto_1",
    "displayName": {"text": "Green Leaf Vegetarian"},
    "location": {"latitude": 32.24, "longitude": 77.19},
    "rating": 4.5,
    "userRatingCount": 320,
    "priceLevel": "PRICE_LEVEL_MODERATE",
    "formattedAddress": "Manali, HP",
}


@pytest.mark.asyncio
async def test_get_restaurants_returns_parsed_summary(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "fake-key")

    fake_client = FakeHttpClient({"places": [SAMPLE_RESTAURANT]})
    provider = GoogleRestaurantsProvider(http_client=fake_client)  # type: ignore[arg-type]

    summary = await provider.get_restaurants(
        destination="Manali", dietary_preference="vegetarian"
    )

    assert summary.destination == "Manali"
    assert len(summary.restaurants) == 1
    assert summary.restaurants[0].name == "Green Leaf Vegetarian"


@pytest.mark.asyncio
async def test_missing_api_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)

    fake_client = FakeHttpClient({"places": []})
    provider = GoogleRestaurantsProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(RestaurantProviderConfigError):
        await provider.get_restaurants(destination="Manali", dietary_preference="jain")


@pytest.mark.asyncio
async def test_no_restaurants_found_raises_bad_response_error(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "fake-key")

    fake_client = FakeHttpClient({"places": []})
    provider = GoogleRestaurantsProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(RestaurantProviderBadResponseError):
        await provider.get_restaurants(destination="NowhereTown", dietary_preference="vegan")


def test_assign_restaurants_to_days_picks_nearest_per_day():
    close_to_day1 = Restaurant(
        place_id="r1", name="Near Day 1", latitude=32.24, longitude=77.19,
        rating=4.5, user_rating_count=100, price_level="PRICE_LEVEL_MODERATE", address="",
    )
    close_to_day2 = Restaurant(
        place_id="r2", name="Near Day 2", latitude=10.00, longitude=76.30,
        rating=4.2, user_rating_count=50, price_level="PRICE_LEVEL_INEXPENSIVE", address="",
    )

    day_centers = {1: (32.24, 77.19), 2: (10.00, 76.30)}
    assignments = assign_restaurants_to_days(
        day_centers, [close_to_day1, close_to_day2], max_per_day=1
    )

    assert assignments[1][0].place_id == "r1"
    assert assignments[2][0].place_id == "r2"


def test_assign_restaurants_to_days_respects_max_per_day():
    restaurants = [
        Restaurant(
            place_id=f"r{i}", name=f"Place {i}", latitude=32.24, longitude=77.19,
            rating=4.0, user_rating_count=10, price_level="PRICE_LEVEL_MODERATE", address="",
        )
        for i in range(10)
    ]
    day_centers = {1: (32.24, 77.19)}

    assignments = assign_restaurants_to_days(day_centers, restaurants, max_per_day=3)

    assert len(assignments[1]) == 3
