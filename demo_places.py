"""
demo_places.py — throwaway script to see Module 4 (Places Retrieval) hit
the real Google Places API and come back with clustered POIs.

Requires a .env file with GOOGLE_PLACES_API_KEY set (copy .env.example).

Run from the project root:
    python demo_places.py
"""

import asyncio

from dotenv import load_dotenv

from backend.extraction.preference_extractor import InterestTag
from backend.retrieval.places.google_places_client import GooglePlacesProvider
from backend.retrieval.places.models import PlacesProviderConfigError


async def main() -> None:
    load_dotenv()

    provider = GooglePlacesProvider()
    try:
        summary = await provider.get_places(
            destination="Manali",
            interest_tags=[
                InterestTag.NATURE,
                InterestTag.ADVENTURE,
                InterestTag.HERITAGE,
            ],
            num_days=3,
        )

        for cluster in summary.day_clusters:
            print(f"\n=== Day {cluster.day_number} ({len(cluster.points_of_interest)} places) ===")
            for poi in cluster.points_of_interest:
                print(
                    f"  - {poi.name} [{poi.category.value}] "
                    f"rating={poi.rating} reviews={poi.user_rating_count}"
                )

        print(f"\n=== Hidden gems ({len(summary.hidden_gems)}) ===")
        for gem in summary.hidden_gems:
            print(f"  - {gem.name} (rating={gem.rating}, reviews={gem.user_rating_count})")

    except PlacesProviderConfigError as exc:
        print(f"Configuration error: {exc}")
    finally:
        await provider.aclose()


if __name__ == "__main__":
    asyncio.run(main())
