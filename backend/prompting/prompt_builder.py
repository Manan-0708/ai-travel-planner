"""
Module 7: Prompt Construction -- the final rendering step.

Renders TWO separate prompts, not one:
- The SYSTEM prompt: role, security rules, output schema. Identical for
  every request -- this is the piece providers can cache/reuse cheaply,
  and the piece that should never need to be re-derived per request.
- The USER prompt: this specific trip's real data. Different every time.

This split maps directly onto Gemini's actual API shape (a separate
`systemInstruction` field alongside `contents`), not just a stylistic
preference -- see Module 8's gemini_client.py for where each piece goes.
"""

from pathlib import Path
from typing import NamedTuple

from jinja2 import Environment, FileSystemLoader

from backend.prompting.context_builder import TravelContext
from backend.prompting.security import wrap_as_untrusted_data
from backend.retrieval.restaurants.models import friendly_price_level

TEMPLATE_DIR = Path(__file__).parent / "templates"
SYSTEM_TEMPLATE_NAME = "system_prompt.jinja2"
USER_TEMPLATE_NAME = "user_prompt.jinja2"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    trim_blocks=True,
    lstrip_blocks=True,
)
_env.filters["friendly_price"] = friendly_price_level


class PromptPair(NamedTuple):
    """
    A plain NamedTuple, not a Pydantic model -- this is an internal,
    ephemeral return value passed straight into Module 8's LLM call, not
    a domain object that needs validation, serialization, or storage.
    """
    system_prompt: str
    user_prompt: str


def build_system_prompt() -> str:
    """
    Renders the system prompt. Takes no arguments -- by design, nothing
    here should ever vary per request. If you find yourself wanting to
    pass a variable into this function, that's a signal the content
    belongs in the user prompt instead, not here.
    """
    template = _env.get_template(SYSTEM_TEMPLATE_NAME)
    return template.render()


def build_user_prompt(context: TravelContext) -> str:
    """
    Renders the user prompt -- all of this request's real, dynamic data.
    The structural delimiter defense (wrap_as_untrusted_data) is applied
    HERE, not baked into TravelContext itself, keeping "sanitized data"
    (context_builder's job) separate from "how it's framed for the LLM"
    (this function's job).
    """
    template = _env.get_template(USER_TEMPLATE_NAME)

    return template.render(
        starting_city_tagged=wrap_as_untrusted_data("starting_city", context.starting_city),
        destination_tagged=wrap_as_untrusted_data("destination", context.destination),
        num_days=context.num_days,
        travel_style=context.travel_style,
        budget_tier=context.budget_tier,
        dietary_preference=context.dietary_preference,
        hotel_preference=context.hotel_preference,
        preferred_transport=context.preferred_transport,
        weather=context.weather,
        budget=context.budget,
        days=context.days,
        hidden_gems=context.hidden_gems,
    )


def build_prompt_pair(context: TravelContext) -> PromptPair:
    """
    The single public entry point most callers should use -- returns
    both halves together, so Module 8's call site doesn't need to know
    there even ARE two separate builder functions underneath.
    """
    return PromptPair(
        system_prompt=build_system_prompt(),
        user_prompt=build_user_prompt(context),
    )
