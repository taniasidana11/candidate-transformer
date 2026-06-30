"""Merge layer: cluster source records by identity, then resolve each cluster
into a single canonical profile with provenance and confidence."""

from .matcher import cluster_records
from .resolver import resolve_cluster

__all__ = ["cluster_records", "resolve_cluster"]
