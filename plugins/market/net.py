"""Small HTTP helper for public APIs (no keys, no user data in requests)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from studioflow_sdk import PluginError

try:  # Verify TLS with the Windows certificate store (like browsers); Python's own bundle can be stale.
    import truststore

    truststore.inject_into_ssl()
except ImportError:  # pragma: no cover
    pass

UA = "StudioFlow-Hub/1.0"
MAX_BYTES = 30 * 1024 * 1024


def get(url: str, *, timeout: float = 30, retries: int = 2) -> bytes:
    if not url.startswith(("https://", "http://")):
        raise PluginError("Obsługiwane są tylko linki http(s)", code="bad_url")
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - scheme checked above
                data = resp.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise PluginError("Plik jest za duży (limit 30 MB)", code="too_large")
                return data
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 429 and attempt < retries:
                time.sleep(15 * (attempt + 1))  # CoinGecko public rate limit
                continue
            if exc.code == 429:
                raise PluginError(
                    "Serwis z danymi chwilowo ogranicza zapytania. Spróbuj za minutę.", code="rate_limited"
                ) from exc
            raise PluginError(f"Serwer odpowiedział błędem {exc.code}", code="http_error", details=url) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt < retries:
                time.sleep(2)
                continue
    raise PluginError("Brak połączenia z internetem albo serwis nie odpowiada", code="network", details=str(last))


def get_json(url: str, **kw: Any) -> Any:
    return json.loads(get(url, **kw).decode("utf-8"))
