"""
Module 3: Weather Retrieval -- the interface.

This file defines WHAT the rest of the system needs from "weather," with
zero knowledge of HOW any specific provider delivers it. Everything that
calls weather retrieval (the orchestrator, eventually the prompt builder)
should depend on THIS abstract class, never on a concrete provider class
directly.

This is the Adapter pattern / Dependency Inversion in practice: high-level
code (the orchestrator) depends on an abstraction, and low-level code (the
Open-Meteo client) implements that abstraction. Swapping providers means
writing one new class here -- nothing else in the codebase changes.
"""

from abc import ABC, abstractmethod
from datetime import date

from backend.retrieval.weather.models import WeatherSummary


class WeatherProvider(ABC):
    """
    Abstract base class. Cannot be instantiated directly -- it exists
    purely to define the contract every concrete implementation must
    satisfy.
    """

    @abstractmethod
    async def get_forecast(
        self, city: str, start_date: date, num_days: int
    ) -> WeatherSummary:
        """
        Fetch a weather forecast for `city` covering `num_days` starting
        at `start_date`.

        Raises:
            WeatherProviderTimeoutError: provider did not respond in time.
            WeatherProviderBadResponseError: provider responded but the
                data was unusable (e.g. city could not be geocoded).
        """
        raise NotImplementedError
