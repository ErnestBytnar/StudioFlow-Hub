"""Fear & Greed index of a day (alternative.me, free, daily values; attribution on the graphic)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

URL = "https://api.alternative.me/fng/?limit=0&format=json"


def fear_greed(fetch: Callable[[str], Any], day: str) -> int | None:
    """The index (0-100) of ``day`` (ISO date, UTC), or None when that day has no value."""
    for row in (fetch(URL) or {}).get("data") or []:
        try:
            when = datetime.fromtimestamp(int(row["timestamp"]), tz=UTC).date().isoformat()
            if when == day:
                return max(0, min(100, int(row["value"])))
        except (KeyError, TypeError, ValueError):
            continue
    return None
