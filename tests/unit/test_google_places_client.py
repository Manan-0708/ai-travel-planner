"""
Unit tests for GooglePlacesProvider using a fake HTTP client. Same
philosophy as Module 3's tests: prove the module's logic (deduplication,
hidden-gem detection, error handling) without any real network call or
real API key.
"""

import pytest

from backend.extraction.preference_extractor import InterestTag
from backend.retrieval.places.google_places_client import GooglePlacesProvider
from backend.retrieval.places.models import (
    PlacesProviderBadResponseError,
    PlacesProviderConfigError,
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
    """
    Returns the same canned list of places for every text search query,
    regardless of the query text -- enough to test dedup and parsing
    logic without needing to simulate Google's actual ranking behavior.
    """

    def __init__(self, places_response: dict):
        self._places_response = places_response

    async def post(self, url: str, json: dict, headers: dict):
        return FakeResponse(self._places_response)


SAMPLE_PLACE_HIGH_REVIEWS = {
    "id": "place_1",
    "displayName": {"text": "Famous Fort"},
    "location": {"latitude": 32.24, "longitude": 77.19},
    "rating": 4.6,
    "userRatingCount": 5000,
    "formattedAddress": "Manali, HP",
}

SAMPLE_PLACE_HIDDEN_GEM = {
    "id": "place_2",
    "displayName": {"text": "Quiet Viewpoint"},
    "location": {"latitude": 32.25, "longitude": 77.20},
    "rating": 4.7,
    "userRatingCount": 42,
    "formattedAddress": "Manali, HP",
}

SAMPLE_PLACE_LOW_RATING = {
    "id": "place_3",
    "displayName": {"text": "Mediocre Cafe"},
    "location": {"latitude": 32.23, "longitude": 77.18},
    "rating": 3.2,
    "userRatingCount": 20,
    "formattedAddress": "Manali, HP",
}


@pytest.mark.asyncio
async def test_get_places_deduplicates_across_interest_tags(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "fake-key-for-testing")

    fake_client = FakeHttpClient(
        places_response={
            "places": [SAMPLE_PLACE_HIGH_REVIEWS, SAMPLE_PLACE_HIDDEN_GEM]
        }
    )
    provider = GooglePlacesProvider(http_client=fake_client)  # type: ignore[arg-type]

    # Two interest tags, both querying the fake client, which returns the
    # SAME two places both times -- proves dedup by place_id works.
    summary = await provider.get_places(
        destination="Manali",
        interest_tags=[InterestTag.NATURE, InterestTag.HERITAGE],
        num_days=1,
    )

    all_ids = {poi.place_id for cluster in summary.day_clusters for poi in cluster.points_of_interest}
    assert all_ids == {"place_1", "place_2"}  # not duplicated to 4 entries


@pytest.mark.asyncio
async def test_hidden_gem_detection(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "fake-key-for-testing")

    fake_client = FakeHttpClient(
        places_response={
            "places": [
                SAMPLE_PLACE_HIGH_REVIEWS,  # high rating, high reviews -> NOT hidden
                SAMPLE_PLACE_HIDDEN_GEM,    # high rating, low reviews -> hidden gem
                SAMPLE_PLACE_LOW_RATING,    # low rating -> NOT hidden
            ]
        }
    )
    provider = GooglePlacesProvider(http_client=fake_client)  # type: ignore[arg-type]

    summary = await provider.get_places(
        destination="Manali",
        interest_tags=[InterestTag.NATURE],
        num_days=1,
    )

    hidden_gem_ids = {poi.place_id for poi in summary.hidden_gems}
    assert hidden_gem_ids == {"place_2"}


@pytest.mark.asyncio
async def test_missing_api_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)

    fake_client = FakeHttpClient(places_response={"places": []})
    provider = GooglePlacesProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(PlacesProviderConfigError):
        await provider.get_places(
            destination="Manali",
            interest_tags=[InterestTag.NATURE],
            num_days=1,
        )


@pytest.mark.asyncio
async def test_no_places_found_raises_bad_response_error(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "fake-key-for-testing")

    fake_client = FakeHttpClient(places_response={"places": []})
    provider = GooglePlacesProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(PlacesProviderBadResponseError):
        await provider.get_places(
            destination="NowhereTown",
            interest_tags=[InterestTag.NATURE],
            num_days=1,
        )
