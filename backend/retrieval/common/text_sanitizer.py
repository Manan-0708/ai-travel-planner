"""
Shared entity-name sanitization for Places/Restaurants data.

Real production APIs return dirty data -- a real example encountered in
this project (Module 5's live demo): a Google Places business name
containing stylized Unicode characters and embedded foreign-language SEO
text ("The healthy kitchen...best coffee"-style spam, rendered in
mathematical-bold Unicode plus Hebrew text). Left unsanitized, this
wastes LLM prompt tokens (stylized Unicode characters often tokenize
less efficiently than plain ASCII) and looks unprofessional if it ever
surfaces verbatim in a final itinerary.
"""

import re
import unicodedata

MAX_ENTITY_NAME_LENGTH = 80


def sanitize_entity_name(raw_name: str) -> str:
    """
    Normalizes stylized/decorative Unicode (e.g. mathematical bold
    letters used for "fancy" business names) down to plain ASCII where
    possible, and caps length. Falls back to the original, truncated
    string if normalization strips everything (a genuinely non-Latin
    business name, e.g. purely in Devanagari script, should NOT become
    an empty string).
    """
    normalized = unicodedata.normalize("NFKD", raw_name)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")

    cleaned = re.sub(r"\s+", " ", ascii_only).strip()

    if not cleaned:
        return raw_name.strip()[:MAX_ENTITY_NAME_LENGTH]

    return cleaned[:MAX_ENTITY_NAME_LENGTH]
