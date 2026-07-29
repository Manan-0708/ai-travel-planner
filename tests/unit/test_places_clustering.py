"""
Unit tests for cluster_pois_by_day. Pure function, no network, no mocking
needed -- just construct POIs with known coordinates and check the output.
"""

from backend.extraction.preference_extractor import InterestTag
from backend.retrieval.places.models import PointOfInterest, cluster_pois_by_day


def _make_poi(place_id: str, lat: float, lon: float) -> PointOfInterest:
    return PointOfInterest(
        place_id=place_id,
        name=f"Place {place_id}",
        category=InterestTag.NATURE,
        latitude=lat,
        longitude=lon,
        rating=4.5,
        user_rating_count=100,
        address="somewhere",
        is_hidden_gem=False,
    )


def test_does_not_overload_one_day_when_most_pois_are_clustered_tightly():
    """
    Regression test for a real bug found via a live demo run: 24 POIs
    tightly clustered in one town, plus 2 outlier POIs several km away,
    produced a 24/1/1 split with plain k-means. This locks in the fix:
    a capacity-balanced assignment that caps how many POIs any single
    day can absorb.
    """
    in_town = [_make_poi(f"town_{i}", 32.24 + i * 0.001, 77.19 + i * 0.001) for i in range(24)]
    outlier_1 = _make_poi("outlier_1", 32.40, 77.35)  # several km away
    outlier_2 = _make_poi("outlier_2", 32.10, 77.05)  # several km away, different direction
    all_pois = in_town + [outlier_1, outlier_2]

    clusters = cluster_pois_by_day(all_pois, num_days=3)

    sizes = sorted(len(cluster) for cluster in clusters)
    # 26 POIs over 3 days should be roughly 9/9/8, not 24/1/1.
    assert sizes == [8, 9, 9]


def test_clusters_two_geographically_distinct_groups_separately():
    # Two tight clusters far apart from each other.
    north_group = [
        _make_poi("n1", 32.24, 77.19),
        _make_poi("n2", 32.25, 77.20),
        _make_poi("n3", 32.23, 77.18),
    ]
    south_group = [
        _make_poi("s1", 10.00, 76.30),
        _make_poi("s2", 10.01, 76.31),
        _make_poi("s3", 9.99, 76.29),
    ]
    all_pois = north_group + south_group

    clusters = cluster_pois_by_day(all_pois, num_days=2)

    assert len(clusters) == 2
    clustered_ids = [{poi.place_id for poi in cluster} for cluster in clusters]

    north_ids = {p.place_id for p in north_group}
    south_ids = {p.place_id for p in south_group}

    # The two geographic groups must not be split across day clusters --
    # each cluster should match one group entirely.
    assert clustered_ids[0] in (north_ids, south_ids)
    assert clustered_ids[1] in (north_ids, south_ids)
    assert clustered_ids[0] != clustered_ids[1]


def test_empty_poi_list_returns_empty_clusters():
    clusters = cluster_pois_by_day([], num_days=3)
    assert clusters == [[], [], []]


def test_fewer_pois_than_days_does_not_crash():
    pois = [_make_poi("a", 1.0, 1.0), _make_poi("b", 2.0, 2.0)]
    clusters = cluster_pois_by_day(pois, num_days=5)

    assert len(clusters) == 5
    total_assigned = sum(len(c) for c in clusters)
    assert total_assigned == 2  # both POIs end up somewhere, none lost
