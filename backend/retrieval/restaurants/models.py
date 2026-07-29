"""
Module 5 support file: data models, the day-assignment function, and
exceptions for Restaurant retrieval.
"""

from pydantic import BaseModel

MAX_RESTAURANTS_PER_DAY = 3

# Raw Google enum -> human-readable display. A user shouldn't ever see
# "PRICE_LEVEL_MODERATE" in a real itinerary -- this is purely a display
# concern, kept out of the Restaurant model itself so the raw value is
# still available for anything that needs it (e.g. future filtering).
PRICE_LEVEL_DISPLAY: dict[str, str] = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "$",
    "PRICE_LEVEL_MODERATE": "$$",
    "PRICE_LEVEL_EXPENSIVE": "$$$",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$",
    "PRICE_LEVEL_UNSPECIFIED": "Price not listed",
}


def friendly_price_level(raw_price_level: str) -> str:
    return PRICE_LEVEL_DISPLAY.get(raw_price_level, "Price not listed")


class Restaurant(BaseModel):
    place_id: str
    name: str
    latitude: float
    longitude: float
    rating: float
    user_rating_count: int
    price_level: str  # raw value from the API, e.g. "PRICE_LEVEL_MODERATE"
    address: str


class RestaurantSummary(BaseModel):
    """
    Provider-agnostic output of the I/O phase: a city-wide, dietary-
    filtered restaurant list. NOT yet assigned to specific days -- that
    happens in a separate, local computation step (see
    assign_restaurants_to_days below), deliberately kept out of this
    class so this object can be produced purely from the API call, with
    no dependency on Places' day-clustering having finished yet.
    """

    destination: str
    restaurants: list[Restaurant]


class RestaurantProviderError(Exception):
    """Base exception for anything that goes wrong retrieving restaurants."""


class RestaurantProviderConfigError(RestaurantProviderError):
    """Raised when required configuration (e.g. an API key) is missing."""


class RestaurantProviderBadResponseError(RestaurantProviderError):
    """Raised when the provider responds but no usable restaurants were found."""


def _squared_distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    """
    Deliberately duplicated from backend/retrieval/places/models.py rather
    than imported. This is the SECOND place this exact tiny function is
    needed (Places clustering, now Restaurant-to-day assignment) -- under
    the "rule of three," two occurrences of a few lines of pure math is a
    reasonable, low-risk duplication to leave alone, especially since
    Places' module is already verified and working; extracting a shared
    geo-utility module can happen later, in a dedicated low-risk cleanup
    pass, if a third use case shows up.
    """
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def assign_restaurants_to_days(
    day_cluster_centers: dict[int, tuple[float, float]],
    restaurants: list[Restaurant],
    max_per_day: int = MAX_RESTAURANTS_PER_DAY,
) -> dict[int, list[Restaurant]]:
    """
    Pure, local, no-network function: given each day's cluster center
    (day_number -> (lat, lon), computed from Module 4's day_clusters
    AFTER that module has finished) and the city-wide restaurant list
    (fetched independently and concurrently by this module), assigns the
    `max_per_day` nearest restaurants to each day.

    This is what lets Restaurant retrieval's expensive API call run
    concurrently with Weather and Places, while still delivering
    per-day-relevant restaurant suggestions -- the dependency on Places'
    output is confined entirely to this cheap, fast, in-memory step.
    """
    assignments: dict[int, list[Restaurant]] = {
        day: [] for day in day_cluster_centers
    }

    for day, center in day_cluster_centers.items():
        ranked = sorted(
            restaurants,
            key=lambda r: _squared_distance((r.latitude, r.longitude), center),
        )
        assignments[day] = ranked[:max_per_day]

    return assignments
