"""
Module 8: LLM Orchestration -- the interface.

Fourth application of the same Adapter pattern used in Modules 3, 4, 5.

UPDATED signature: generate_itinerary now takes system_prompt and
user_prompt separately, matching Module 7's system/user prompt split --
the interface should reflect the real design, not paper over it with a
single combined string.
"""

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    async def generate_itinerary(self, system_prompt: str, user_prompt: str) -> dict:
        """
        Sends `system_prompt` (stable role/schema/security instructions,
        identical every request) and `user_prompt` (this request's real
        trip data, built by Module 7) to the LLM, and returns a parsed
        JSON dict matching our itinerary schema.

        Raises:
            LLMProviderConfigError: required config (e.g. API key) is
                missing.
            LLMProviderBlockedError: the provider blocked the response
                due to safety filters.
            LLMProviderBadResponseError: the model's output could not be
                parsed as valid JSON even after self-correction retries.
        """
        raise NotImplementedError
