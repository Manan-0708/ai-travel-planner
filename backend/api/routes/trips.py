"""
API routes for trip creation and retrieval.

The core design decision here: every typed exception built across
Modules 1-9 gets mapped to a SPECIFIC, correct HTTP status code -- not
one generic 500 for everything. A config error (missing API key) is a
server-side deployment bug (500); a blocked LLM response might be a
client-input problem (400); a flaky third-party provider is a transient
service issue (503); a malformed LLM response after all retries is a
gateway/upstream failure (502). Collapsing these into one status code
would make the API much harder for a real client to react to correctly.
"""

from fastapi import APIRouter, Depends, HTTPException

from backend.validation.input_schema import TripRequest
from backend.postprocessing.models import FinalItineraryResponse
from backend.orchestrator.pipeline import run_pipeline, get_trip_by_id
from backend.api.auth import verify_api_key

from backend.prompting.security import PromptInjectionSuspectedError
from backend.llm.models import (
    LLMProviderConfigError,
    LLMProviderBlockedError,
    LLMProviderBadResponseError,
)
from backend.response_validation.models import SchemaValidationError
from backend.retrieval.weather.models import WeatherProviderError
from backend.retrieval.places.models import PlacesProviderError
from backend.retrieval.restaurants.models import RestaurantProviderError

router = APIRouter()


@router.post("/trips", response_model=FinalItineraryResponse, status_code=201)
async def create_trip(
    request: TripRequest, _: None = Depends(verify_api_key)
) -> FinalItineraryResponse:
    # Module 1's validation already ran automatically by the time this
    # function body executes -- FastAPI validates `request` against
    # TripRequest's Pydantic schema BEFORE calling this handler at all.
    # An invalid request never reaches this line; FastAPI returns 422
    # on its own.
    try:
        return await run_pipeline(request)

    except PromptInjectionSuspectedError as exc:
        # The user's own input looked like an injection attempt --
        # this is a client-side problem (400), not a server failure.
        raise HTTPException(status_code=400, detail=str(exc))

    except LLMProviderConfigError as exc:
        # A missing API key is OUR deployment's fault, never the
        # client's -- 500, and deliberately vague in the response
        # (never leak "which env var is missing" to an API consumer).
        raise HTTPException(status_code=500, detail="Server configuration error.")

    except LLMProviderBlockedError as exc:
        # The LLM provider refused to generate content for this input --
        # closer to a client-input problem than a server failure.
        raise HTTPException(status_code=400, detail=str(exc))

    except (LLMProviderBadResponseError, SchemaValidationError) as exc:
        # The LLM failed to produce usable output even after retries --
        # an upstream/gateway failure, not something retrying the exact
        # same request from the client would likely fix immediately.
        raise HTTPException(
            status_code=502,
            detail="The AI service failed to produce a usable itinerary. Please try again.",
        )

    except (WeatherProviderError, PlacesProviderError, RestaurantProviderError) as exc:
        # A third-party data provider is unavailable -- transient,
        # genuinely worth a client retry shortly.
        raise HTTPException(
            status_code=503,
            detail="A data provider is temporarily unavailable. Please try again shortly.",
        )

    except Exception:
        # Deliberate catch-all LAST, not first -- every specific case
        # above should be tried before falling back to a generic 500.
        # An unexpected exception here is a real bug worth investigating,
        # not something to expose details about to the client.
        raise HTTPException(status_code=500, detail="An unexpected error occurred.")


@router.get("/trips/{trip_id}", response_model=FinalItineraryResponse)
async def read_trip(trip_id: str, _: None = Depends(verify_api_key)) -> FinalItineraryResponse:
    trip = await get_trip_by_id(trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Trip not found.")
    return trip
