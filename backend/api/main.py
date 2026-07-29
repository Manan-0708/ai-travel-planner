"""
FastAPI application entry point.

Run locally with:
    uvicorn backend.api.main:app --reload

Then visit http://127.0.0.1:8000/docs for the auto-generated interactive
API documentation -- FastAPI builds this directly from our Pydantic
models (TripRequest, FinalItineraryResponse), which is a nice, free
side-benefit of having used Pydantic consistently throughout the project.

IMPORTANT, found via a real bug: every demo script (demo_places.py,
demo_llm.py, demo_restaurants.py) called load_dotenv() individually at
the top of its own main(). This file -- the actual server entrypoint --
never did, meaning GOOGLE_PLACES_API_KEY and GEMINI_API_KEY were never
loaded into the process environment when running via uvicorn. Every
provider needing an API key failed IMMEDIATELY (0ms, before any real
network call) with a config error, which the orchestrator's exception
mapping then reported as a generic 503 -- looking exactly like a real
provider outage even though it was purely a missing environment
variable. load_dotenv() must run here, once, at the true process
entrypoint -- not rely on every module remembering to call it themselves.
"""

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import health, trips

app = FastAPI(
    title="AI Travel Planner",
    description="Production-inspired AI travel itinerary generator for India.",
    version="1.0.0",
)

# CORS wide open for local development ONLY -- allow_origins=["*"] would
# be a real security problem in production (any website could call this
# API from a user's browser). A production deployment should restrict
# this to the actual frontend's domain.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(trips.router)