"""
Module 5: Restaurant Retrieval -- the interface.

Same Adapter pattern as Modules 3 and 4. Note the method signature only
takes `destination` and `dietary_preference` -- deliberately NOT
day-cluster information. This interface represents only the I/O phase
(the part that can run concurrently with Weather and Places); the
day-assignment computation lives in models.py as a separate, dependency-
aware function, not as part of this interface.
"""

from abc import ABC, abstractmethod

from backend.retrieval.restaurants.models import RestaurantSummary


class RestaurantProvider(ABC):
    @abstractmethod
    async def get_restaurants(
        self, destination: str, dietary_preference: str
    ) -> RestaurantSummary:
        """
        Fetch a city-wide list of restaurants for `destination`,
        hard-filtered by `dietary_preference` (e.g. "vegetarian", "jain").

        Raises:
            RestaurantProviderConfigError: required config (e.g. API key)
                is missing.
            RestaurantProviderBadResponseError: provider responded but no
                usable restaurants were found for this dietary constraint.
        """
        raise NotImplementedError
