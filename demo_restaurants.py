"""
demo_restaurants.py — shows both halves of Module 5:
1. The real API call (city-wide, dietary-filtered restaurant search).
2. The local, no-network day-assignment step, using a SYNTHETIC set of
   day cluster centers here (in the real pipeline, these centers come
   from Module 4's actual output, once the orchestrator wires them
   together in a later step).

Run from the project root:
    python demo_restaurants.py
"""

import asyncio

from dotenv import load_dotenv

from backend.retrieval.restaurants.google_restaurants_client import (
    GoogleRestaurantsProvider,
)
from backend.retrieval.restaurants.models import (
    RestaurantProviderConfigError,
    assign_restaurants_to_days,
)


async def main() -> None:
    load_dotenv()

    provider = GoogleRestaurantsProvider()
    try:
        summary = await provider.get_restaurants(
            destination="Manali", dietary_preference="vegetarian"
        )

        print(f"=== {len(summary.restaurants)} vegetarian restaurants found in Manali ===")
        for r in summary.restaurants:
            print(f"  - {r.name} | rating={r.rating} reviews={r.user_rating_count} | {r.price_level}")

        # Synthetic day cluster centers, standing in for Module 4's real
        # output until the orchestrator connects the two modules together.
        synthetic_day_centers = {
            1: (32.2432, 77.1892),   # roughly central Manali
            2: (32.3500, 77.3000),   # roughly toward Rohtang highway
            3: (32.2000, 77.1500),   # roughly toward Old Manali
        }

        assignments = assign_restaurants_to_days(synthetic_day_centers, summary.restaurants)

        for day, restaurants in assignments.items():
            print(f"\n=== Day {day} nearest restaurants ===")
            for r in restaurants:
                print(f"  - {r.name} (rating={r.rating})")

    except RestaurantProviderConfigError as exc:
        print(f"Configuration error: {exc}")
    finally:
        await provider.aclose()


if __name__ == "__main__":
    asyncio.run(main())
