"""Shared cache interface and key semantics."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from typing import Any

DEFAULT_TTL = 30 * 60  # 30 minutes
MAX_ENTRIES = 100


def make_cache_key(origin: str, destination: str, departure_key: str | None) -> str:
    """departure_key identifies the departure exactly (see routes._departure_cache_key)."""
    raw = json.dumps(
        [origin.lower().strip(), destination.lower().strip(), departure_key or ""],
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


class BaseRouteCache(ABC):
    @staticmethod
    def make_key(origin: str, destination: str, departure_key: str | None) -> str:
        return make_cache_key(origin, destination, departure_key)

    @abstractmethod
    def get(self, key: str) -> Any | None:
        raise NotImplementedError

    @abstractmethod
    def set(self, key: str, value: Any) -> None:
        raise NotImplementedError

    @abstractmethod
    def clear(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        return
