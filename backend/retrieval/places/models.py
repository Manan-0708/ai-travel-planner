"""
Module 4 support file: data models, the geo-clustering algorithm, and
exceptions for Places retrieval.
"""

from backend.extraction.preference_extractor import InterestTag
from pydantic import BaseModel

# Hidden gem heuristic thresholds. Deliberately named constants, not
# magic numbers buried in logic -- these are a heuristic, not ground
# truth, and might need tuning once you see real results.
HIDDEN_GEM_MIN_RATING = 4.3
HIDDEN_GEM_MAX_REVIEW_COUNT = 500
MAX_HIDDEN_GEMS_RETURNED = 5

MAX_KMEANS_ITERATIONS = 20


class PointOfInterest(BaseModel):
    place_id: str
    name: str
    category: InterestTag
    latitude: float
    longitude: float
    rating: float
    user_rating_count: int
    address: str
    is_hidden_gem: bool


class DayCluster(BaseModel):
    day_number: int
    points_of_interest: list[PointOfInterest]


class PlacesSummary(BaseModel):
    """
    The single object the rest of the system consumes. Provider-agnostic
    -- nothing here mentions Google Places specifically.
    """

    destination: str
    day_clusters: list[DayCluster]
    hidden_gems: list[PointOfInterest]


class PlacesProviderError(Exception):
    """Base exception for anything that goes wrong retrieving places."""


class PlacesProviderConfigError(PlacesProviderError):
    """Raised when required configuration (e.g. an API key) is missing."""


class PlacesProviderBadResponseError(PlacesProviderError):
    """Raised when the provider responds but no usable places were found."""


def _squared_distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    """
    Plain squared Euclidean distance on raw lat/lon degrees. NOT
    geographically accurate over long distances (degrees of longitude
    shrink near the poles), but for POIs within a single city -- a few
    kilometers apart at most -- this approximation is more than good
    enough, and avoids pulling in a geodesic-distance library for a
    problem this small. Worth stating this limitation explicitly rather
    than pretending it's exact.
    """
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def order_pois_by_proximity(pois: list[PointOfInterest]) -> list[PointOfInterest]:
    """
    Greedy nearest-neighbor ordering WITHIN a single day's cluster: start
    from the first POI, then repeatedly jump to whichever remaining POI
    is closest to the current one.

    Why this exists: Module 4 already groups POIs into geographically
    coherent day clusters, but nothing previously constrained the VISITING
    ORDER within a day -- the LLM was left to guess a sensible
    morning->afternoon->evening sequence purely from a flat list, with no
    real distance information. That's exactly the kind of spatial
    reasoning task this project's own architecture doc said LLMs are
    unreliable at -- solved for day-grouping, but not day-ordering, until
    now. This function grounds the sequence in the same distance math
    already used for clustering, and the day context is now built from
    this ordered list, not the original unordered one.

    Greedy nearest-neighbor is NOT provably optimal (that's the NP-hard
    Traveling Salesman Problem) -- but for 3-6 points in a single day,
    a simple greedy heuristic produces a visibly sensible route without
    the complexity of an exact solver, which would be overkill at this
    scale.
    """
    if len(pois) <= 2:
        return pois  # nothing meaningful to reorder

    remaining = list(pois[1:])
    ordered = [pois[0]]
    current = pois[0]

    while remaining:
        nearest = min(
            remaining,
            key=lambda p: _squared_distance(
                (current.latitude, current.longitude), (p.latitude, p.longitude)
            ),
        )
        ordered.append(nearest)
        remaining.remove(nearest)
        current = nearest

    return ordered


def cluster_pois_by_day(
    pois: list[PointOfInterest], num_days: int
) -> list[list[PointOfInterest]]:
    """
    Groups POIs into `num_days` geographically coherent, SIZE-BALANCED
    clusters using k-means for geographic grouping, then a capacity-
    constrained greedy assignment pass to prevent lopsided days.

    Why the balancing pass exists (found via a real run, not theorized in
    advance): plain k-means on a small town like Manali produced a 24 / 3
    / 3 split -- almost every attraction sits within the town itself,
    while two waterfalls happen to be several km out on the highway.
    Geographically, that's an accurate clustering (the waterfalls really
    are isolated), but it produces a useless itinerary: one massively
    overloaded day and two nearly empty ones. Naive geographic clustering
    assumes attractions are roughly evenly spread in space -- for a
    compact town, that assumption is false, and the algorithm needs a
    second constraint (fair capacity per day) layered on top of the first
    (geographic closeness), not instead of it.
    """
    if not pois:
        return [[] for _ in range(num_days)]

    k = min(num_days, len(pois))
    centroids = [(p.latitude, p.longitude) for p in pois[:k]]
    assignments = [0] * len(pois)

    # --- Phase 1: plain k-means to find natural geographic centroids ---
    for _ in range(MAX_KMEANS_ITERATIONS):
        changed = False
        for i, poi in enumerate(pois):
            point = (poi.latitude, poi.longitude)
            distances = [_squared_distance(point, c) for c in centroids]
            nearest_cluster = distances.index(min(distances))
            if assignments[i] != nearest_cluster:
                assignments[i] = nearest_cluster
                changed = True

        for cluster_idx in range(k):
            members = [
                pois[i] for i in range(len(pois)) if assignments[i] == cluster_idx
            ]
            if members:
                centroids[cluster_idx] = (
                    sum(m.latitude for m in members) / len(members),
                    sum(m.longitude for m in members) / len(members),
                )

        if not changed:
            break

    # If there are fewer natural geographic groups (k) than trip days
    # (num_days), pad the centroid list by repeating the last one so
    # every day index has a reference point to measure distance against.
    if k < num_days:
        centroids = centroids + [centroids[-1]] * (num_days - k)

    # --- Phase 2: capacity-balanced greedy assignment ---
    # Fair-share capacity per day: total POIs split as evenly as
    # possible, with any remainder going to the first few days.
    base_size = len(pois) // num_days
    remainder = len(pois) % num_days
    remaining_capacity = [
        base_size + (1 if day < remainder else 0) for day in range(num_days)
    ]

    def distance_to_nearest_centroid(poi: PointOfInterest) -> float:
        point = (poi.latitude, poi.longitude)
        return min(_squared_distance(point, c) for c in centroids)

    # Process the most geographically "confident" POIs first (closest to
    # some centroid), so clearly-in-town POIs claim their natural day
    # before capacity fills up and later POIs get pushed to overflow days.
    ordered_pois = sorted(pois, key=distance_to_nearest_centroid)

    clusters: list[list[PointOfInterest]] = [[] for _ in range(num_days)]
    for poi in ordered_pois:
        point = (poi.latitude, poi.longitude)
        distances = [_squared_distance(point, c) for c in centroids]
        # Try days in order of nearest centroid first; take the first one
        # that still has room. This is what prevents any single day from
        # absorbing a disproportionate share of POIs.
        for day_index in sorted(range(num_days), key=lambda d: distances[d]):
            if remaining_capacity[day_index] > 0:
                clusters[day_index].append(poi)
                remaining_capacity[day_index] -= 1
                break

    return clusters
