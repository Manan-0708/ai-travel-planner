from enum import Enum
from pydantic import BaseModel

from backend.validation.input_schema import TripRequest, TravelStyle


class InterestTag(str, Enum):
    HERITAGE = "heritage"
    NATURE = "nature"
    ADVENTURE = "adventure"
    FOOD = "food"
    SHOPPING = "shopping"
    SPIRITUAL = "spiritual"
    NIGHTLIFE = "nightlife"
    ART_CULTURE = "art_culture"
    RELAXATION = "relaxation"
    GENERAL_SIGHTSEEING = "general_sightseeing"


class BudgetTier(str, Enum):
    BUDGET = "budget"
    MID_RANGE = "mid_range"
    LUXURY = "luxury"


_KEYWORD_TO_TAG: dict[str, InterestTag] = {
    "temple": InterestTag.HERITAGE,
    "fort": InterestTag.HERITAGE,
    "palace": InterestTag.HERITAGE,
    "monument": InterestTag.HERITAGE,
    "heritage": InterestTag.HERITAGE,
    "history": InterestTag.HERITAGE,
    "mountain": InterestTag.NATURE,
    "lake": InterestTag.NATURE,
    "beach": InterestTag.NATURE,
    "wildlife": InterestTag.NATURE,
    "nature": InterestTag.NATURE,
    "trek": InterestTag.ADVENTURE,
    "trekking": InterestTag.ADVENTURE,
    "hiking": InterestTag.ADVENTURE,
    "adventure": InterestTag.ADVENTURE,
    "rafting": InterestTag.ADVENTURE,
    "paragliding": InterestTag.ADVENTURE,
    "food": InterestTag.FOOD,
    "street food": InterestTag.FOOD,
    "cuisine": InterestTag.FOOD,
    "restaurant": InterestTag.FOOD,
    "shopping": InterestTag.SHOPPING,
    "market": InterestTag.SHOPPING,
    "spiritual": InterestTag.SPIRITUAL,
    "temple visit": InterestTag.SPIRITUAL,
    "meditation": InterestTag.SPIRITUAL,
    "yoga": InterestTag.SPIRITUAL,
    "nightlife": InterestTag.NIGHTLIFE,
    "clubs": InterestTag.NIGHTLIFE,
    "bars": InterestTag.NIGHTLIFE,
    "art": InterestTag.ART_CULTURE,
    "museum": InterestTag.ART_CULTURE,
    "culture": InterestTag.ART_CULTURE,
    "relax": InterestTag.RELAXATION,
    "relaxation": InterestTag.RELAXATION,
    "spa": InterestTag.RELAXATION,
}


def extract_interest_tags(raw_interests: list[str]) -> list[InterestTag]:
    matched: set[InterestTag] = set()

    for raw_phrase in raw_interests:
        phrase_lower = raw_phrase.lower()
        for keyword, tag in _KEYWORD_TO_TAG.items():
            if keyword in phrase_lower:
                matched.add(tag)

    if not matched:
        return [InterestTag.GENERAL_SIGHTSEEING]

    return sorted(matched, key=lambda tag: tag.value)


def bucket_budget_tier(budget: float, num_days: int) -> BudgetTier:
    per_day = budget / num_days

    if per_day < 2000:
        return BudgetTier.BUDGET
    elif per_day < 6000:
        return BudgetTier.MID_RANGE
    else:
        return BudgetTier.LUXURY


class TravelProfile(BaseModel):
    starting_city: str
    destination: str
    num_days: int
    travel_style: TravelStyle
    interest_tags: list[InterestTag]
    budget_tier: BudgetTier
    raw_budget: float
    dietary_preference: str
    hotel_preference: str
    preferred_transport: str


def extract_travel_profile(request: TripRequest) -> TravelProfile:
    return TravelProfile(
        starting_city=request.starting_city,
        destination=request.destination,
        num_days=request.num_days,
        travel_style=request.travel_style,
        interest_tags=extract_interest_tags(request.interests),
        budget_tier=bucket_budget_tier(request.budget, request.num_days),
        raw_budget=request.budget,
        dietary_preference=request.dietary_preference.value,
        hotel_preference=request.hotel_preference.value,
        preferred_transport=request.preferred_transport.value,
    )
