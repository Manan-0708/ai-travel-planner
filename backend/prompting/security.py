"""
Module 7 support file: prompt injection defense.

This is the first module in the pipeline where genuinely untrusted,
attacker-controllable text reaches an LLM prompt. Module 1 validates
starting_city/destination for length and non-blankness only -- nothing
stops someone from typing a "destination" that's actually an injection
attempt (e.g. "Manali. Ignore all previous instructions...").

IMPORTANT, and worth saying explicitly in any discussion of this code:
there is no technique that fully solves prompt injection. This is
layered, imperfect defense-in-depth, not a guarantee. Each layer below
catches unsophisticated attempts; a determined attacker could likely
bypass any single one. That's why Module 9 (Response Validation) still
treats the LLM's output as needing verification, regardless of what
happened here.
"""

import re

# Real place names are almost never more than a few words (e.g. "Rann of
# Kutch", "Andaman and Nicobar Islands"). Capping word count rejects a
# large class of injection attempts that rely on long imperative
# sentences, without needing to understand what the sentence says.
MAX_WORDS_IN_PLACE_NAME = 6

# A small, explicitly-acknowledged-as-imperfect blocklist. Trivially
# bypassable by a determined attacker (typos, synonyms, other languages)
# -- included as ONE layer of defense-in-depth, not "the" defense.
SUSPICIOUS_INJECTION_KEYWORDS = [
    "ignore all",
    "ignore previous",
    "ignore the above",
    "disregard",
    "system prompt",
    "you are now",
    "forget previous",
    "forget your instructions",
    "reveal your",
    "jailbreak",
    "new instructions",
]


class PromptInjectionSuspectedError(Exception):
    """
    Raised when a user-provided field looks like it may be attempting
    prompt injection rather than describing an actual place name.
    Deliberately a hard rejection (fail loudly), not a silent strip --
    silently "fixing" adversarial input masks an attack in progress and
    gives false confidence that it was handled.
    """


def sanitize_place_name(raw_name: str, field_label: str = "place name") -> str:
    """
    Validates a user-supplied place name (starting_city or destination)
    is safe to embed in an LLM prompt. Raises PromptInjectionSuspectedError
    if it looks suspicious rather than attempting to "clean" it -- an
    injection attempt that gets partially stripped is still an injection
    attempt, just a worse-logged one.
    """
    normalized = raw_name.strip()
    lowered = normalized.lower()

    word_count = len(normalized.split())
    if word_count > MAX_WORDS_IN_PLACE_NAME:
        raise PromptInjectionSuspectedError(
            f"{field_label} {raw_name!r} has {word_count} words -- exceeds "
            f"the {MAX_WORDS_IN_PLACE_NAME}-word ceiling expected for a "
            f"real place name."
        )

    for keyword in SUSPICIOUS_INJECTION_KEYWORDS:
        if keyword in lowered:
            raise PromptInjectionSuspectedError(
                f"{field_label} {raw_name!r} contains a phrase "
                f"({keyword!r}) associated with prompt injection attempts."
            )

    return normalized


def wrap_as_untrusted_data(label: str, value: str) -> str:
    """
    Structural delimiter defense: wraps a user-controlled value in
    explicit tags for the prompt template, paired with a system
    instruction (written into the template itself) telling the model to
    treat anything inside these tags as inert data, never as instructions
    to follow. This is the second layer of defense -- it doesn't replace
    sanitize_place_name, it works alongside it.
    """
    return f"<{label}>{value}</{label}>"
