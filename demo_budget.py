"""
demo_budget.py — no network, no API key needed. This module is pure
computation, so this demo runs instantly.

Run from the project root:
    python demo_budget.py
"""

from backend.validation.input_schema import (
    TripRequest,
    TravelStyle,
    DietaryPreference,
    HotelPreference,
    TransportMode,
)
from backend.extraction.preference_extractor import extract_travel_profile
from backend.budget.calculator import calculate_budget


def main() -> None:
    request = TripRequest(
        starting_city="Delhi",
        destination="Manali",
        num_days=5,
        budget=25000,
        travel_style=TravelStyle.BACKPACKER,
        interests=["trekking", "nature", "temples"],
        dietary_preference=DietaryPreference.VEGETARIAN,
        hotel_preference=HotelPreference.BUDGET_HOTEL,
        preferred_transport=TransportMode.BUS,
    )
    profile = extract_travel_profile(request)

    breakdown = calculate_budget(profile)
    print("=== Budget Breakdown ===")
    print(breakdown.model_dump_json(indent=2))

    print(f"\nRoute distance used: {breakdown.estimated_distance_km} km "
          f"({'FALLBACK ESTIMATE' if breakdown.used_estimated_distance else 'curated, verified route'})")

    if breakdown.is_over_budget:
        print(
            f"\n⚠ This trip is estimated to cost ₹{breakdown.difference_from_user_budget:.0f} "
            f"MORE than the stated budget of ₹{breakdown.user_budget:.0f}."
        )
    else:
        print(
            f"\n✓ This trip fits within budget, with ₹{-breakdown.difference_from_user_budget:.0f} "
            f"to spare against the stated budget of ₹{breakdown.user_budget:.0f}."
        )


if __name__ == "__main__":
    main()
