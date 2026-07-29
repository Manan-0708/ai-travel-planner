from enum import Enum
from pydantic import BaseModel, Field, field_validator, model_validator


class TravelStyle(str, Enum):
    BACKPACKER = "backpacker"
    BUDGET = "budget"
    MID_RANGE = "mid_range"
    LUXURY = "luxury"


class DietaryPreference(str, Enum):
    VEGETARIAN = "vegetarian"
    VEGAN = "vegan"
    JAIN = "jain"
    NON_VEGETARIAN = "non_vegetarian"
    NO_PREFERENCE = "no_preference"


class HotelPreference(str, Enum):
    HOSTEL = "hostel"
    BUDGET_HOTEL = "budget_hotel"
    MID_RANGE_HOTEL = "mid_range_hotel"
    LUXURY_HOTEL = "luxury_hotel"
    HOMESTAY = "homestay"


class TransportMode(str, Enum):
    TRAIN = "train"
    BUS = "bus"
    FLIGHT = "flight"
    CAR = "car"
    ANY = "any"


MIN_INTERESTS = 1
MAX_INTERESTS = 10


class TripRequest(BaseModel):
    """
    The single source of truth for what a valid /trips request looks like.
    Used both to validate incoming requests and to auto-generate OpenAPI
    docs when this is wired into FastAPI.
    """

    starting_city: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="City the traveller is departing from, e.g. 'Delhi'",
    )
    destination: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Destination city or region, e.g. 'Manali'",
    )
    num_days: int = Field(
        ...,
        ge=1,
        le=30,
        description="Trip length in days. Capped at 30 -- beyond that, "
        "day-wise itinerary generation stops being a coherent product.",
    )
    budget: float = Field(
        ...,
        gt=0,
        description="Total trip budget in INR. Must be strictly positive.",
    )
    travel_style: TravelStyle
    interests: list[str] = Field(
        ...,
        min_length=MIN_INTERESTS,
        max_length=MAX_INTERESTS,
    )
    dietary_preference: DietaryPreference
    hotel_preference: HotelPreference
    preferred_transport: TransportMode

    @field_validator("starting_city", "destination")
    @classmethod
    def strip_and_titlecase(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("City name cannot be blank or whitespace only")
        return cleaned.title()

    @field_validator("interests")
    @classmethod
    def clean_interests(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty interest is required")
        return cleaned

    @model_validator(mode="after")
    def starting_city_must_differ_from_destination(self) -> "TripRequest":
        if self.starting_city.lower() == self.destination.lower():
            raise ValueError("Starting city and destination must be different")
        return self

    @model_validator(mode="after")
    def sanity_check_budget_against_days(self) -> "TripRequest":
        MIN_PER_DAY_INR = 300
        if self.budget < self.num_days * MIN_PER_DAY_INR:
            raise ValueError(
                f"Budget is unrealistically low for {self.num_days} day(s); "
                f"minimum expected is {self.num_days * MIN_PER_DAY_INR} INR"
            )
        return self
