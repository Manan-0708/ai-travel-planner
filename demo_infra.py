"""
demo_infra.py — demonstrates caching (hit vs miss), persistence
(save/retrieve a real FinalItineraryResponse from Module 10's demo), and
structured logging with trace ID propagation across simulated pipeline
stages, all together.

Run from the project root:
    python demo_infra.py
"""

import asyncio
import time

from backend.caching.in_memory_cache import InMemoryCacheProvider
from backend.persistence.in_memory_repository import InMemoryTripRepository
from backend.observability.logger import log_stage_duration, new_trace_id


call_count = 0


async def expensive_weather_call(cache: InMemoryCacheProvider, city: str):
    """Simulates an expensive third-party API call, guarded by cache."""
    global call_count
    cache_key = f"weather:{city.lower()}"

    cached = await cache.get(cache_key)
    if cached is not None:
        print(f"  CACHE HIT for {city} -- no real API call made")
        return cached

    print(f"  CACHE MISS for {city} -- making a real (simulated) API call...")
    call_count += 1
    result = {"city": city, "temp_c": 22}  # pretend this cost real money/time
    await cache.set(cache_key, result, ttl_seconds=6 * 3600)  # 6hr TTL, per our weather design
    return result


async def main() -> None:
    trace_id = new_trace_id()
    print(f"=== Trace ID for this simulated request: {trace_id} ===\n")

    with log_stage_duration("weather_retrieval"):
        cache = InMemoryCacheProvider()
        print("First call for Manali:")
        await expensive_weather_call(cache, "Manali")
        print("Second call for Manali (should hit cache this time):")
        await expensive_weather_call(cache, "Manali")
        print("First call for a DIFFERENT city (Goa) -- should be a miss:")
        await expensive_weather_call(cache, "Goa")

    print(f"\nTotal real API calls made: {call_count} (should be 2, not 3 -- the repeat Manali call was cached)\n")

    with log_stage_duration("persistence_round_trip"):
        from demo_postprocessing import build_matching_context
        from backend.response_validation.validator import validate_response
        from backend.postprocessing.merger import post_process
        from backend.extraction.preference_extractor import TravelProfile, InterestTag, BudgetTier
        from backend.validation.input_schema import TravelStyle
        from backend.budget.calculator import calculate_budget
        from demo_validation import REAL_GEMINI_OUTPUT

        context = build_matching_context()
        profile = TravelProfile(
            starting_city="Delhi", destination="Manali", num_days=2,
            travel_style=TravelStyle.BACKPACKER, interest_tags=[InterestTag.NATURE],
            budget_tier=BudgetTier.LUXURY, raw_budget=25000,
            dietary_preference="vegetarian", hotel_preference="budget_hotel",
            preferred_transport="bus",
        )
        budget = calculate_budget(profile)
        report = validate_response(REAL_GEMINI_OUTPUT, context)
        final_trip = post_process(report, budget, profile)

        repo = InMemoryTripRepository()
        await repo.save_trip(final_trip)
        print(f"Saved trip with id: {final_trip.trip_id}")

        retrieved = await repo.get_trip(final_trip.trip_id)
        print(f"Retrieved trip destination: {retrieved.summary.destination}")
        print(f"Retrieved trip matches saved trip: {retrieved.trip_id == final_trip.trip_id}")

    print(f"\n=== Every log line above shares trace_id: {trace_id} ===")
    print("(Check the JSON log output printed by log_stage_duration -- every line shares this trace_id)")


if __name__ == "__main__":
    asyncio.run(main())
