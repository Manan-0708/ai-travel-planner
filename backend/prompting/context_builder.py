"""
Module 7 support file: context assembly.

Combines the outputs of Modules 2-6 (profile, weather, places,
restaurants, budget) into a single TravelContext object -- the one thing
the prompt template (and eventually the LLM call) actually consumes.
Nothing downstream of this point should ever reach back into the
individual module outputs directly.
"""

from pydantic import BaseModel

from backend.extraction.preference_extractor import TravelProfile
from backend.retrieval.weather.models import WeatherSummary
from backend.retrieval.places.models import DayCluster, PointOfInterest, order_pois_by_proximity
from backend.retrieval.restaurants.models import Restaurant
from backend.budget.calculator import BudgetBreakdown
from backend.prompting.security import sanitize_place_name

# Token-budget control: cap how many POIs per day actually get injected
# into the prompt, even if Places retrieval (and its balancing pass)
# assigned more than this to a given day. Real trips might have 8-10
# POIs assigned to a day cluster; the LLM only needs enough to write a
# sensible morning/afternoon/evening plan, not an exhaustive dump that
# burns context-window tokens for no benefit.
MAX_POIS_PER_DAY_IN_PROMPT = 6
MAX_RESTAURANTS_PER_DAY_IN_PROMPT = 3


class DayContext(BaseModel):
    day_number: int
    points_of_interest: list[PointOfInterest]
    restaurants: list[Restaurant]


class TravelContext(BaseModel):
    """
    The single object the prompt template renders from. Notice every
    field here is either already-validated (from TravelProfile) or
    already-sanitized (destination/starting_city, via sanitize_place_name
    below) -- by the time this object exists, it should be safe to embed
    in a prompt.
    """

    starting_city: str
    destination: str
    num_days: int
    travel_style: str
    budget_tier: str
    dietary_preference: str
    hotel_preference: str
    preferred_transport: str

    weather: WeatherSummary
    days: list[DayContext]
    hidden_gems: list[PointOfInterest]
    budget: BudgetBreakdown


def build_context(
    profile: TravelProfile,
    weather: WeatherSummary,
    day_clusters: list[DayCluster],
    hidden_gems: list[PointOfInterest],
    day_restaurant_assignments: dict[int, list[Restaurant]],
    budget: BudgetBreakdown,
) -> TravelContext:
    """
    The single public entry point for this module -- same shape as
    Module 2's extract_travel_profile and Module 6's calculate_budget:
    one function, everything above is a private implementation detail.

    Raises:
        PromptInjectionSuspectedError: if starting_city or destination
            looks like a prompt injection attempt rather than a real
            place name. Raised here, not deeper in prompt_builder, so
            the orchestrator can reject the request early with a clear
            error before any LLM call is even attempted.
    """
    safe_starting_city = sanitize_place_name(profile.starting_city, "starting_city")
    safe_destination = sanitize_place_name(profile.destination, "destination")

    days: list[DayContext] = []
    for cluster in day_clusters:
        # Order by real geographic proximity BEFORE truncating -- this
        # gives the LLM an explicit, grounded visiting sequence for the
        # day, rather than asking it to infer spatial order itself.
        ordered_pois = order_pois_by_proximity(cluster.points_of_interest)
        truncated_pois = ordered_pois[:MAX_POIS_PER_DAY_IN_PROMPT]
        restaurants_for_day = day_restaurant_assignments.get(cluster.day_number, [])
        truncated_restaurants = restaurants_for_day[:MAX_RESTAURANTS_PER_DAY_IN_PROMPT]

        days.append(
            DayContext(
                day_number=cluster.day_number,
                points_of_interest=truncated_pois,
                restaurants=truncated_restaurants,
            )
        )

    return TravelContext(
        starting_city=safe_starting_city,
        destination=safe_destination,
        num_days=profile.num_days,
        travel_style=profile.travel_style.value,
        budget_tier=profile.budget_tier.value,
        dietary_preference=profile.dietary_preference,
        hotel_preference=profile.hotel_preference,
        preferred_transport=profile.preferred_transport,
        weather=weather,
        days=days,
        hidden_gems=hidden_gems,
        budget=budget,
    )
