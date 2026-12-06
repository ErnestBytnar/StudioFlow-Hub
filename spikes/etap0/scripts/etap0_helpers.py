"""StudioFlow Hub - Etap 0 - pomocnicze analizy.

  etap0_helpers.py yt-summary <yt-dlp -J json> <out json>
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

TIMESTAMP_RE = re.compile(r"(?<![\d:])(\d{1,2}:)?\d{1,2}:\d{2}(?![\d:])")


def to_seconds(ts: str) -> int:
    parts = [int(p) for p in ts.split(":")]
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


def yt_summary(src: Path, dst: Path) -> None:
    data = json.loads(src.read_text(encoding="utf-8-sig"))
    formats = data.get("formats") or []

    # Best height per video codec family (what YouTube offers for this video).
    families: dict[str, dict] = {}
    for f in formats:
        vcodec = (f.get("vcodec") or "none").split(".")[0]
        if vcodec in ("none", ""):
            continue
        fam = families.setdefault(vcodec, {"max_wysokosc": 0, "liczba_formatow": 0, "hdr": False})
        fam["liczba_formatow"] += 1
        fam["max_wysokosc"] = max(fam["max_wysokosc"], f.get("height") or 0)
        if (f.get("dynamic_range") or "SDR") != "SDR":
            fam["hdr"] = True
    audio = Counter((f.get("acodec") or "").split(".")[0] for f in formats if (f.get("vcodec") in (None, "none")) and f.get("acodec") not in (None, "none"))

    heatmap = data.get("heatmap") or []
    peaks = sorted(heatmap, key=lambda h: h.get("value", 0), reverse=True)[:8]

    comments = data.get("comments") or []
    stamp_counter: Counter[int] = Counter()
    comments_with_ts = 0
    for c in comments:
        found = [m.group(0) for m in TIMESTAMP_RE.finditer(c.get("text") or "")]
        if found:
            comments_with_ts += 1
        for ts in found:
            sec = to_seconds(ts)
            if 0 <= sec <= (data.get("duration") or 10**9):
                stamp_counter[(sec // 10) * 10] += 1  # 10-second buckets

    subtitles = sorted((data.get("subtitles") or {}).keys())
    auto_caps = data.get("automatic_captions") or {}

    summary = {
        "czas_s": data.get("duration"),
        "kanal_ma_rozdzialy": bool(data.get("chapters")),
        "rozdzialy": [{"start": c.get("start_time"), "tytul": c.get("title")} for c in (data.get("chapters") or [])][:40],
        "kodeki_wideo": families,
        "kodeki_audio": dict(audio),
        "most_replayed_dostepne": bool(heatmap),
        "most_replayed_punkty": len(heatmap),
        "most_replayed_szczyty": [{"start": round(p.get("start_time", 0)), "koniec": round(p.get("end_time", 0)), "wartosc": round(p.get("value", 0), 3)} for p in peaks],
        "komentarze_pobrane": len(comments),
        "komentarze_z_timestampem": comments_with_ts,
        "najczesciej_wspominane_momenty_10s": [{"od_s": k, "wzmianki": v} for k, v in stamp_counter.most_common(10)],
        "napisy_autora": subtitles,
        "napisy_automatyczne_pl": "pl" in auto_caps,
        "jezyk": data.get("language"),
        "na_zywo_bylo": data.get("was_live"),
    }
    dst.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"  Czas filmu: {summary['czas_s']} s")
    print(f"  Kodeki wideo: " + ", ".join(f"{k} (do {v['max_wysokosc']}p)" for k, v in families.items()))
    print(f"  'Najczesciej odtwarzane': {'TAK' if heatmap else 'brak'}  |  rozdzialy: {len(summary['rozdzialy'])}")
    print(f"  Komentarze: {len(comments)} pobranych, {comments_with_ts} z timestampem")
    print(f"  Napisy autora: {', '.join(subtitles) or 'brak'}  |  automatyczne PL: {'tak' if summary['napisy_automatyczne_pl'] else 'nie'}")


def main() -> int:
    if len(sys.argv) >= 4 and sys.argv[1] == "yt-summary":
        yt_summary(Path(sys.argv[2]), Path(sys.argv[3]))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
