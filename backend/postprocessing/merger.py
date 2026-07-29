"""
Module 10: Post-Processing -- the main entry point.

Pure function, no network, no LLM call. Takes Module 9's ValidationReport
(validated itinerary + hallucination findings) and Module 6's
BudgetBreakdown, and produces the FinalItineraryResponse -- the exact
shape the API returns to the frontend.
"""

import uuid

from backend.budget.calculator import BudgetBreakdown
from backend.extraction.preference_extractor import TravelProfile
from backend.response_validation.models import ValidationReport
from backend.postprocessing.models import (
    FinalActivitySlot,
    FinalDayPlan,
    FinalHiddenGem,
    FinalItineraryResponse,
    FinalRestaurantMention,
    TransportationPlan,
    TripSummary,
)


def _build_day_content_warnings(
    day_number: int,
    locations_mentioned: list[str],
    hallucinated_entities: set[str],
) -> list[str]:
    warnings = []
    for location in locations_mentioned:
        if location in hallucinated_entities:
            warnings.append(
                f"'{location}' could not be verified against retrieved data "
                f"and may be inaccurate."
            )
    return warnings


def post_process(
    validation_report: ValidationReport,
    budget: BudgetBreakdown,
    profile: TravelProfile,
    trip_id: str | None = None,
) -> FinalItineraryResponse:
    """
    The single public entry point for this module -- same shape as every
    other module's main function: one entry point, everything else is a
    private implementation detail.

    `trip_id` is optional and generated fresh if not provided -- in a
    full system, the orchestrator might instead pass in an ID already
    assigned by Module 11's persistence layer. This module doesn't care
    which; it just needs SOME id to include in the response shape.
    """
    itinerary = validation_report.itinerary
    hallucinated_entities = set(validation_report.hallucinated_entities)

    # --- Hidden gems: DROP hallucinated entries entirely ---
    # Safe because removing a list item doesn't break any required
    # structure -- unlike a day's morning/afternoon/evening slot below.
    clean_hidden_gems = [
        FinalHiddenGem(name=gem.name, why=gem.why)
        for gem in itinerary.hidden_gems
        if gem.name not in hallucinated_entities
    ]

    # --- Days: FLAG hallucinated locations/restaurants, don't remove ---
    # A day's morning/afternoon/evening are required fields; nulling one
    # out would break the day's contract. Flag with a content_warning
    # instead, leaving the decision of how to surface it to the caller.
    final_days: list[FinalDayPlan] = []
    for day in itinerary.days:
        locations_mentioned = [
            day.morning.location,
            day.afternoon.location,
            day.evening.location,
        ] + [r.name for r in day.restaurants]

        warnings = _build_day_content_warnings(
            day.day, locations_mentioned, hallucinated_entities
        )

        final_days.append(
            FinalDayPlan(
                day=day.day,
                morning=FinalActivitySlot(**day.morning.model_dump()),
                afternoon=FinalActivitySlot(**day.afternoon.model_dump()),
                evening=FinalActivitySlot(**day.evening.model_dump()),
                restaurants=[
                    FinalRestaurantMention(name=r.name, notes=r.notes)
                    for r in day.restaurants
                ],
                content_warnings=warnings,
            )
        )

    # --- Transportation: entirely from Module 6, never from the LLM ---
    # (the LLM's JSON schema was never even asked to produce this)
    transportation_plan = TransportationPlan(
        mode=profile.preferred_transport,
        estimated_cost=budget.transport_cost,
        notes=(
            f"Estimated for {profile.preferred_transport} travel, round trip, "
            f"based on an approximate distance of {budget.estimated_distance_km} km"
            + (" (estimated -- exact route not in our curated table)"
               if budget.used_estimated_distance else "")
            + "."
        ),
    )

    summary = TripSummary(
        destination=itinerary.destination,
        num_days=itinerary.num_days,
        total_estimated_cost=budget.total_cost,  # authoritative, not from LLM
    )

    return FinalItineraryResponse(
        trip_id=trip_id or str(uuid.uuid4()),
        status="completed",
        summary=summary,
        best_time_to_visit=itinerary.best_time_to_visit,
        days=final_days,
        hidden_gems=clean_hidden_gems,
        budget_breakdown=budget,
        transportation_plan=transportation_plan,
        packing_list=itinerary.packing_list,
        things_to_avoid=itinerary.things_to_avoid,
        bad_weather_alternative=itinerary.bad_weather_alternative,
        had_hallucinations=len(hallucinated_entities) > 0,
    )
