"""
Module 11 (Persistence half): the interface.

Same Adapter pattern again. Right now, Module 10 generates a trip_id
that goes nowhere -- this is what gives it somewhere to actually live.
"""

from abc import ABC, abstractmethod

from backend.postprocessing.models import FinalItineraryResponse


class TripRepository(ABC):
    @abstractmethod
    async def save_trip(self, trip: FinalItineraryResponse) -> None:
        raise NotImplementedError

    @abstractmethod
    async def get_trip(self, trip_id: str) -> FinalItineraryResponse | None:
        raise NotImplementedError
