"""
Module 11 (Persistence half): the concrete, working implementation for
local development and testing.

A real production version (per our original architecture's DB design)
would be backed by Postgres via SQLAlchemy, with a `trips` and
`itineraries` table as originally designed. This in-memory version
implements the exact same TripRepository interface, so swapping to a
real database means writing a PostgresTripRepository class -- no changes
to any code that calls save_trip/get_trip.
"""

from backend.persistence.trip_repository import TripRepository
from backend.postprocessing.models import FinalItineraryResponse


class InMemoryTripRepository(TripRepository):
    def __init__(self) -> None:
        self._trips: dict[str, FinalItineraryResponse] = {}

    async def save_trip(self, trip: FinalItineraryResponse) -> None:
        self._trips[trip.trip_id] = trip

    async def get_trip(self, trip_id: str) -> FinalItineraryResponse | None:
        return self._trips.get(trip_id)
