"""
Module 10 support file: the final response shape, matching our original
architecture doc's API design exactly. This is the LAST object in the
whole pipeline -- everything from Modules 1-9 exists to produce the data
that gets assembled into this shape.
"""

from pydantic import BaseModel

from backend.budget.calculator import BudgetBreakdown
from backend.response_validation.models import BadWeatherAlternative


class TripSummary(BaseModel):
    destination: str
    num_days: int
    total_estimated_cost: float  # ALWAYS from Module 6, never from the LLM


class TransportationPlan(BaseModel):
    mode: str
    estimated_cost: float
    notes: str


class FinalRestaurantMention(BaseModel):
    name: str
    notes: str


class FinalActivitySlot(BaseModel):
    activity: str
    location: str
    notes: str


class FinalDayPlan(BaseModel):
    day: int
    morning: FinalActivitySlot
    afternoon: FinalActivitySlot
    evening: FinalActivitySlot
    restaurants: list[FinalRestaurantMention]
    # Populated when a location/restaurant mentioned in this day was
    # flagged by Module 9 as a likely hallucination. NOT removed --
    # removing a required field like "morning" would break this day's
    # shape -- instead flagged so a caller (API response, frontend) can
    # decide how to surface it, e.g. a small disclaimer badge.
    content_warnings: list[str]


class FinalHiddenGem(BaseModel):
    name: str
    why: str


class FinalItineraryResponse(BaseModel):
    trip_id: str
    status: str
    summary: TripSummary
    best_time_to_visit: str
    days: list[FinalDayPlan]
    # Hallucinated hidden gems are DROPPED entirely, not flagged -- unlike
    # day activities, removing a list entry doesn't break any required
    # structure. An empty list is a valid, honest state; a fabricated
    # placeholder gem would not be.
    hidden_gems: list[FinalHiddenGem]
    budget_breakdown: BudgetBreakdown
    transportation_plan: TransportationPlan
    packing_list: list[str]
    things_to_avoid: list[str]
    bad_weather_alternative: BadWeatherAlternative
    had_hallucinations: bool  # surfaced so the orchestrator/frontend can
                              # decide whether to log, alert, or caveat
