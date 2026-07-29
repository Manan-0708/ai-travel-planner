from backend.response_validation.fuzzy_match import (
    find_best_fuzzy_match,
    is_fuzzy_match,
    levenshtein_distance,
    similarity_ratio,
)


def test_levenshtein_distance_identical_strings_is_zero():
    assert levenshtein_distance("manali", "manali") == 0


def test_levenshtein_distance_single_substitution():
    assert levenshtein_distance("cat", "bat") == 1


def test_levenshtein_distance_insertion():
    assert levenshtein_distance("cat", "cats") == 1


def test_similarity_ratio_identical_is_one():
    assert similarity_ratio("Hadimba Devi Temple", "Hadimba Devi Temple") == 1.0


def test_similarity_ratio_is_case_and_whitespace_insensitive():
    assert similarity_ratio("  Manali  ", "manali") == 1.0


def test_similarity_ratio_minor_paraphrase_stays_high():
    # Real example from Module 5's actual data: a trademark symbol variant
    ratio = similarity_ratio("Southern Souls Cafe", "Southern Souls (R) Cafe")
    assert ratio > 0.75


def test_similarity_ratio_unrelated_strings_is_low():
    ratio = similarity_ratio("Hadimba Devi Temple", "Completely Fictional Palace")
    assert ratio < 0.5


def test_is_fuzzy_match_respects_threshold():
    assert is_fuzzy_match("Hadimba Temple", "Hadimba Devi Temple", threshold=0.7) is True
    assert is_fuzzy_match("Random Made Up Place", "Hadimba Devi Temple", threshold=0.7) is False


def test_find_best_fuzzy_match_returns_closest_known_entity():
    known = ["Hadimba Devi Temple", "Solang Valley", "Madras Cafe"]

    result = find_best_fuzzy_match("Hadimba Temple", known)

    assert result == "Hadimba Devi Temple"


def test_find_best_fuzzy_match_returns_none_for_hallucination():
    known = ["Hadimba Devi Temple", "Solang Valley", "Madras Cafe"]

    result = find_best_fuzzy_match("Ancient Shiva Caves of Legend", known)

    assert result is None
