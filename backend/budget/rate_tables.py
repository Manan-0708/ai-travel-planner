"""
Module 6 support file: rate tables for budget computation.

Every number here is an illustrative starting estimate, not a verified
real-world price -- exactly like Module 2's budget-tier thresholds. In a
real production system (per our original architecture doc), these values
would live in a `cost_rate_tables` database table an admin can update,
not be hardcoded constants. Keeping them as clearly-named constants here
keeps this module dependency-free and easy to unit test, while making the
"this should really be in a database" intent explicit rather than hidden.
"""

from backend.extraction.preference_extractor import BudgetTier

# --- Accommodation: average cost per night in INR, by hotel preference ---
ACCOMMODATION_COST_PER_NIGHT_INR: dict[str, float] = {
    "hostel": 600,
    "budget_hotel": 1500,
    "mid_range_hotel": 3500,
    "luxury_hotel": 9000,
    "homestay": 1800,
}

# --- Food: average cost per day (3 meals) in INR, by budget tier ---
FOOD_COST_PER_DAY_INR: dict[BudgetTier, float] = {
    BudgetTier.BUDGET: 500,
    BudgetTier.MID_RANGE: 1200,
    BudgetTier.LUXURY: 3000,
}

# --- Activities/entry fees: flat average per day in INR, by budget tier ---
ACTIVITY_COST_PER_DAY_INR: dict[BudgetTier, float] = {
    BudgetTier.BUDGET: 300,
    BudgetTier.MID_RANGE: 800,
    BudgetTier.LUXURY: 2500,
}

# --- Transport: average cost per kilometer in INR, by mode ---
# Flight is intentionally NOT per-km scaled the same way -- see
# calculator.py, which applies a flat base fare for flights instead.
TRANSPORT_COST_PER_KM_INR: dict[str, float] = {
    "train": 1.5,
    "bus": 1.2,
    "car": 8.0,   # fuel + driver, round trip cost absorbed per km here
    "flight": 0.0,  # unused -- flights use FLIGHT_FLAT_FARE_INR instead
    "any": 3.0,   # rough blended average across modes
}
FLIGHT_FLAT_FARE_INR = 6000  # rough average one-way domestic fare estimate

# --- Route distances: curated table for common Indian routes ---
# Same design pattern as Module 3's KNOWN_DESTINATION_COORDINATES: a
# small, explicit, human-verified table checked first, with a documented
# fallback for anything not covered. Keys are (start, destination) pairs,
# lowercase, and are checked in BOTH directions by the lookup function.
ROUTE_DISTANCE_KM: dict[tuple[str, str], float] = {
    ("delhi", "manali"): 540,
    ("delhi", "shimla"): 340,
    ("delhi", "jaipur"): 280,
    ("delhi", "agra"): 230,
    ("delhi", "rishikesh"): 240,
    ("delhi", "amritsar"): 450,
    ("mumbai", "goa"): 590,
    ("mumbai", "udaipur"): 760,
    ("mumbai", "pondicherry"): 1180,
    ("chennai", "pondicherry"): 170,
    ("chennai", "munnar"): 570,
    ("chennai", "ooty"): 560,
    ("bangalore", "ooty"): 270,
    ("bangalore", "mysore"): 145,
    ("kochi", "munnar"): 130,
}

# Used when a (starting_city, destination) pair isn't in the curated
# table above. This is a rough national average for a "long-ish" domestic
# leisure trip -- explicitly a fallback, not a precise figure. Downstream
# consumers of BudgetBreakdown should treat `used_estimated_distance=True`
# as a signal to caveat the transport figure to the user.
DEFAULT_ROUTE_DISTANCE_KM = 500

# Contingency buffer applied to the subtotal, as a fraction (10%).
CONTINGENCY_BUFFER_RATE = 0.10

# Destination cost multiplier: the rate tables above are otherwise
# destination-AGNOSTIC -- a "budget hotel" in Manali and in Goa used the
# exact same flat number, even though real prices vary meaningfully by
# city. This is a rough, illustrative correction, not a precise
# real-estate/tourism price index -- same honesty as every other curated
# table in this project (see KNOWN_DESTINATION_COORDINATES in Module 3).
DESTINATION_COST_MULTIPLIER: dict[str, float] = {
    "goa": 1.3,
    "leh": 1.4,
    "mumbai": 1.25,
    "udaipur": 1.15,
    "manali": 1.1,
    "shimla": 1.05,
    "pondicherry": 1.05,
    "delhi": 1.0,
    "jaipur": 1.0,
    "agra": 0.95,
    "rishikesh": 0.9,
    "amritsar": 0.9,
    "varanasi": 0.85,
}
DEFAULT_DESTINATION_COST_MULTIPLIER = 1.0
