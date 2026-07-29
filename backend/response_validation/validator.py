"""
Module 9: Response Validation -- the main entry point.

Pure function, no network, no LLM call -- takes what the LLM said
(Module 8's output) and what was actually true (Module 7's TravelContext,
which itself came from the real Places/Restaurants retrieval in Modules
4-5), and checks one against the other.
"""

from pydantic import ValidationError

from backend.prompting.context_builder import TravelContext
from backend.response_validation.fuzzy_match import find_best_fuzzy_match
from backend.response_validation.models import (
    ItineraryOutput,
    SchemaValidationError,
    ValidationReport,
)


def _collect_known_entity_names(context: TravelContext) -> list[str]:
    """
    Gathers every real, retrieved place/restaurant name that was actually
    fed to the LLM in Module 7's prompt -- this IS the ground truth
    Module 9 checks against. Nothing here should ever include a name the
    LLM wasn't shown; that would defeat the whole point.
    """
    names: list[str] = []

    for day in context.days:
        names.extend(poi.name for poi in day.points_of_interest)
        names.extend(restaurant.name for restaurant in day.restaurants)

    names.extend(gem.name for gem in context.hidden_gems)

    return names


def validate_response(raw_llm_output: dict, context: TravelContext) -> ValidationReport:
    """
    The single public entry point for this module.

    Raises:
        SchemaValidationError: the LLM's JSON doesn't match the expected
            ItineraryOutput shape at all -- a hard failure.

    Returns a ValidationReport even when hallucinations ARE found --
    that's a soft signal for the caller to act on, not a hard failure.
    """
    try:
        itinerary = ItineraryOutput(**raw_llm_output)
    except ValidationError as exc:
        raise SchemaValidationError(
            f"LLM output does not match the expected itinerary schema: {exc}"
        ) from exc

    known_entities = _collect_known_entity_names(context)

    mentioned_locations: list[str] = []
    for day in itinerary.days:
        mentioned_locations.append(day.morning.location)
        mentioned_locations.append(day.afternoon.location)
        mentioned_locations.append(day.evening.location)
        mentioned_locations.extend(r.name for r in day.restaurants)
    mentioned_locations.extend(gem.name for gem in itinerary.hidden_gems)

    hallucinated_entities: list[str] = []
    for mentioned_name in mentioned_locations:
        match = find_best_fuzzy_match(mentioned_name, known_entities)
        if match is None:
            hallucinated_entities.append(mentioned_name)

    return ValidationReport(
        itinerary=itinerary,
        hallucinated_entities=hallucinated_entities,
    )
