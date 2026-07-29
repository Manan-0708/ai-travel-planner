from backend.extraction.preference_extractor import BudgetTier, InterestTag, TravelProfile
from backend.validation.input_schema import TravelStyle
from backend.budget.calculator import calculate_budget
from backend.response_validation.models import (
    ActivitySlot,
    BadWeatherAlternative,
    DayPlan,
    DayRestaurantMention,
    HiddenGemMention,
    ItineraryOutput,
    ValidationReport,
)
from backend.postprocessing.merger import post_process


def _make_profile():
    return TravelProfile(
        starting_city="Delhi", destination="Manali", num_days=1,
        travel_style=TravelStyle.BACKPACKER, interest_tags=[InterestTag.NATURE],
        budget_tier=BudgetTier.BUDGET, raw_budget=25000,
        dietary_preference="vegetarian", hotel_preference="budget_hotel",
        preferred_transport="bus",
    )


def _make_itinerary(hidden_gem_name="Old Manali Snow Point", day1_morning_location="Hadimba Devi Temple"):
    return ItineraryOutput(
        destination="Manali", num_days=1, best_time_to_visit="October to June",
        days=[DayPlan(
            day=1,
            morning=ActivitySlot(activity="Visit", location=day1_morning_location, notes="notes"),
            afternoon=ActivitySlot(activity="Lunch", location="Southern Souls Cafe", notes="notes"),
            evening=ActivitySlot(activity="Relax", location="Hadimba Devi Temple", notes="notes"),
            restaurants=[DayRestaurantMention(name="Southern Souls Cafe", notes="notes")],
        )],
        hidden_gems=[HiddenGemMention(name=hidden_gem_name, why="quiet spot")],
        packing_list=["Warm clothes"],
        things_to_avoid=["Overspending"],
        bad_weather_alternative=BadWeatherAlternative(trigger="Rain", plan="Stay indoors"),
    )


def test_clean_report_produces_no_warnings_and_keeps_all_hidden_gems():
    profile = _make_profile()
    budget = calculate_budget(profile)
    report = ValidationReport(itinerary=_make_itinerary(), hallucinated_entities=[])

    result = post_process(report, budget, profile)

    assert result.had_hallucinations is False
    assert len(result.hidden_gems) == 1
    assert result.days[0].content_warnings == []


def test_hallucinated_hidden_gem_is_dropped_entirely():
    profile = _make_profile()
    budget = calculate_budget(profile)
    report = ValidationReport(
        itinerary=_make_itinerary(hidden_gem_name="Fake Made Up Palace"),
        hallucinated_entities=["Fake Made Up Palace"],
    )

    result = post_process(report, budget, profile)

    assert result.had_hallucinations is True
    assert len(result.hidden_gems) == 0  # dropped, not just flagged


def test_hallucinated_day_location_is_flagged_not_removed():
    profile = _make_profile()
    budget = calculate_budget(profile)
    report = ValidationReport(
        itinerary=_make_itinerary(day1_morning_location="Fictional Golden Palace"),
        hallucinated_entities=["Fictional Golden Palace"],
    )

    result = post_process(report, budget, profile)

    # The day still has a full morning slot -- NOT removed or nulled.
    assert result.days[0].morning.location == "Fictional Golden Palace"
    # But it IS flagged.
    assert len(result.days[0].content_warnings) == 1
    assert "Fictional Golden Palace" in result.days[0].content_warnings[0]


def test_budget_numbers_come_from_module_6_not_the_llm():
    profile = _make_profile()
    budget = calculate_budget(profile)
    report = ValidationReport(itinerary=_make_itinerary(), hallucinated_entities=[])

    result = post_process(report, budget, profile)

    assert result.summary.total_estimated_cost == budget.total_cost
    assert result.transportation_plan.estimated_cost == budget.transport_cost
    assert result.budget_breakdown == budget


def test_trip_id_is_generated_when_not_provided():
    profile = _make_profile()
    budget = calculate_budget(profile)
    report = ValidationReport(itinerary=_make_itinerary(), hallucinated_entities=[])

    result = post_process(report, budget, profile)

    assert result.trip_id  # non-empty string was generated


def test_trip_id_uses_provided_value_when_given():
    profile = _make_profile()
    budget = calculate_budget(profile)
    report = ValidationReport(itinerary=_make_itinerary(), hallucinated_entities=[])

    result = post_process(report, budget, profile, trip_id="custom-id-123")

    assert result.trip_id == "custom-id-123"
