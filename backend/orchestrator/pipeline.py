"""
The orchestrator: the single place that knows the real sequence and
concurrency of all 12 modules. Everything the demo scripts have been
doing manually, module by module, happens here for real, once.

Module-level singletons for cache and persistence: acceptable for this
project's scale (single process, in-memory backends). A production
deployment with multiple worker processes would need these shared via a
real Redis/Postgres connection instead -- the CacheProvider/TripRepository
interfaces (Module 11) are exactly what makes that swap possible without
touching this file's logic.
"""

import asyncio
import hashlib
from datetime import date

from backend.validation.input_schema import TripRequest
from backend.extraction.preference_extractor import extract_travel_profile
from backend.budget.calculator import calculate_budget
from backend.prompting.context_builder import build_context
from backend.prompting.prompt_builder import build_prompt_pair
from backend.response_validation.validator import validate_response
from backend.postprocessing.merger import post_process
from backend.postprocessing.models import FinalItineraryResponse

from backend.retrieval.weather.open_meteo_client import OpenMeteoWeatherProvider
from backend.retrieval.places.google_places_client import GooglePlacesProvider
from backend.retrieval.restaurants.google_restaurants_client import GoogleRestaurantsProvider
from backend.retrieval.restaurants.models import assign_restaurants_to_days
from backend.llm.gemini_client import GeminiProvider

from backend.caching.in_memory_cache import InMemoryCacheProvider
from backend.persistence.in_memory_repository import InMemoryTripRepository
from backend.observability.logger import new_trace_id, get_logger, log_stage_duration

from backend.orchestrator.cache_keys import (
    PLACES_TTL_SECONDS,
    RESTAURANTS_TTL_SECONDS,
    WEATHER_TTL_SECONDS,
    places_cache_key,
    restaurants_cache_key,
    weather_cache_key,
)
from backend.orchestrator.geo_utils import compute_day_cluster_centers

_cache = InMemoryCacheProvider()
_trip_repository = InMemoryTripRepository()
_logger = get_logger()

# How long a duplicate submission of the EXACT same request body is
# considered "the same request" and served from cache instead of
# re-running the full pipeline (including a second real LLM call).
IDEMPOTENCY_TTL_SECONDS = 3600  # 1 hour


def _compute_idempotency_key(request: TripRequest) -> str:
    """
    A duplicate client submission (e.g. a network hiccup causing a retry,
    or a user double-clicking "submit") would otherwise re-run the ENTIRE
    pipeline again -- including a second real, paid Gemini call and two
    more real Google Places calls, for a request that's byte-for-byte
    identical to one already in flight or recently completed. Hashing the
    validated request body gives a stable key to detect that duplication.
    """
    request_json = request.model_dump_json(exclude_none=True)
    return f"idempotency:{hashlib.sha256(request_json.encode()).hexdigest()}"


async def _get_or_fetch_weather(provider, destination, start_date, num_days):
    key = weather_cache_key(destination, start_date.isoformat(), num_days)
    cached = await _cache.get(key)
    if cached is not None:
        _logger.info(f"Cache HIT for weather: {key}")
        return cached

    _logger.info(f"Cache MISS for weather: {key}")
    result = await provider.get_forecast(destination, start_date, num_days)
    await _cache.set(key, result, WEATHER_TTL_SECONDS)
    return result


async def _get_or_fetch_places(provider, destination, interest_tags, num_days):
    key = places_cache_key(destination, num_days, interest_tags)
    cached = await _cache.get(key)
    if cached is not None:
        _logger.info(f"Cache HIT for places: {key}")
        return cached

    _logger.info(f"Cache MISS for places: {key}")
    result = await provider.get_places(destination, interest_tags, num_days)
    await _cache.set(key, result, PLACES_TTL_SECONDS)
    return result


async def _get_or_fetch_restaurants(provider, destination, dietary_preference):
    key = restaurants_cache_key(destination, dietary_preference)
    cached = await _cache.get(key)
    if cached is not None:
        _logger.info(f"Cache HIT for restaurants: {key}")
        return cached

    _logger.info(f"Cache MISS for restaurants: {key}")
    result = await provider.get_restaurants(destination, dietary_preference)
    await _cache.set(key, result, RESTAURANTS_TTL_SECONDS)
    return result


async def run_pipeline(request: TripRequest) -> FinalItineraryResponse:
    """
    The single public entry point for the whole system. Takes a raw,
    already-Pydantic-validated TripRequest (Module 1's job, done
    automatically by FastAPI before this function is even called) and
    returns the final, validated, hallucination-checked response.
    """
    trace_id = new_trace_id()
    _logger.info(f"Starting pipeline for trip request, trace_id={trace_id}")

    idempotency_key = _compute_idempotency_key(request)
    cached_response = await _cache.get(idempotency_key)
    if cached_response is not None:
        _logger.info(f"Idempotent duplicate detected -- returning cached result, trip_id={cached_response.trip_id}")
        return cached_response

    with log_stage_duration("preference_extraction"):
        profile = extract_travel_profile(request)

    weather_provider = OpenMeteoWeatherProvider()
    places_provider = GooglePlacesProvider()
    restaurants_provider = GoogleRestaurantsProvider()
    llm_provider = GeminiProvider()

    try:
        with log_stage_duration("budget_analysis"):
            budget = calculate_budget(profile)  # synchronous, instant -- no gather needed

        with log_stage_duration("concurrent_retrieval_weather_places_restaurants"):
            # These three have ZERO dependency on each other's output --
            # this is the real concurrency our original architecture
            # design called for, not just a diagram.
            weather, places_summary, restaurant_summary = await asyncio.gather(
                _get_or_fetch_weather(weather_provider, profile.destination, date.today(), profile.num_days),
                _get_or_fetch_places(places_provider, profile.destination, profile.interest_tags, profile.num_days),
                _get_or_fetch_restaurants(restaurants_provider, profile.destination, profile.dietary_preference),
            )

        with log_stage_duration("restaurant_day_assignment"):
            # Local, no-network step -- this is the piece that DOES
            # depend on Places' output, kept deliberately separate from
            # the concurrent I/O above (see Module 5's design notes).
            day_centers = compute_day_cluster_centers(places_summary.day_clusters)
            day_restaurant_assignments = assign_restaurants_to_days(
                day_centers, restaurant_summary.restaurants
            )

        with log_stage_duration("prompt_construction"):
            context = build_context(
                profile=profile,
                weather=weather,
                day_clusters=places_summary.day_clusters,
                hidden_gems=places_summary.hidden_gems,
                day_restaurant_assignments=day_restaurant_assignments,
                budget=budget,
            )
            prompt_pair = build_prompt_pair(context)

        with log_stage_duration("llm_generation"):
            raw_output = await llm_provider.generate_itinerary(
                prompt_pair.system_prompt, prompt_pair.user_prompt
            )

        with log_stage_duration("response_validation"):
            validation_report = validate_response(raw_output, context)

        with log_stage_duration("post_processing"):
            final_response = post_process(validation_report, budget, profile)

        with log_stage_duration("persistence"):
            await _trip_repository.save_trip(final_response)
            await _cache.set(idempotency_key, final_response, IDEMPOTENCY_TTL_SECONDS)

        _logger.info(f"Pipeline completed successfully, trip_id={final_response.trip_id}")
        return final_response

    finally:
        # Every provider owns its own httpx.AsyncClient -- all four MUST
        # be closed here, in a finally block, so a failure partway
        # through the pipeline never leaks an open connection.
        await weather_provider.aclose()
        await places_provider.aclose()
        await restaurants_provider.aclose()
        await llm_provider.aclose()


async def get_trip_by_id(trip_id: str) -> FinalItineraryResponse | None:
    return await _trip_repository.get_trip(trip_id)
