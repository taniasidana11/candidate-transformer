"""Projection layer: turn the internal canonical record into the requested
output shape, then validate it. Kept strictly separate from the merge engine."""

from .projector import project
from .validator import validate, ValidationError
from .paths import resolve_path

__all__ = ["project", "validate", "ValidationError", "resolve_path"]
