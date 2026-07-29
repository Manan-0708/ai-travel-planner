from datetime import date

import pytest

from backend.extraction.preference_extractor import BudgetTier, InterestTag, TravelProfile
from backend.validation.input_schema import TravelStyle
from backend.retrieval.weather.models import DailyForecast, WeatherSummary
from backend.retrieval.places.models import DayCluster, PointOfInterest
from backend.retrieval.restaurants.models import Restaurant
from backend.budget.calculator import calculate_budget
from backend.prompting.context_builder import build_context
from backend.response_validation.models import SchemaValidationError
from backend.response_validation.validator import validate_response


def _make_context():
    profile = TravelProfile(
        starting_city="Delhi", destination="Manali", num_days=1,
        travel_style=TravelStyle.BACKPACKER, interest_tags=[InterestTag.NATURE],
        budget_tier=BudgetTier.BUDGET, raw_budget=25000,
        dietary_preference="vegetarian", hotel_preference="budget_hotel",
        preferred_transport="bus",
    )
    weather = WeatherSummary(
        city="Manali",
        daily_forecasts=[DailyForecast(forecast_date=date(2026, 8, 1), min_temp_c=15,
                         max_temp_c=24, precipitation_probability_pct=20, condition="Clear sky")],
        is_rain_risk=False,
    )
    day_clusters = [DayCluster(day_number=1, points_of_interest=[
        PointOfInterest(place_id="p1", name="Hadimba Devi Temple", category=InterestTag.HERITAGE,
                        latitude=32.24, longitude=77.19, rating=4.6, user_rating_count=49523,
                        address="Manali", is_hidden_gem=False),
    ])]
    restaurants_by_day = {1: [Restaurant(place_id="r1", name="Southern Souls Cafe",
                         latitude=32.24, longitude=77.19, rating=4.9, user_rating_count=2097,
                         price_level="PRICE_LEVEL_INEXPENSIVE", address="Manali")]}
    budget = calculate_budget(profile)

    return build_context(
        profile=profile, weather=weather, day_clusters=day_clusters,
        hidden_gems=[], day_restaurant_assignments=restaurants_by_day, budget=budget,
    )


VALID_ITINERARY = {
    "destination": "Manali",
    "num_days": 1,
    "best_time_to_visit": "October to June",
    "days": [
        {
            "day": 1,
            "morning": {"activity": "Visit temple", "location": "Hadimba Devi Temple", "notes": "Historic site"},
            "afternoon": {"activity": "Lunch", "location": "Southern Souls Cafe", "notes": "Great food"},
            "evening": {"activity": "Relax", "location": "Hadimba Devi Temple", "notes": "Evening walk"},
            "restaurants": [{"name": "Southern Souls Cafe", "notes": "Inexpensive"}],
        }
    ],
    "hidden_gems": [],
    "packing_list": ["Warm clothes"],
    "things_to_avoid": ["Overspending"],
    "bad_weather_alternative": {"trigger": "Rain", "plan": "Stay indoors"},
}


def test_valid_grounded_output_produces_clean_report():
    context = _make_context()

    report = validate_response(VALID_ITINERARY, context)

    assert report.is_clean is True
    assert report.hallucinated_entities == []


def test_hallucinated_location_is_detected():
    context = _make_context()
    hallucinated = dict(VALID_ITINERARY)
    hallucinated["days"] = [dict(VALID_ITINERARY["days"][0])]
    hallucinated["days"][0]["morning"] = {
        "activity": "Visit", "location": "Ancient Shiva Caves of Legend", "notes": "Made up"
    }

    report = validate_response(hallucinated, context)

    assert report.is_clean is False
    assert "Ancient Shiva Caves of Legend" in report.hallucinated_entities


def test_malformed_schema_raises_schema_validation_error():
    context = _make_context()
    broken_output = {"destination": "Manali"}  # missing every required field

    with pytest.raises(SchemaValidationError):
        validate_response(broken_output, context)


def test_minor_paraphrase_is_not_flagged_as_hallucination():
    context = _make_context()
    paraphrased = dict(VALID_ITINERARY)
    paraphrased["days"] = [dict(VALID_ITINERARY["days"][0])]
    paraphrased["days"][0]["morning"] = {
        "activity": "Visit", "location": "Hadimba Temple", "notes": "Slightly reworded name"
    }

    report = validate_response(paraphrased, context)

    assert report.is_clean is True
