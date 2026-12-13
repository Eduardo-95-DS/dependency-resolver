"""Package dependency resolver: picks versions that satisfy every dependency,
range and conflict, prefers the newest versions, and explains failures."""

from .repo import Repository
from .resolve import resolve

__all__ = ["Repository", "resolve"]
