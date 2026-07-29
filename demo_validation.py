"""
demo_validation.py — no new API calls needed. Reuses the ACTUAL real
Gemini output obtained in Module 8's demo (copy-pasted verbatim below),
run through Module 9's validator against the same TravelContext that
generated it. This proves the validator on genuine, unscripted LLM
output, then deliberately corrupts a copy to prove hallucination
detection actually works, not just that it always says "clean."

Run from the project root:
    python demo_validation.py
"""

import copy
import json
from datetime import date

from backend.extraction.preference_extractor import TravelProfile, InterestTag, BudgetTier
from backend.validation.input_schema import TravelStyle
from backend.retrieval.weather.models import DailyForecast, WeatherSummary
from backend.retrieval.places.models import DayCluster, PointOfInterest
from backend.retrieval.restaurants.models import Restaurant
from backend.budget.calculator import calculate_budget
from backend.prompting.context_builder import build_context
from backend.response_validation.validator import validate_response
from backend.response_validation.models import SchemaValidationError

# This is the ACTUAL real output Gemini returned in the Module 8 demo --
# not fabricated for this test.
REAL_GEMINI_OUTPUT = {
    "destination": "Manali",
    "num_days": 2,
    "best_time_to_visit": "October to June for pleasant weather and snow views, avoiding heavy monsoons.",
    "days": [
        {
            "day": 1,
            "morning": {"activity": "Explore the adventure site and historic temple", "location": "Hadimba Devi Temple",
                        "notes": "Weather forecast is Thunderstorm with rain probability 60.0% and temperatures from 16.0 to 25.0C."},
            "afternoon": {"activity": "Relax and dine", "location": "Southern Souls Cafe",
                          "notes": "Enjoy vegetarian meals at this inexpensive cafe (rating 4.9)."},
            "evening": {"activity": "Leisure walk around the area", "location": "Hadimba Devi Temple",
                        "notes": "Take in the evening atmosphere."},
            "restaurants": [{"name": "Southern Souls Cafe", "notes": "Inexpensive, highly rated vegetarian-friendly dining option."}],
        },
        {
            "day": 2,
            "morning": {"activity": "Adventure activities", "location": "Solang Valley",
                        "notes": "Weather forecast is Partly cloudy with rain probability 20.0% and temperatures from 17.0 to 26.0C."},
            "afternoon": {"activity": "Lunch break", "location": "Madras Cafe", "notes": "Dine at Madras Cafe (rating 4.6)."},
            "evening": {"activity": "Evening relaxation", "location": "Solang Valley", "notes": "Wrap up the day with scenic views."},
            "restaurants": [{"name": "Madras Cafe", "notes": "Well-rated restaurant for a satisfying meal."}],
        },
    ],
    "hidden_gems": [{"name": "Old Manali Snow Point", "why": "Rating 4.6 with only 427 reviews, making it less crowded than typical attractions."}],
    "packing_list": ["Rain gear due to 60.0% rain probability on Day 1", "Comfortable walking shoes", "Warm layers for cooler mountain temperatures"],
    "things_to_avoid": ["Ignoring thunderstorm warnings on Day 1", "Overspending outside the budgeted amount"],
    "bad_weather_alternative": {"trigger": "Thunderstorm and 60.0% rain probability on Day 1",
                                 "plan": "Spend extra time indoors at Southern Souls Cafe and explore covered areas around Hadimba Devi Temple until weather clears."},
}


def build_matching_context():
    """Reconstructs the exact same TravelContext used to generate the real output above."""
    profile = TravelProfile(
        starting_city="Delhi", destination="Manali", num_days=2,
        travel_style=TravelStyle.BACKPACKER, interest_tags=[InterestTag.NATURE],
        budget_tier=BudgetTier.LUXURY,
        raw_budget=25000, dietary_preference="vegetarian", hotel_preference="budget_hotel", preferred_transport="bus",
    )
    weather = WeatherSummary(
        city="Manali",
        daily_forecasts=[
            DailyForecast(forecast_date=date(2026, 8, 1), min_temp_c=16, max_temp_c=25, precipitation_probability_pct=60, condition="Thunderstorm"),
            DailyForecast(forecast_date=date(2026, 8, 2), min_temp_c=17, max_temp_c=26, precipitation_probability_pct=20, condition="Partly cloudy"),
        ],
        is_rain_risk=True,
    )
    interest_tag = profile.interest_tags[0]
    day_clusters = [
        DayCluster(day_number=1, points_of_interest=[
            PointOfInterest(place_id="p1", name="Hadimba Devi Temple", category=interest_tag,
                            latitude=32.24, longitude=77.19, rating=4.6, user_rating_count=49523, address="Manali", is_hidden_gem=False),
        ]),
        DayCluster(day_number=2, points_of_interest=[
            PointOfInterest(place_id="p2", name="Solang Valley", category=interest_tag,
                            latitude=32.32, longitude=77.15, rating=4.6, user_rating_count=20759, address="Manali", is_hidden_gem=False),
        ]),
    ]
    hidden_gems = [
        PointOfInterest(place_id="h1", name="Old Manali Snow Point", category=interest_tag,
                        latitude=32.25, longitude=77.18, rating=4.6, user_rating_count=427, address="Manali", is_hidden_gem=True),
    ]
    day_restaurants = {
        1: [Restaurant(place_id="r1", name="Southern Souls Cafe", latitude=32.24, longitude=77.19,
                       rating=4.9, user_rating_count=2097, price_level="PRICE_LEVEL_INEXPENSIVE", address="Manali")],
        2: [Restaurant(place_id="r2", name="Madras Cafe", latitude=32.24, longitude=77.19,
                       rating=4.6, user_rating_count=2008, price_level="PRICE_LEVEL_UNSPECIFIED", address="Manali")],
    }
    budget = calculate_budget(profile)

    return build_context(
        profile=profile, weather=weather, day_clusters=day_clusters,
        hidden_gems=hidden_gems, day_restaurant_assignments=day_restaurants, budget=budget,
    )


def main() -> None:
    context = build_matching_context()

    print("=== Validating the REAL Gemini output from Module 8 ===")
    report = validate_response(REAL_GEMINI_OUTPUT, context)
    print(f"Schema valid: yes (no exception raised)")
    print(f"Is clean (no hallucinations): {report.is_clean}")
    print(f"Hallucinated entities: {report.hallucinated_entities}")

    print("\n=== Now deliberately corrupting a copy with a fake location ===")
    corrupted = copy.deepcopy(REAL_GEMINI_OUTPUT)
    corrupted["days"][0]["afternoon"]["location"] = "The Fictional Golden Palace of Manali"

    corrupted_report = validate_response(corrupted, context)
    print(f"Is clean: {corrupted_report.is_clean}")
    print(f"Hallucinated entities: {corrupted_report.hallucinated_entities}")

    print("\n=== Now testing a schema failure (missing required fields) ===")
    try:
        validate_response({"destination": "Manali"}, context)
    except SchemaValidationError as exc:
        print(f"Correctly rejected: {str(exc)[:150]}...")


if __name__ == "__main__":
    main()
