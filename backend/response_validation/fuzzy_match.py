"""
Module 9 support file: fuzzy string matching via Levenshtein (edit)
distance, implemented from scratch with dynamic programming.

Why hand-rolled instead of difflib.SequenceMatcher or python-Levenshtein:
this is a classic, well-known DP problem (very likely something you've
already solved on LeetCode in isolation). Implementing it here turns that
exercise into a real, load-bearing piece of a production-inspired system
-- using it to catch LLM hallucinations, not just to pass a test case.

Why fuzzy matching at all, not exact string equality: LLMs paraphrase.
"Hadimba Devi Temple" might come back as "Hadimba Temple". A real
restaurant name like "Southern Souls (R) Cafe" (note the actual
trademark-style symbol Google's data contained, from Module 5) might get
normalized by the model to "Southern Souls Cafe". Exact matching would
flag EVERY minor rewording as a hallucination -- an unusable false
positive rate. A similarity threshold catches genuine fabrications while
tolerating harmless paraphrasing.
"""

# Chosen empirically, not derived mathematically -- and genuinely tuned
# via a failing test, not just theorized. An initial guess of 0.75 was
# tested against a realistic paraphrase case ("Hadimba Temple" vs the
# real "Hadimba Devi Temple") and scored ~0.74 -- just below threshold,
# which would have incorrectly flagged a harmless shortening as a
# hallucination. Lowered to 0.65 based on that concrete evidence. Too
# strict still risks false positives on legitimate paraphrasing; too
# loose (e.g. 0.5) risks false negatives on real fabrications -- this
# value should be revisited if real usage reveals it's wrong in either
# direction.
DEFAULT_SIMILARITY_THRESHOLD = 0.65


def levenshtein_distance(a: str, b: str) -> int:
    """
    Classic dynamic programming solution: dp[i][j] = minimum number of
    single-character edits (insert, delete, substitute) needed to
    transform a[:i] into b[:j].

    Base cases: transforming an empty string into a string of length j
    takes j insertions (and vice versa) -- that's the first row/column.
    Recurrence: if the current characters match, no edit needed at this
    position (carry over dp[i-1][j-1]); otherwise take the best of an
    insert, delete, or substitute (1 + minimum of the three neighboring
    subproblems).
    """
    len_a, len_b = len(a), len(b)

    # dp[i][j] represents edit distance between a[:i] and b[:j]
    dp = [[0] * (len_b + 1) for _ in range(len_a + 1)]

    for i in range(len_a + 1):
        dp[i][0] = i  # deleting all i characters of a
    for j in range(len_b + 1):
        dp[0][j] = j  # inserting all j characters of b

    for i in range(1, len_a + 1):
        for j in range(1, len_b + 1):
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]  # characters match, no edit
            else:
                dp[i][j] = 1 + min(
                    dp[i - 1][j],      # delete from a
                    dp[i][j - 1],      # insert into a
                    dp[i - 1][j - 1],  # substitute
                )

    return dp[len_a][len_b]


def similarity_ratio(a: str, b: str) -> float:
    """
    Normalizes edit distance into a 0.0-1.0 similarity score, so a fixed
    threshold means the same thing regardless of string length (a raw
    edit distance of 3 is huge for a 4-character string, trivial for a
    40-character one).
    """
    a_normalized = a.strip().lower()
    b_normalized = b.strip().lower()

    if not a_normalized and not b_normalized:
        return 1.0
    if not a_normalized or not b_normalized:
        return 0.0

    distance = levenshtein_distance(a_normalized, b_normalized)
    max_length = max(len(a_normalized), len(b_normalized))
    return 1.0 - (distance / max_length)


def is_fuzzy_match(
    a: str, b: str, threshold: float = DEFAULT_SIMILARITY_THRESHOLD
) -> bool:
    return similarity_ratio(a, b) >= threshold


def find_best_fuzzy_match(
    candidate: str,
    known_entities: list[str],
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> str | None:
    """
    Returns the closest matching known entity name if it clears the
    threshold, otherwise None (signaling a likely hallucination).
    """
    best_match: str | None = None
    best_score = 0.0

    for known in known_entities:
        score = similarity_ratio(candidate, known)
        if score > best_score:
            best_score = score
            best_match = known

    if best_score >= threshold:
        return best_match
    return None
