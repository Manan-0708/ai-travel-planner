"""
Unit tests for calculate_budget and estimate_route_distance_km. Pure
functions, no mocking, no async -- the simplest test file in the project
so far, which is itself worth noticing: this module's simplicity is a
direct result of keeping it deterministic and dependency-free.
"""

from backend.extraction.preference_extractor import BudgetTier, InterestTag
from backend.validation.input_schema import TravelStyle
from backend.budget.calculator import calculate_budget, estimate_route_distance_km
from backend.extraction.preference_extractor import TravelProfile


def _make_profile(**overrides) -> TravelProfile:
    defaults = dict(
        starting_city="Delhi",
        destination="Manali",
        num_days=5,
        travel_style=TravelStyle.BACKPACKER,
        interest_tags=[InterestTag.NATURE],
        budget_tier=BudgetTier.BUDGET,
        raw_budget=25000,
        dietary_preference="vegetarian",
        hotel_preference="budget_hotel",
        preferred_transport="bus",
    )
    defaults.update(overrides)
    return TravelProfile(**defaults)


def test_estimate_route_distance_uses_curated_table_both_directions():
    forward, used_fallback_1 = estimate_route_distance_km("Delhi", "Manali")
    reverse, used_fallback_2 = estimate_route_distance_km("Manali", "Delhi")

    assert forward == reverse == 540
    assert used_fallback_1 is False
    assert used_fallback_2 is False


def test_estimate_route_distance_falls_back_for_unknown_route():
    distance, used_fallback = estimate_route_distance_km("Timbuktu", "Nowhereville")

    assert used_fallback is True
    assert distance == 500  # DEFAULT_ROUTE_DISTANCE_KM


def test_calculate_budget_produces_positive_itemized_costs():
    profile = _make_profile()
    breakdown = calculate_budget(profile)

    assert breakdown.transport_cost > 0
    assert breakdown.accommodation_cost > 0
    assert breakdown.food_cost > 0
    assert breakdown.activities_cost > 0
    assert breakdown.contingency_buffer > 0
    # Total must equal the sum of parts (sanity check on the arithmetic itself)
    expected_total = round(
        breakdown.transport_cost
        + breakdown.accommodation_cost
        + breakdown.food_cost
        + breakdown.activities_cost
        + breakdown.contingency_buffer,
        2,
    )
    assert breakdown.total_cost == expected_total


def test_luxury_tier_costs_more_than_budget_tier():
    budget_profile = _make_profile(budget_tier=BudgetTier.BUDGET, raw_budget=100000)
    luxury_profile = _make_profile(budget_tier=BudgetTier.LUXURY, raw_budget=100000)

    budget_breakdown = calculate_budget(budget_profile)
    luxury_breakdown = calculate_budget(luxury_profile)

    assert luxury_breakdown.total_cost > budget_breakdown.total_cost


def test_over_budget_flag_is_set_correctly():
    tight_profile = _make_profile(raw_budget=100)  # unrealistically low
    breakdown = calculate_budget(tight_profile)

    assert breakdown.is_over_budget is True
    assert breakdown.difference_from_user_budget > 0


def test_under_budget_flag_is_set_correctly():
    generous_profile = _make_profile(raw_budget=10_000_000)
    breakdown = calculate_budget(generous_profile)

    assert breakdown.is_over_budget is False
    assert breakdown.difference_from_user_budget < 0


def test_more_days_increases_food_and_accommodation_cost():
    short_trip = _make_profile(num_days=2, raw_budget=100000)
    long_trip = _make_profile(num_days=10, raw_budget=100000)

    short_breakdown = calculate_budget(short_trip)
    long_breakdown = calculate_budget(long_trip)

    assert long_breakdown.food_cost > short_breakdown.food_cost
    assert long_breakdown.accommodation_cost > short_breakdown.accommodation_cost
