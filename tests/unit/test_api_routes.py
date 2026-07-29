"""
Tests for the API route layer. Deliberately MOCKS run_pipeline/
get_trip_by_id -- this file tests routing and error-to-status-code
mapping, not the pipeline's internal correctness (already covered by
~80 other tests across every module).

UPDATED: /trips endpoints now require a valid X-API-Key header (a
shared secret, NOT user authentication -- see backend/api/auth.py).
Every test hitting /trips must set BACKEND_API_KEY and send the matching
header, or it will correctly be rejected before ever reaching the mocked
pipeline.
"""

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.routes import trips as trips_module
from backend.prompting.security import PromptInjectionSuspectedError
from backend.llm.models import LLMProviderBadResponseError
from backend.retrieval.weather.models import WeatherProviderError
from backend.postprocessing.models import (
    BadWeatherAlternative,
    FinalItineraryResponse,
    TransportationPlan,
    TripSummary,
)
from backend.budget.calculator import BudgetBreakdown

client = TestClient(app)

TEST_API_KEY = "test-secret-key-for-unit-tests"
AUTH_HEADERS = {"X-API-Key": TEST_API_KEY}

VALID_TRIP_REQUEST_BODY = {
    "starting_city": "Delhi",
    "destination": "Manali",
    "num_days": 3,
    "budget": 25000,
    "travel_style": "backpacker",
    "interests": ["trekking", "nature"],
    "dietary_preference": "vegetarian",
    "hotel_preference": "budget_hotel",
    "preferred_transport": "bus",
}


def _make_canned_trip() -> FinalItineraryResponse:
    return FinalItineraryResponse(
        trip_id="canned-trip-id",
        status="completed",
        summary=TripSummary(destination="Manali", num_days=3, total_estimated_cost=20000),
        best_time_to_visit="October to June",
        days=[],
        hidden_gems=[],
        budget_breakdown=BudgetBreakdown(
            transport_cost=1000, accommodation_cost=2000, food_cost=1000,
            activities_cost=500, contingency_buffer=450, total_cost=4950,
            estimated_distance_km=500, used_estimated_distance=False,
            user_budget=25000, is_over_budget=False, difference_from_user_budget=-20050,
        ),
        transportation_plan=TransportationPlan(mode="bus", estimated_cost=1000, notes="notes"),
        packing_list=[], things_to_avoid=[],
        bad_weather_alternative=BadWeatherAlternative(trigger="Rain", plan="Stay indoors"),
        had_hallucinations=False,
    )


def test_health_check_returns_ok():
    # Health check deliberately does NOT require an API key -- load
    # balancers / uptime monitors need to hit this unauthenticated.
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# --- New: API key protection tests ---

def test_create_trip_without_api_key_header_returns_401(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    response = client.post("/trips", json=VALID_TRIP_REQUEST_BODY)  # no headers at all

    assert response.status_code == 401


def test_create_trip_with_wrong_api_key_returns_401(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    response = client.post(
        "/trips", json=VALID_TRIP_REQUEST_BODY, headers={"X-API-Key": "wrong-key"}
    )

    assert response.status_code == 401


def test_create_trip_when_server_has_no_configured_key_fails_safe(monkeypatch):
    monkeypatch.delenv("BACKEND_API_KEY", raising=False)

    response = client.post(
        "/trips", json=VALID_TRIP_REQUEST_BODY, headers=AUTH_HEADERS
    )

    # Fails SAFE (500, refuse everyone), not fails OPEN (letting the
    # request through because there was nothing to check against).
    assert response.status_code == 500


# --- Existing route/error-mapping tests, now with auth wired in ---

def test_create_trip_with_invalid_body_returns_422(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)
    # num_days=45 violates Module 1's ge=1,le=30 constraint -- this
    # is FastAPI's automatic request validation, run_pipeline is never
    # even called.
    invalid_body = dict(VALID_TRIP_REQUEST_BODY)
    invalid_body["num_days"] = 45

    response = client.post("/trips", json=invalid_body, headers=AUTH_HEADERS)

    assert response.status_code == 422


def test_create_trip_success_returns_201(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    async def fake_run_pipeline(request):
        return _make_canned_trip()

    monkeypatch.setattr(trips_module, "run_pipeline", fake_run_pipeline)

    response = client.post("/trips", json=VALID_TRIP_REQUEST_BODY, headers=AUTH_HEADERS)

    assert response.status_code == 201
    assert response.json()["trip_id"] == "canned-trip-id"


def test_create_trip_prompt_injection_returns_400(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    async def fake_run_pipeline(request):
        raise PromptInjectionSuspectedError("suspicious destination field")

    monkeypatch.setattr(trips_module, "run_pipeline", fake_run_pipeline)

    response = client.post("/trips", json=VALID_TRIP_REQUEST_BODY, headers=AUTH_HEADERS)

    assert response.status_code == 400


def test_create_trip_llm_bad_response_returns_502(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    async def fake_run_pipeline(request):
        raise LLMProviderBadResponseError("model never returned valid JSON")

    monkeypatch.setattr(trips_module, "run_pipeline", fake_run_pipeline)

    response = client.post("/trips", json=VALID_TRIP_REQUEST_BODY, headers=AUTH_HEADERS)

    assert response.status_code == 502


def test_create_trip_provider_failure_returns_503(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    async def fake_run_pipeline(request):
        raise WeatherProviderError("weather API is down")

    monkeypatch.setattr(trips_module, "run_pipeline", fake_run_pipeline)

    response = client.post("/trips", json=VALID_TRIP_REQUEST_BODY, headers=AUTH_HEADERS)

    assert response.status_code == 503


def test_get_trip_not_found_returns_404(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    async def fake_get_trip_by_id(trip_id):
        return None

    monkeypatch.setattr(trips_module, "get_trip_by_id", fake_get_trip_by_id)

    response = client.get("/trips/nonexistent-id", headers=AUTH_HEADERS)

    assert response.status_code == 404


def test_get_trip_found_returns_200(monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", TEST_API_KEY)

    async def fake_get_trip_by_id(trip_id):
        return _make_canned_trip()

    monkeypatch.setattr(trips_module, "get_trip_by_id", fake_get_trip_by_id)

    response = client.get("/trips/canned-trip-id", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json()["trip_id"] == "canned-trip-id"
