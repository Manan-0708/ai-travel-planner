"""
Orchestrator support: computes each day cluster's center point, bridging
Module 4's output (day_clusters, each a list of POIs) into the shape
Module 5's assign_restaurants_to_days actually needs
(dict[int, (lat, lon)]).

This glue logic belongs in the orchestrator, not in Module 4 or Module 5
themselves -- neither module should need to know about the other's
internal shape; the orchestrator is exactly the place where cross-module
translation like this should live.
"""

from backend.retrieval.places.models import DayCluster


def compute_day_cluster_centers(
    day_clusters: list[DayCluster],
) -> dict[int, tuple[float, float]]:
    centers: dict[int, tuple[float, float]] = {}

    for cluster in day_clusters:
        if not cluster.points_of_interest:
            continue  # a day with zero POIs has no meaningful center
        avg_lat = sum(p.latitude for p in cluster.points_of_interest) / len(
            cluster.points_of_interest
        )
        avg_lon = sum(p.longitude for p in cluster.points_of_interest) / len(
            cluster.points_of_interest
        )
        centers[cluster.day_number] = (avg_lat, avg_lon)

    return centers
