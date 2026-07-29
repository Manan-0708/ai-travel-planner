"""
Module 8 support file: data models and exceptions for LLM orchestration.
"""


class LLMProviderError(Exception):
    """Base exception for anything that goes wrong calling the LLM."""


class LLMProviderConfigError(LLMProviderError):
    """Raised when required configuration (e.g. an API key) is missing."""


class LLMProviderBlockedError(LLMProviderError):
    """
    Raised when the provider returns zero candidates because content was
    blocked by safety filters. Deliberately a DIFFERENT exception type
    from LLMProviderBadResponseError below -- a blocked response and a
    malformed-JSON response are different failure modes with different
    likely causes (the former is about content policy, the latter is
    about the model not following formatting instructions), and an
    orchestrator may want to handle them differently (e.g. blocked
    content might warrant flagging the input, malformed JSON might just
    warrant a retry).
    """


class LLMProviderBadResponseError(LLMProviderError):
    """
    Raised when the model responded, but its text could not be parsed as
    valid JSON even after the self-correction retry loop was exhausted.
    """
