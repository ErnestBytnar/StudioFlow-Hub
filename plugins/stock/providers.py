"""Pexels and Pixabay search: request URLs and responses mapped to one result shape.

Result: ``{provider, id, kind, title, thumb, width, height, duration_ms, author, author_url,
page_url, file: {url, width, height}, license}``. ``file`` is the version the Hub downloads: the
largest one whose longer side is at most ``MAX_SIDE`` (Full HD is enough for a 1080x1920 reel).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode, urlparse

MAX_SIDE = 1920
LICENSES = {"pexels": "Pexels License", "pixabay": "Pixabay Content License"}
# Files are downloaded only from the providers' own hosts.
HOSTS = {
    "pexels": ("pexels.com", "vimeo.com", "vimeocdn.com"),
    "pixabay": ("pixabay.com",),
}
PEXELS_LOCALES = {"pl": "pl-PL", "en": "en-US"}
PEXELS_ORIENTATION = {"vertical": "portrait", "horizontal": "landscape", "square": "square"}
PIXABAY_ORIENTATION = {"vertical": "vertical", "horizontal": "horizontal"}


def host_allowed(provider: str, url: str) -> bool:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS.get(provider, ()))


def pexels_url(query: str, kind: str, orientation: str, lang: str, page: int, per_page: int) -> str:
    q: dict[str, Any] = {"query": query, "page": page, "per_page": min(80, per_page)}
    if orientation in PEXELS_ORIENTATION:
        q["orientation"] = PEXELS_ORIENTATION[orientation]
    if lang in PEXELS_LOCALES:
        q["locale"] = PEXELS_LOCALES[lang]
    path = "videos/search" if kind == "video" else "search"
    return f"https://api.pexels.com/v1/{path}?{urlencode(q)}"


def pixabay_url(key: str, query: str, kind: str, orientation: str, lang: str, page: int, per_page: int) -> str:
    q: dict[str, Any] = {"key": key, "q": query[:100], "page": page, "per_page": max(3, min(200, per_page)),
                         "safesearch": "true", "lang": lang if lang in ("pl", "en") else "en"}  # fmt: skip
    if kind == "video":
        q["video_type"] = "film"
        return f"https://pixabay.com/api/videos/?{urlencode(q)}"
    q["image_type"] = "photo"
    if orientation in PIXABAY_ORIENTATION:
        q["orientation"] = PIXABAY_ORIENTATION[orientation]
    return f"https://pixabay.com/api/?{urlencode(q)}"


def pick_file(files: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The largest file with the longer side <= MAX_SIDE, else the smallest one above it."""
    ok = [f for f in files if f.get("url") and f.get("width") and f.get("height")]
    if not ok:
        return None
    side = lambda f: max(int(f["width"]), int(f["height"]))  # noqa: E731
    fit = [f for f in ok if side(f) <= MAX_SIDE]
    best = max(fit, key=side) if fit else min(ok, key=side)
    return {"url": best["url"], "width": int(best["width"]), "height": int(best["height"])}


def parse_pexels(data: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    out = []
    if kind == "video":
        for v in data.get("videos") or []:
            files = [{"url": f.get("link"), "width": f.get("width"), "height": f.get("height")}
                     for f in v.get("video_files") or [] if f.get("file_type") == "video/mp4"]  # fmt: skip
            file = pick_file(files)
            if not file:
                continue
            user = v.get("user") or {}
            out.append({
                "provider": "pexels", "id": str(v["id"]), "kind": "video", "title": _slug_title(v.get("url", "")),
                "thumb": v.get("image") or "", "width": int(v.get("width") or file["width"]),
                "height": int(v.get("height") or file["height"]), "duration_ms": int(v.get("duration") or 0) * 1000,
                "author": user.get("name") or "", "author_url": user.get("url") or "", "page_url": v.get("url") or "",
                "file": file, "license": LICENSES["pexels"],
            })  # fmt: skip
        return out
    for p in data.get("photos") or []:
        src = p.get("src") or {}
        url = src.get("large2x") or src.get("large") or src.get("original")
        if not url:
            continue
        w, h = int(p.get("width") or 0), int(p.get("height") or 0)
        k = min(1.0, MAX_SIDE / max(w, h, 1))
        out.append({
            "provider": "pexels", "id": str(p["id"]), "kind": "photo", "title": p.get("alt") or "",
            "thumb": src.get("medium") or src.get("small") or url, "width": w, "height": h, "duration_ms": 0,
            "author": p.get("photographer") or "", "author_url": p.get("photographer_url") or "",
            "page_url": p.get("url") or "", "file": {"url": url, "width": round(w * k), "height": round(h * k)},
            "license": LICENSES["pexels"],
        })  # fmt: skip
    return out


def parse_pixabay(data: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    out = []
    for h in data.get("hits") or []:
        user = h.get("user") or ""
        author_url = f"https://pixabay.com/users/{user}-{h.get('user_id')}/" if user and h.get("user_id") else ""
        base = {"provider": "pixabay", "id": str(h["id"]), "kind": kind, "title": h.get("tags") or "",
                "author": user, "author_url": author_url, "page_url": h.get("pageURL") or "",
                "license": LICENSES["pixabay"]}  # fmt: skip
        if kind == "video":
            sizes = h.get("videos") or {}
            file = pick_file([{**v, "url": v.get("url")} for v in sizes.values() if isinstance(v, dict)])
            if not file:
                continue
            thumb = next((v.get("thumbnail") for v in (sizes.get(s) or {} for s in ("medium", "small", "tiny"))
                          if v.get("thumbnail")), "")  # fmt: skip
            out.append({**base, "thumb": thumb, "width": file["width"], "height": file["height"],
                        "duration_ms": int(h.get("duration") or 0) * 1000, "file": file})  # fmt: skip
        else:
            url = h.get("largeImageURL") or h.get("webformatURL")
            if not url:
                continue
            w, hh = int(h.get("imageWidth") or 0), int(h.get("imageHeight") or 0)
            k = min(1.0, 1280 / max(w, hh, 1))  # largeImageURL is at most 1280 px
            out.append({**base, "thumb": h.get("webformatURL") or h.get("previewURL") or url, "width": w,
                        "height": hh, "duration_ms": 0,
                        "file": {"url": url, "width": round(w * k), "height": round(hh * k)}})  # fmt: skip
    return out


def _slug_title(page_url: str) -> str:
    """Pexels video pages end with a slug: .../video/drone-shot-of-a-city-12345/."""
    slug = urlparse(page_url).path.rstrip("/").rsplit("/", 1)[-1]
    words = slug.split("-")
    if words and words[-1].isdigit():
        words = words[:-1]
    return " ".join(words).capitalize()


def interleave(*lists: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Results of both providers mixed one by one (neither one floods the top)."""
    out = []
    for i in range(max((len(x) for x in lists), default=0)):
        out.extend(x[i] for x in lists if i < len(x))
    return out
