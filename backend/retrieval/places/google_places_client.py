"""
Module 4: Places Retrieval -- the concrete implementation.

Uses the Google Places API (New), specifically the Text Search endpoint,
which lets us describe what we want in a natural-language-ish query (e.g.
"heritage monuments in Manali, India") and resolves the destination name
AND finds relevant places in a single call -- no separate geocoding step
needed, unlike Module 3's two-step weather flow.

Requires an API key: set the GOOGLE_PLACES_API_KEY environment variable
(see .env.example). Google Places has a free monthly usage credit, but
does require billing to be enabled on the Google Cloud project -- a real
API key, unlike Open-Meteo, is mandatory here.
"""

import os

import httpx

from backend.extraction.preference_extractor import InterestTag
from backend.retrieval.common.retry import fetch_json_with_retry
from backend.retrieval.common.text_sanitizer import sanitize_entity_name
from backend.retrieval.places.models import (
    DayCluster,
    HIDDEN_GEM_MAX_REVIEW_COUNT,
    HIDDEN_GEM_MIN_RATING,
    MAX_HIDDEN_GEMS_RETURNED,
    PlacesProviderBadResponseError,
    PlacesProviderConfigError,
    PlacesSummary,
    PointOfInterest,
    cluster_pois_by_day,
)
from backend.retrieval.places.provider import PlacesProvider

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

# Field mask is REQUIRED by the Places API (New) -- it charges differently
# depending on which fields you request, and rejects requests with no
# mask at all. Requesting only what we actually use keeps cost minimal.
FIELD_MASK = (
    "places.id,places.displayName,places.location,"
    "places.rating,places.userRatingCount,places.formattedAddress"
)

REQUEST_TIMEOUT_SECONDS = 6.0
MAX_RESULTS_PER_QUERY = 10

# A DEDICATED search phrase specifically for offbeat/lesser-known spots,
# issued as ONE extra query per request -- previously, "hidden gems" were
# found only by filtering the SAME general interest-tag search results
# post-hoc (high rating, low review count). This adds an actual targeted
# search for the thing we want, rather than relying entirely on filtering
# a result set that was never searched for offbeat places to begin with.
# Trade-off: one additional API call per request (more latency/cost) for
# a real improvement in hidden-gem discovery quality.
HIDDEN_GEM_SEARCH_PHRASE = "offbeat hidden local spots not touristy"

# Maps our canonical interest tags (from Module 2) to a natural-language
# search phrase Google's Text Search endpoint understands well. This is
# the Places equivalent of Weather's KNOWN_DESTINATION_COORDINATES --
# a small, explicit, human-curated table rather than clever logic.
INTEREST_TAG_TO_QUERY_PHRASE: dict[InterestTag, str] = {
    InterestTag.HERITAGE: "heritage monuments and historical sites",
    InterestTag.NATURE: "nature spots and scenic viewpoints",
    InterestTag.ADVENTURE: "adventure activities and trekking spots",
    InterestTag.FOOD: "famous food streets and local food spots",
    InterestTag.SHOPPING: "shopping markets and bazaars",
    InterestTag.SPIRITUAL: "temples and spiritual sites",
    InterestTag.NIGHTLIFE: "nightlife spots and bars",
    InterestTag.ART_CULTURE: "art galleries and museums",
    InterestTag.RELAXATION: "spas and relaxing retreats",
    InterestTag.GENERAL_SIGHTSEEING: "top tourist attractions",
}


class GooglePlacesProvider(PlacesProvider):
    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        # Same dependency-injection seam as Module 3's provider -- lets
        # tests supply a fake client instead of hitting the real network.
        self._client = http_client or httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS
        )

    async def get_places(
        self, destination: str, interest_tags: list[InterestTag], num_days: int
    ) -> PlacesSummary:
        api_key = self._get_api_key()

        # Keyed by place_id to deduplicate: the same POI can legitimately
        # show up under multiple interest tags (e.g. a fort with a
        # market inside might match both "heritage" and "shopping").
        all_pois: dict[str, PointOfInterest] = {}

        for tag in interest_tags:
            phrase = INTEREST_TAG_TO_QUERY_PHRASE.get(
                tag, INTEREST_TAG_TO_QUERY_PHRASE[InterestTag.GENERAL_SIGHTSEEING]
            )
            query = f"{phrase} in {destination}, India"
            raw_results = await self._search_text(query, api_key)

            for raw_place in raw_results:
                poi = _parse_poi(raw_place, tag)
                if poi.place_id not in all_pois:
                    all_pois[poi.place_id] = poi

        # Dedicated hidden-gem search: a targeted query for offbeat spots,
        # not just a filter over the general interest results above.
        # Tagged GENERAL_SIGHTSEEING since it doesn't map to a specific
        # user interest -- the is_hidden_gem flag (computed in _parse_poi
        # from rating/review-count) is what actually matters here, not
        # the category tag.
        hidden_gem_query = f"{HIDDEN_GEM_SEARCH_PHRASE} in {destination}, India"
        hidden_gem_results = await self._search_text(hidden_gem_query, api_key)
        for raw_place in hidden_gem_results:
            poi = _parse_poi(raw_place, InterestTag.GENERAL_SIGHTSEEING)
            if poi.place_id not in all_pois:
                all_pois[poi.place_id] = poi

        poi_list = list(all_pois.values())
        if not poi_list:
            raise PlacesProviderBadResponseError(
                f"No places found for {destination!r} matching the given interests"
            )

        clustered = cluster_pois_by_day(poi_list, num_days)
        day_clusters = [
            DayCluster(day_number=day + 1, points_of_interest=clustered[day])
            for day in range(num_days)
        ]

        hidden_gems = [poi for poi in poi_list if poi.is_hidden_gem][
            :MAX_HIDDEN_GEMS_RETURNED
        ]

        return PlacesSummary(
            destination=destination,
            day_clusters=day_clusters,
            hidden_gems=hidden_gems,
        )

    async def _search_text(self, query: str, api_key: str) -> list[dict]:
        async def perform_request() -> httpx.Response:
            return await self._client.post(
                SEARCH_URL,
                json={
                    "textQuery": query,
                    "regionCode": "IN",
                    "maxResultCount": MAX_RESULTS_PER_QUERY,
                },
                headers={
                    "X-Goog-Api-Key": api_key,
                    "X-Goog-FieldMask": FIELD_MASK,
                    "Content-Type": "application/json",
                },
            )

        payload = await fetch_json_with_retry(perform_request, service_name="google_places")
        return payload.get("places", [])

    def _get_api_key(self) -> str:
        api_key = os.environ.get("GOOGLE_PLACES_API_KEY")
        if not api_key:
            raise PlacesProviderConfigError(
                "GOOGLE_PLACES_API_KEY environment variable is not set. "
                "See .env.example for setup instructions."
            )
        return api_key

    async def aclose(self) -> None:
        await self._client.aclose()


def _parse_poi(raw_place: dict, tag: InterestTag) -> PointOfInterest:
    rating = raw_place.get("rating", 0.0)
    review_count = raw_place.get("userRatingCount", 0)

    # Hidden gem heuristic: good rating, but not yet widely reviewed.
    # review_count > 0 guard avoids flagging places with NO reviews at
    # all as "hidden gems" -- that's just missing data, not a discovery.
    is_hidden_gem = (
        rating >= HIDDEN_GEM_MIN_RATING
        and 0 < review_count <= HIDDEN_GEM_MAX_REVIEW_COUNT
    )

    return PointOfInterest(
        place_id=raw_place["id"],
        name=sanitize_entity_name(raw_place.get("displayName", {}).get("text", "Unknown place")),
        category=tag,
        latitude=raw_place["location"]["latitude"],
        longitude=raw_place["location"]["longitude"],
        rating=rating,
        user_rating_count=review_count,
        address=raw_place.get("formattedAddress", ""),
        is_hidden_gem=is_hidden_gem,
    )
