import pytest

from backend.persistence.in_memory_repository import InMemoryTripRepository
from backend.postprocessing.models import (
    BadWeatherAlternative,
    FinalItineraryResponse,
    TransportationPlan,
    TripSummary,
)
from backend.budget.calculator import BudgetBreakdown


def _make_trip(trip_id: str) -> FinalItineraryResponse:
    return FinalItineraryResponse(
        trip_id=trip_id,
        status="completed",
        summary=TripSummary(destination="Manali", num_days=2, total_estimated_cost=16825.6),
        best_time_to_visit="October to June",
        days=[],
        hidden_gems=[],
        budget_breakdown=BudgetBreakdown(
            transport_cost=1000, accommodation_cost=2000, food_cost=1000,
            activities_cost=500, contingency_buffer=450, total_cost=4950,
            estimated_distance_km=500, used_estimated_distance=False,
            user_budget=25000, is_over_budget=False, difference_from_user_budget=-20050,
        ),
        transportation_plan=TransportationPlan(mode="bus", estimated_cost=1000, notes="notes"),
        packing_list=[], things_to_avoid=[],
        bad_weather_alternative=BadWeatherAlternative(trigger="Rain", plan="Stay indoors"),
        had_hallucinations=False,
    )


@pytest.mark.asyncio
async def test_get_trip_returns_none_when_not_found():
    repo = InMemoryTripRepository()

    result = await repo.get_trip("nonexistent-id")

    assert result is None


@pytest.mark.asyncio
async def test_save_then_get_round_trips_correctly():
    repo = InMemoryTripRepository()
    trip = _make_trip("trip-123")

    await repo.save_trip(trip)
    result = await repo.get_trip("trip-123")

    assert result is not None
    assert result.trip_id == "trip-123"
    assert result.summary.destination == "Manali"
