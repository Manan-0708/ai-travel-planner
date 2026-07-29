import time

from backend.retrieval.common.text_sanitizer import sanitize_entity_name
from backend.retrieval.common.retry import CircuitBreaker
from backend.retrieval.restaurants.models import friendly_price_level
from backend.retrieval.places.models import PointOfInterest, order_pois_by_proximity
from backend.extraction.preference_extractor import InterestTag, BudgetTier, TravelProfile
from backend.validation.input_schema import TravelStyle
from backend.budget.calculator import calculate_budget


# --- Name sanitization ---

def test_sanitize_strips_decorative_unicode_and_foreign_spam():
    dirty_name = "\U0001d413\U0001d434\U0001d442 kitchen \u05d4\u05e7\u05e4\u05d4 \u05d4\u05d8\u05d5\u05d1 \u05d1\u05d9\u05d5\u05ea\u05e8"
    result = sanitize_entity_name(dirty_name)

    assert "kitchen" in result.lower()
    assert all(ord(c) < 128 for c in result)


def test_sanitize_keeps_plain_ascii_names_unchanged():
    assert sanitize_entity_name("Hadimba Devi Temple") == "Hadimba Devi Temple"


def test_sanitize_falls_back_to_original_for_fully_non_ascii_name():
    fully_hindi = "\u0928\u092e\u0938\u094d\u0924\u0947"
    result = sanitize_entity_name(fully_hindi)
    assert result == fully_hindi  # nothing ASCII to fall back to except the original


# --- Friendly price level display ---

def test_friendly_price_level_maps_known_values():
    assert friendly_price_level("PRICE_LEVEL_INEXPENSIVE") == "$"
    assert friendly_price_level("PRICE_LEVEL_MODERATE") == "$$"


def test_friendly_price_level_handles_unknown_gracefully():
    assert friendly_price_level("SOME_NEW_UNKNOWN_VALUE") == "Price not listed"


# --- Within-day nearest-neighbor sequencing ---

def _poi(place_id, lat, lon):
    return PointOfInterest(
        place_id=place_id, name=place_id, category=InterestTag.NATURE,
        latitude=lat, longitude=lon, rating=4.5, user_rating_count=100,
        address="", is_hidden_gem=False,
    )


def test_order_pois_by_proximity_produces_a_sensible_route():
    # A, C, B laid out on a line -- naive order visits A -> C -> B,
    # which skips past C's neighbor B then backtracks. Nearest-neighbor
    # from A should go A -> C (closest) -> B.
    a = _poi("A", 0.0, 0.0)
    b = _poi("B", 0.0, 2.0)
    c = _poi("C", 0.0, 1.0)

    ordered = order_pois_by_proximity([a, b, c])

    assert [p.place_id for p in ordered] == ["A", "C", "B"]


def test_order_pois_by_proximity_leaves_short_lists_unchanged():
    a = _poi("A", 0.0, 0.0)
    b = _poi("B", 1.0, 1.0)
    assert order_pois_by_proximity([a, b]) == [a, b]
    assert order_pois_by_proximity([a]) == [a]
    assert order_pois_by_proximity([]) == []


# --- Destination-aware budget multiplier ---

def _profile(**overrides):
    defaults = dict(
        starting_city="Delhi", destination="Delhi", num_days=3,
        travel_style=TravelStyle.BACKPACKER, interest_tags=[InterestTag.NATURE],
        budget_tier=BudgetTier.MID_RANGE, raw_budget=50000,
        dietary_preference="vegetarian", hotel_preference="budget_hotel",
        preferred_transport="bus",
    )
    defaults.update(overrides)
    return TravelProfile(**defaults)


def test_expensive_destination_costs_more_than_cheap_destination():
    goa_profile = _profile(destination="Goa")   # multiplier 1.3
    varanasi_profile = _profile(destination="Varanasi")  # multiplier 0.85

    goa_budget = calculate_budget(goa_profile)
    varanasi_budget = calculate_budget(varanasi_profile)

    assert goa_budget.destination_cost_multiplier == 1.3
    assert varanasi_budget.destination_cost_multiplier == 0.85
    assert goa_budget.accommodation_cost > varanasi_budget.accommodation_cost


def test_unknown_destination_uses_default_multiplier_of_one():
    profile = _profile(destination="SomeUncuratedTown")
    budget = calculate_budget(profile)

    assert budget.destination_cost_multiplier == 1.0


# --- Circuit breaker ---

class FakeClock:
    def __init__(self, start=0.0):
        self.current_time = start

    def __call__(self):
        return self.current_time

    def advance(self, seconds):
        self.current_time += seconds


def test_circuit_stays_closed_below_failure_threshold():
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=10, clock=clock)

    breaker.record_failure()
    breaker.record_failure()

    assert breaker.is_open() is False


def test_circuit_opens_after_reaching_failure_threshold():
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=10, clock=clock)

    breaker.record_failure()
    breaker.record_failure()
    breaker.record_failure()

    assert breaker.is_open() is True


def test_circuit_closes_again_after_cooldown_elapses():
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=2, cooldown_seconds=10, clock=clock)

    breaker.record_failure()
    breaker.record_failure()
    assert breaker.is_open() is True

    clock.advance(11)  # past cooldown
    assert breaker.is_open() is False  # allowed through as a trial


def test_a_success_resets_the_failure_count():
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=10, clock=clock)

    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    breaker.record_failure()

    # Only 2 consecutive failures since the reset -- still below threshold of 3
    assert breaker.is_open() is False
