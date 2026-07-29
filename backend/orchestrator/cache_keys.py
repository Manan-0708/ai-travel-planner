"""
Orchestrator support: cache key construction and TTLs for the cache-
aside pattern (check cache -> call provider on miss -> populate cache).

Each key deliberately encodes every input that affects the cached
result. This matters more than it might look: the Places cache key
includes num_days and interest_tags, not just destination, because
Module 4's clustering output genuinely depends on num_days (k in
k-means), and different interest tags produce a different POI list
entirely. Caching only by destination would silently serve one
request's cached result to a different request shape.
"""

from backend.extraction.preference_extractor import InterestTag

# TTLs chosen per data volatility, per our original architecture notes:
# weather changes hour to hour, POIs/restaurants are relatively stable.
WEATHER_TTL_SECONDS = 6 * 3600        # 6 hours
PLACES_TTL_SECONDS = 7 * 24 * 3600    # 7 days
RESTAURANTS_TTL_SECONDS = 3 * 24 * 3600  # 3 days -- ratings/hours drift
                                          # a bit faster than static POIs


def weather_cache_key(destination: str, start_date_iso: str, num_days: int) -> str:
    return f"weather:{destination.strip().lower()}:{start_date_iso}:{num_days}"


def places_cache_key(
    destination: str, num_days: int, interest_tags: list[InterestTag]
) -> str:
    tags_component = "-".join(sorted(tag.value for tag in interest_tags))
    return f"places:{destination.strip().lower()}:{num_days}:{tags_component}"


def restaurants_cache_key(destination: str, dietary_preference: str) -> str:
    return f"restaurants:{destination.strip().lower()}:{dietary_preference}"
