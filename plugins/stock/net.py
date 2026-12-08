"""HTTP for the stock APIs: JSON with optional headers and file downloads with a size cap.
Error details never carry the request URL (Pixabay takes the API key in the query)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from studioflow_sdk import PluginError

try:  # Verify TLS with the Windows certificate store (like browsers); Python's own bundle can be stale.
    import truststore

    truststore.inject_into_ssl()
except ImportError:  # pragma: no cover
    pass

UA = "StudioFlow-Hub/1.0"


def _open(url: str, headers: dict[str, str], timeout: float, retries: int) -> Any:
    if not url.startswith("https://"):
        raise PluginError("Obsługiwane są tylko linki https", code="bad_url")
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", **headers})  # noqa: S310
        try:
            return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - https checked above
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (401, 403):
                raise PluginError("Serwis odrzucił klucz API. Sprawdź go w Ustawieniach.", code="bad_api_key") from exc
            if exc.code == 429:
                raise PluginError(
                    "Limit zapytań serwisu na teraz się skończył. Spróbuj za chwilę.", code="rate_limited"
                ) from exc
            if exc.code >= 500 and attempt < retries:
                time.sleep(2)
                continue
            raise PluginError(f"Serwer odpowiedział błędem {exc.code}", code="http_error") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt < retries:
                time.sleep(2)
                continue
    raise PluginError(
        "Brak połączenia z internetem albo serwis nie odpowiada", code="network", details=type(last).__name__
    )


def get_json(url: str, headers: dict[str, str] | None = None, *, timeout: float = 20) -> Any:
    with _open(url, headers or {}, timeout, 1) as resp:
        return json.loads(resp.read(10 * 1024 * 1024).decode("utf-8"))


def download(url: str, dest: Path, *, max_bytes: int, timeout: float = 60) -> Path:
    """Streams ``url`` into ``dest``; stops past ``max_bytes``."""
    with _open(url, {}, timeout, 2) as resp, dest.open("wb") as out:
        size = int(resp.headers.get("Content-Length") or 0)
        if size > max_bytes:
            raise PluginError("Plik jest za duży", code="too_large")
        copied = 0
        while chunk := resp.read(1024 * 1024):
            copied += len(chunk)
            if copied > max_bytes:
                out.close()
                dest.unlink(missing_ok=True)
                raise PluginError("Plik jest za duży", code="too_large")
            out.write(chunk)
    if copied == 0:
        dest.unlink(missing_ok=True)
        raise PluginError("Serwis zwrócił pusty plik", code="empty")
    return dest
