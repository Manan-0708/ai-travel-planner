"""
Module 5: Restaurant Retrieval -- the concrete implementation.

Reuses the same Google Places API (New) Text Search endpoint as Module 4
-- one fewer API/key to manage -- but with restaurant-specific query
phrasing and an `includedType: "restaurant"` filter, and hard dietary
filtering baked into the search phrase itself.
"""

import os

import httpx

from backend.retrieval.common.retry import fetch_json_with_retry
from backend.retrieval.common.text_sanitizer import sanitize_entity_name
from backend.retrieval.restaurants.models import (
    Restaurant,
    RestaurantProviderBadResponseError,
    RestaurantProviderConfigError,
    RestaurantSummary,
)
from backend.retrieval.restaurants.provider import RestaurantProvider

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

FIELD_MASK = (
    "places.id,places.displayName,places.location,places.rating,"
    "places.userRatingCount,places.priceLevel,places.formattedAddress"
)

REQUEST_TIMEOUT_SECONDS = 6.0
MAX_RESULTS_PER_QUERY = 15

# Dietary preference -> search phrase. This is a HARD filter (unlike
# Places' interest tags, which are about relevance ranking): if a user
# says Jain, a restaurant that doesn't fit that phrase should not appear
# at all, not just be ranked lower.
DIETARY_TO_QUERY_PHRASE: dict[str, str] = {
    "vegetarian": "pure vegetarian restaurants",
    "vegan": "vegan restaurants",
    "jain": "jain food restaurants",
    "non_vegetarian": "restaurants",
    "no_preference": "popular restaurants",
}


class GoogleRestaurantsProvider(RestaurantProvider):
    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        self._client = http_client or httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS
        )

    async def get_restaurants(
        self, destination: str, dietary_preference: str
    ) -> RestaurantSummary:
        api_key = self._get_api_key()

        phrase = DIETARY_TO_QUERY_PHRASE.get(
            dietary_preference, DIETARY_TO_QUERY_PHRASE["no_preference"]
        )
        query = f"{phrase} in {destination}, India"

        raw_results = await self._search_text(query, api_key)

        restaurants = [_parse_restaurant(r) for r in raw_results]
        if not restaurants:
            raise RestaurantProviderBadResponseError(
                f"No restaurants found for {destination!r} matching "
                f"dietary preference {dietary_preference!r}"
            )

        return RestaurantSummary(destination=destination, restaurants=restaurants)

    async def _search_text(self, query: str, api_key: str) -> list[dict]:
        async def perform_request() -> httpx.Response:
            return await self._client.post(
                SEARCH_URL,
                json={
                    "textQuery": query,
                    "regionCode": "IN",
                    "includedType": "restaurant",
                    "maxResultCount": MAX_RESULTS_PER_QUERY,
                },
                headers={
                    "X-Goog-Api-Key": api_key,
                    "X-Goog-FieldMask": FIELD_MASK,
                    "Content-Type": "application/json",
                },
            )

        payload = await fetch_json_with_retry(perform_request, service_name="google_restaurants")
        return payload.get("places", [])

    def _get_api_key(self) -> str:
        api_key = os.environ.get("GOOGLE_PLACES_API_KEY")
        if not api_key:
            raise RestaurantProviderConfigError(
                "GOOGLE_PLACES_API_KEY environment variable is not set."
            )
        return api_key

    async def aclose(self) -> None:
        await self._client.aclose()


def _parse_restaurant(raw: dict) -> Restaurant:
    return Restaurant(
        place_id=raw["id"],
        name=sanitize_entity_name(raw.get("displayName", {}).get("text", "Unknown restaurant")),
        latitude=raw["location"]["latitude"],
        longitude=raw["location"]["longitude"],
        rating=raw.get("rating", 0.0),
        user_rating_count=raw.get("userRatingCount", 0),
        price_level=raw.get("priceLevel", "PRICE_LEVEL_UNSPECIFIED"),
        address=raw.get("formattedAddress", ""),
    )
