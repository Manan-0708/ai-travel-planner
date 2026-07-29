"""
Module 3 support file: data models and exceptions for weather retrieval.

Kept in their own file, separate from the provider interface and the
concrete client, so that:
- Anything importing just the data shape (e.g. the prompt builder) doesn't
  need to import httpx or any network-related code.
- The exception hierarchy is visible in one place, which matters because
  the orchestrator needs to know exactly what it might have to catch.
"""

from datetime import date
from pydantic import BaseModel


class DailyForecast(BaseModel):
    forecast_date: date
    min_temp_c: float
    max_temp_c: float
    precipitation_probability_pct: float
    condition: str  # human-readable summary, e.g. "Light rain"


class WeatherSummary(BaseModel):
    """
    The single object the rest of the system consumes. Note this is
    provider-agnostic -- nothing in this class mentions Open-Meteo. If we
    swap providers later, this shape does not change.
    """

    city: str
    daily_forecasts: list[DailyForecast]
    is_rain_risk: bool  # convenience flag the Prompt/Post-processing
                         # modules use to decide whether to surface the
                         # "bad weather alternative" branch at all,
                         # instead of every module re-deriving this logic.

    # Default True keeps this backward-compatible with every existing
    # test/fixture that constructs a WeatherSummary without this field.
    # Open-Meteo's forecasts are only genuinely reliable roughly 14-16
    # days out -- beyond that, what we're showing is closer to a
    # placeholder than a real forecast, and the LLM/user should be told
    # so rather than presented with false confidence.
    is_forecast_reliable: bool = True

    @property
    def average_max_temp_c(self) -> float:
        if not self.daily_forecasts:
            return 0.0
        return sum(f.max_temp_c for f in self.daily_forecasts) / len(
            self.daily_forecasts
        )


class WeatherProviderError(Exception):
    """Base exception for anything that goes wrong talking to a weather provider."""


class WeatherProviderTimeoutError(WeatherProviderError):
    """Raised when the provider does not respond within the configured timeout."""


class WeatherProviderBadResponseError(WeatherProviderError):
    """
    Raised when the provider responds successfully at the HTTP level but the
    payload is missing fields we need, or the city could not be geocoded.
    Deliberately distinct from a timeout -- the orchestrator's retry policy
    should NOT retry a bad-city-name error the same way it retries a
    network blip; retrying won't fix a city that doesn't exist.
    """
