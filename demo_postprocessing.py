"""
demo_postprocessing.py — chains the REAL Gemini output (same one reused
in Module 9's demo) through validation, then through post-processing, to
produce the actual final API response shape. Also demonstrates the
corrupted/hallucinated case to show the drop-vs-flag policy in action.

Run from the project root:
    python demo_postprocessing.py
"""

import copy
import json

from backend.response_validation.validator import validate_response
from backend.postprocessing.merger import post_process
from backend.extraction.preference_extractor import TravelProfile, InterestTag, BudgetTier
from backend.validation.input_schema import TravelStyle
from backend.budget.calculator import calculate_budget
from demo_validation import REAL_GEMINI_OUTPUT, build_matching_context


def main() -> None:
    context = build_matching_context()

    # TravelContext doesn't carry a TravelProfile directly, so we
    # reconstruct the minimal profile fields post_process actually needs.
    profile = TravelProfile(
        starting_city="Delhi", destination="Manali", num_days=2,
        travel_style=TravelStyle.BACKPACKER, interest_tags=[InterestTag.NATURE],
        budget_tier=BudgetTier.LUXURY, raw_budget=25000,
        dietary_preference="vegetarian", hotel_preference="budget_hotel",
        preferred_transport="bus",
    )
    budget = calculate_budget(profile)

    print("=== Post-processing the REAL, clean Gemini output ===")
    clean_report = validate_response(REAL_GEMINI_OUTPUT, context)
    final_response = post_process(clean_report, budget, profile)

    print(json.dumps(json.loads(final_response.model_dump_json()), indent=2)[:1500])
    print("...\n")
    print(f"had_hallucinations: {final_response.had_hallucinations}")
    print(f"Number of hidden gems in final output: {len(final_response.hidden_gems)}")
    print(f"Content warnings on day 1: {final_response.days[0].content_warnings}")

    print("\n\n=== Now with a deliberately hallucinated hidden gem AND day location ===")
    corrupted = copy.deepcopy(REAL_GEMINI_OUTPUT)
    corrupted["hidden_gems"] = [{"name": "The Secret Crystal Cave", "why": "made up"}]
    corrupted["days"][0]["evening"]["location"] = "The Fictional Golden Palace of Manali"

    corrupted_report = validate_response(corrupted, context)
    corrupted_final = post_process(corrupted_report, budget, profile)

    print(f"had_hallucinations: {corrupted_final.had_hallucinations}")
    print(f"Hidden gems in final output (hallucinated one should be GONE): {len(corrupted_final.hidden_gems)}")
    print(f"Day 1 content_warnings (should FLAG the fake palace, not remove it): {corrupted_final.days[0].content_warnings}")
    print(f"Day 1 evening location (still present, just flagged): {corrupted_final.days[0].evening.location}")


if __name__ == "__main__":
    main()
