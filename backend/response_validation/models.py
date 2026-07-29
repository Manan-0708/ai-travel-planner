"""
Module 9 support file: the expected schema for Gemini's output (mirrors
the JSON structure requested in Module 7's prompt template exactly), plus
the ValidationReport model and exceptions.
"""

from pydantic import BaseModel


class ActivitySlot(BaseModel):
    activity: str
    location: str
    notes: str


class DayRestaurantMention(BaseModel):
    name: str
    notes: str


class DayPlan(BaseModel):
    day: int
    morning: ActivitySlot
    afternoon: ActivitySlot
    evening: ActivitySlot
    restaurants: list[DayRestaurantMention]


class HiddenGemMention(BaseModel):
    name: str
    why: str


class BadWeatherAlternative(BaseModel):
    trigger: str
    plan: str


class ItineraryOutput(BaseModel):
    """
    Mirrors the exact JSON structure requested in the Module 7 prompt
    template. If this schema and that template's JSON example ever drift
    apart, schema validation will start failing on genuinely well-formed
    LLM output -- worth remembering these two files are coupled.
    """

    destination: str
    num_days: int
    best_time_to_visit: str
    days: list[DayPlan]
    hidden_gems: list[HiddenGemMention]
    packing_list: list[str]
    things_to_avoid: list[str]
    bad_weather_alternative: BadWeatherAlternative


class ResponseValidationError(Exception):
    """Base exception for anything that goes wrong validating LLM output."""


class SchemaValidationError(ResponseValidationError):
    """
    Raised when the LLM's JSON doesn't match ItineraryOutput's shape at
    all -- a HARD failure, distinct from a hallucinated entity. Missing
    or wrong-typed fields mean the response can't be used at all, whereas
    a hallucinated place name is a softer signal (see ValidationReport
    below) that a caller might choose to act on differently.
    """


class ValidationReport(BaseModel):
    """
    Returned by validate_response regardless of whether hallucinations
    were found -- hallucination detection is a SOFT signal (a report),
    not a hard exception, deliberately. This lets the orchestrator decide
    how to react (reject, regenerate just the offending section, or log
    and proceed with a caveat) rather than this module making that policy
    decision unilaterally. A schema failure, by contrast, IS a hard
    exception -- there's no reasonable way to "proceed" with unusable data.
    """

    itinerary: ItineraryOutput
    hallucinated_entities: list[str]

    @property
    def is_clean(self) -> bool:
        return len(self.hallucinated_entities) == 0
