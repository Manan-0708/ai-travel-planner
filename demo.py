from pydantic import ValidationError

from backend.validation.input_schema import (
    TripRequest,
    TravelStyle,
    DietaryPreference,
    HotelPreference,
    TransportMode,
)
from backend.extraction.preference_extractor import extract_travel_profile


def main() -> None:
    raw_input = {
        "starting_city": "  delhi ",
        "destination": "Manali",
        "num_days": 5,
        "budget": 25000,
        "travel_style": TravelStyle.BACKPACKER,
        "interests": ["old temples", "street food", "trekking"],
        "dietary_preference": DietaryPreference.VEGETARIAN,
        "hotel_preference": HotelPreference.BUDGET_HOTEL,
        "preferred_transport": TransportMode.BUS,
    }

    trip_request = TripRequest(**raw_input)
    print("=== Module 1 output (validated TripRequest) ===")
    print(trip_request.model_dump_json(indent=2))
    print(f"\nNotice starting_city was cleaned: {trip_request.starting_city!r}\n")

    profile = extract_travel_profile(trip_request)
    print("=== Module 2 output (normalized TravelProfile) ===")
    print(profile.model_dump_json(indent=2))

    print("\n=== Deliberately invalid input, to see Module 1 reject it ===")
    bad_input = dict(raw_input)
    bad_input["num_days"] = 45
    bad_input["destination"] = "delhi"

    try:
        TripRequest(**bad_input)
    except ValidationError as exc:
        print("Validation correctly rejected the request:")
        print(exc)


if __name__ == "__main__":
    main()
