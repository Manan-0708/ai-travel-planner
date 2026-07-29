"""
Module 4: Places Retrieval -- the interface.

Same Adapter pattern as Module 3's WeatherProvider: this defines WHAT the
rest of the system needs ("give me clustered POIs for this destination
and these interests"), with zero knowledge of HOW any specific provider
(Google Places, OpenStreetMap) delivers it.
"""

from abc import ABC, abstractmethod

from backend.extraction.preference_extractor import InterestTag
from backend.retrieval.places.models import PlacesSummary


class PlacesProvider(ABC):
    @abstractmethod
    async def get_places(
        self, destination: str, interest_tags: list[InterestTag], num_days: int
    ) -> PlacesSummary:
        """
        Fetch, deduplicate, and geographically cluster POIs for
        `destination` matching `interest_tags`, grouped into `num_days`
        day-sized clusters.

        Raises:
            PlacesProviderConfigError: required config (e.g. API key)
                is missing.
            PlacesProviderBadResponseError: provider responded but no
                usable places were found.
        """
        raise NotImplementedError
