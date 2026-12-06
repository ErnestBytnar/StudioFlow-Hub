"""Cheap local signals for finding reel-worthy moments in long recordings.

Everything here is per second: voice energy (z-score against the local baseline), live chat
waves (shifted back by the stream delay), YouTube "most replayed" and hook words. Candidate
windows always start and end on sentence boundaries.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SENT_END = re.compile(r"[.!?…]+[\"'”)\]]*$")
HYPE = re.compile(r"(x+d+|ha(?:ha)+|hah|kek|lol|lmao|omg|wow|o kurwa|😂|🤣|🔥|🚀|💀|😮|😱|🤯|!{2,}|\?{2,})", re.I)
HOOK_WORDS = (
    "uwaga", "najważniejsz", "nikt ", "sekret", "błąd", "nigdy", "musisz", "prawda", "szok", "pułapk",
    "dlaczego", "zarobi", "strac", "likwidac", "ostrzega", "100x", "x10", "warning", "secret", "never",
    "mistake", "truth", "why ", "nobody", "insane",
)  # fmt: skip
CHAT_DELAY_S = 12  # viewers react a few seconds after they see it (stream latency + typing)


@dataclass
class Sentence:
    id: int
    start_ms: int
    end_ms: int
    text: str


def split_sentences(words: list[dict[str, Any]], max_words: int = 28, gap_ms: int = 900) -> list[Sentence]:
    out: list[Sentence] = []
    cur: list[dict[str, Any]] = []

    def flush() -> None:
        if cur:
            out.append(Sentence(len(out), int(cur[0]["start_ms"]), int(cur[-1]["end_ms"]),
                                " ".join(str(w["text"]) for w in cur)))  # fmt: skip
            cur.clear()

    for k, w in enumerate(words):
        if cur and int(w["start_ms"]) - int(cur[-1]["end_ms"]) > gap_ms:
            flush()
        cur.append(w)
        nxt = words[k + 1] if k + 1 < len(words) else None
        if _SENT_END.search(str(w["text"])) or len(cur) >= max_words or nxt is None:
            flush()
    return out


# -- per-second series -----------------------------------------------------------------------
def energy_db(ffmpeg: str, audio: str, check: Callable[[], None] = lambda: None) -> np.ndarray:
    """RMS loudness (dBFS) of every second of ``audio`` (decoded as 8 kHz mono, streamed)."""
    rate = 8000
    proc = subprocess.Popen(
        [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", audio, "-vn", "-ac", "1", "-ar", str(rate),
         "-f", "s16le", "-"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW,
    )  # fmt: skip
    assert proc.stdout is not None
    values: list[float] = []
    try:
        while True:
            check()
            buf = proc.stdout.read(rate * 2 * 60)  # one minute at a time
            if not buf:
                break
            x = np.frombuffer(buf[: len(buf) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
            n = len(x) // rate
            if n == 0:
                continue
            sec = x[: n * rate].reshape(n, rate)
            rms = np.sqrt(np.mean(sec * sec, axis=1)) + 1e-6
            values.extend((20 * np.log10(rms)).tolist())
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
    return np.asarray(values, dtype=np.float32)


def local_z(x: np.ndarray, window_s: int = 120) -> np.ndarray:
    """How much each second stands out from its surroundings (robust to slow level changes)."""
    if len(x) == 0:
        return x
    k = min(window_s, len(x))
    kernel = np.ones(k, dtype=np.float32) / k
    pad = np.pad(x, (k // 2, k - 1 - k // 2), mode="edge")
    base = np.convolve(pad, kernel, mode="valid")
    d = x - base
    sd = float(np.std(d)) or 1.0
    return (d / sd).astype(np.float32)


def smooth(x: np.ndarray, k: int) -> np.ndarray:
    if len(x) == 0 or k <= 1:
        return x
    return np.convolve(x, np.ones(k, dtype=np.float32) / k, mode="same").astype(np.float32)


def chat_series(chat: list[dict[str, Any]], n: int) -> np.ndarray:
    """Weighted messages per second, moved back by the reaction delay, smoothed over 10 s."""
    s = np.zeros(n, dtype=np.float32)
    for m in chat:
        t = int(m["t_ms"]) // 1000 - CHAT_DELAY_S
        if 0 <= t < n:
            s[t] += 1.0 + (0.7 if HYPE.search(str(m.get("text", ""))) else 0.0) + (3.0 if m.get("paid") else 0.0)
    return smooth(s, 10)


def heat_series(heatmap: list[dict[str, Any]], n: int) -> np.ndarray:
    s = np.zeros(n, dtype=np.float32)
    for h in heatmap:
        a, b = int(h["start_ms"]) // 1000, max(int(h["end_ms"]) // 1000, int(h["start_ms"]) // 1000 + 1)
        s[max(0, a) : min(n, b)] = np.maximum(s[max(0, a) : min(n, b)], float(h["value"]))
    return s


def keyword_series(sentences: list[Sentence], n: int) -> np.ndarray:
    s = np.zeros(n, dtype=np.float32)
    for st in sentences:
        low = st.text.lower() + " "
        hits = sum(1 for w in HOOK_WORDS if w in low) + (1 if re.search(r"\d+\s?(%|\$|k\b|tys)", low) else 0)
        if hits:
            a, b = st.start_ms // 1000, max(st.end_ms // 1000, st.start_ms // 1000 + 1)
            s[a:b] = np.maximum(s[a:b], min(1.0, 0.35 * hits))
    return s


@dataclass
class Series:
    energy_z: np.ndarray
    chat_z: np.ndarray | None
    chat_rate: np.ndarray | None
    heat: np.ndarray | None
    keywords: np.ndarray

    def to_json(self) -> dict[str, Any]:
        def r(a: np.ndarray | None) -> list[float] | None:
            return None if a is None else [round(float(v), 3) for v in a]

        return {"energy_z": r(self.energy_z), "chat_z": r(self.chat_z), "chat_rate": r(self.chat_rate),
                "heat": r(self.heat), "keywords": r(self.keywords)}  # fmt: skip

    @staticmethod
    def from_json(d: dict[str, Any]) -> Series:
        def a(v: list[float] | None) -> np.ndarray | None:
            return None if v is None else np.asarray(v, dtype=np.float32)

        return Series(np.asarray(d["energy_z"], dtype=np.float32), a(d.get("chat_z")), a(d.get("chat_rate")),
                      a(d.get("heat")), np.asarray(d["keywords"], dtype=np.float32))  # fmt: skip


def build_series(
    n: int, energy: np.ndarray, chat: list[dict[str, Any]] | None, heat: list[dict[str, Any]], sents: list[Sentence]
) -> Series:
    e = np.zeros(n, dtype=np.float32)
    e[: min(n, len(energy))] = energy[:n]
    rate = chat_series(chat, n) if chat else None
    return Series(
        energy_z=local_z(e),
        chat_z=local_z(rate, 300) if rate is not None else None,
        chat_rate=rate,
        heat=heat_series(heat, n) if heat else None,
        keywords=keyword_series(sents, n),
    )


# -- windows ----------------------------------------------------------------------------------
@dataclass
class Window:
    i: int  # first sentence id
    j: int  # last sentence id (inclusive)
    start_ms: int
    end_ms: int
    score: float  # local 0..1
    tags: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "score": round(self.score, 3)}


def score_window(series: Series, start_ms: int, end_ms: int) -> tuple[float, list[str]]:
    a, b = start_ms // 1000, max(end_ms // 1000, start_ms // 1000 + 1)
    n = len(series.energy_z)
    a, b = max(0, min(a, n - 1)), max(1, min(b, n))
    parts: list[tuple[float, float]] = []
    tags: list[str] = []
    ez = series.energy_z[a:b]
    top = np.sort(ez)[-max(1, len(ez) * 3 // 10) :]
    e = float(np.clip((float(np.mean(top)) + 0.5) / 3.0, 0, 1))
    parts.append((0.25, e))
    if float(np.mean(top)) > 1.2:
        tags.append("mocniejszy głos")
    if series.chat_z is not None and series.chat_rate is not None:
        b2 = min(n, b + 15)  # reactions to the punchline land right after it
        cz = float(np.max(series.chat_z[a:b2]))
        parts.append((0.40, float(np.clip(cz / 4.0, 0, 1))))
        mean = float(np.mean(series.chat_rate)) or 1e-6
        ratio = float(np.max(series.chat_rate[a:b2])) / mean
        if ratio >= 1.8:
            tags.append(f"czat ×{ratio:.1f}")
    if series.heat is not None:
        h = float(np.max(series.heat[a:b]))
        parts.append((0.30, h))
        if h >= 0.6:
            tags.append("najczęściej odtwarzane")
    k = float(np.max(series.keywords[a:b]))
    parts.append((0.15, k))
    if k >= 0.35:
        tags.append("mocne słowa / liczby")
    total_w = sum(w for w, _ in parts)
    return sum(w * v for w, v in parts) / total_w, tags


def candidate_windows(sents: list[Sentence], series: Series, min_ms: int, max_ms: int) -> list[Window]:
    out: list[Window] = []
    for i, s in enumerate(sents):
        j = i
        while j < len(sents) and sents[j].end_ms - s.start_ms < min_ms:
            j += 1
        if j >= len(sents):
            break
        ends = {j}
        k = j
        while k + 1 < len(sents) and sents[k + 1].end_ms - s.start_ms <= max_ms:
            k += 1
        ends.add(k)
        for e in sorted(ends):
            if sents[e].end_ms - s.start_ms > max_ms:
                continue
            score, tags = score_window(series, s.start_ms, sents[e].end_ms)
            out.append(Window(i, e, s.start_ms, sents[e].end_ms, score, tags))
    return out


def overlap(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    return inter / max(1, min(a[1] - a[0], b[1] - b[0]))


def pick_top(windows: list[Window], k: int, max_overlap: float = 0.3) -> list[Window]:
    chosen: list[Window] = []
    for w in sorted(windows, key=lambda w: -w.score):
        if all(overlap((w.start_ms, w.end_ms), (c.start_ms, c.end_ms)) <= max_overlap for c in chosen):
            chosen.append(w)
            if len(chosen) >= k:
                break
    return sorted(chosen, key=lambda w: w.start_ms)


# -- prompt -------------------------------------------------------------------------------------
def clock(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def transcript_block(sents: list[Sentence], only: list[Window] | None = None, context: int = 2) -> str:
    keep: set[int] | None = None
    if only is not None:
        keep = set()
        for w in only:
            keep.update(range(max(0, w.i - context), min(len(sents), w.j + context + 1)))
    lines: list[str] = []
    last = -2
    for s in sents:
        if keep is not None and s.id not in keep:
            continue
        if keep is not None and s.id != last + 1 and lines:
            lines.append("…")
        lines.append(f"s{s.id} [{clock(s.start_ms)}] {s.text}")
        last = s.id
    return "\n".join(lines)


def signals_block(top: list[Window]) -> str:
    rows = []
    for w in sorted(top, key=lambda w: -w.score):
        tags = ", ".join(w.tags) or "brak wyraźnych sygnałów"
        rows.append(
            f"s{w.i}–s{w.j} ({clock(w.start_ms)}–{clock(w.end_ms)}): {tags}; ocena sygnałów {round(w.score * 100)}"
        )
    return "\n".join(rows) or "(brak sygnałów)"


def render_template(text: str, values: dict[str, str]) -> dict[str, str]:
    """Template with ``## SYSTEM`` and ``## USER`` sections and ``{{name}}`` placeholders."""
    m = re.search(r"^## SYSTEM\s*$(.*?)^## USER\s*$(.*)\Z", text, flags=re.S | re.M)
    if not m:
        raise ValueError("Szablon promptu musi mieć sekcje ## SYSTEM i ## USER")

    def fill(part: str) -> str:
        return re.sub(r"\{\{(\w+)\}\}", lambda g: values.get(g.group(1), g.group(0)), part).strip()

    return {"system": fill(m.group(1)), "user": fill(m.group(2))}


def load_words(path: Path) -> list[dict[str, Any]]:
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    return [w for w in data.get("words", []) if str(w.get("text", "")).strip()]
