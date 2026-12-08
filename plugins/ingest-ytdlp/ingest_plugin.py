"""Bring a source into the hub: a YouTube (VOD) link section or a local file.

Local originals are never modified or copied (read-only); only their path is returned.
YouTube audio is always AAC: Resolve 21 cannot read Opus (Etap 0 finding).
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

import join
import scan
from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.procs import run_ffmpeg, run_tool
from studioflow_sdk.timecode import format_clock, parse_clock

# Best video up to 4K, AAC audio; fall back to anything (audio fixed afterwards).
FORMAT = "bv*[height<=2160][vcodec!*=vp9]+ba[acodec^=mp4a]/bv*[height<=2160]+ba[acodec^=mp4a]/bv*[height<=2160]+ba/b"
_PROGRESS = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")
# Kept (and transcribed) around a requested range, so the editor can widen the reel later
# without a new download or transcription.
HANDLE_S = Fraction(10)


def _ms(t: Fraction | None) -> int | None:
    return None if t is None else round(t * 1000)


def window(start: Fraction | None, end: Fraction | None) -> tuple[Fraction | None, Fraction | None]:
    """Requested range plus handles (``None`` = file start/end)."""
    return (max(Fraction(0), start - HANDLE_S) if start is not None else None,
            end + HANDLE_S if end is not None else None)  # fmt: skip


def ranges(start: Fraction | None, end: Fraction | None, origin: Fraction = Fraction(0)) -> dict[str, int | None]:
    """``in_ms``/``out_ms``: the prepared window (what gets transcribed); ``trim_*``: the reel
    range inside it. ``origin``: where the file starts in the source (a downloaded section)."""
    w0, w1 = window(start, end)
    return {
        "in_ms": _ms((w0 or Fraction(0)) - origin),
        "out_ms": _ms(w1 - origin) if w1 is not None else None,
        "trim_in_ms": _ms(start - origin) if start is not None else None,
        "trim_out_ms": _ms(end - origin) if end is not None else None,
    }


def parse_range(start: str | None, end: str | None) -> tuple[Fraction | None, Fraction | None]:
    s = parse_clock(start) if start else None
    e = parse_clock(end) if end else None
    if s is not None and e is not None and e <= s:
        raise PluginError("Koniec fragmentu musi być po początku", code="bad_range")
    return s, e


def recorded_at(info: dict[str, Any], origin: Fraction) -> dict[str, Any]:
    """When the downloaded file starts in real time (UTC ISO), for market data of that minute.
    A stream: its start (``release_timestamp``) plus the section start - exact. An upload: the
    upload time - the recording was earlier (``recorded_kind: upload``)."""
    live = bool(info.get("was_live") or info.get("live_status") in ("was_live", "post_live"))
    base = info.get("release_timestamp") if live else None
    kind = "live"
    if not base:
        base, kind = info.get("timestamp") or info.get("release_timestamp"), "upload"
    if not base:
        return {}
    t = datetime.fromtimestamp(float(base) + float(origin if kind == "live" else 0), tz=UTC)
    return {"recorded_at": t.isoformat(timespec="seconds"), "recorded_kind": kind}


def safe_name(text: str, limit: int = 60) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", text).strip().rstrip(".")
    return re.sub(r"\s+", " ", cleaned)[:limit] or "film"


class IngestPlugin(Plugin):
    @capability("ingest.source@1")
    def ingest(self, ctx: Context, source: dict[str, Any]) -> dict[str, Any]:
        kind = source.get("kind")
        start, end = parse_range(source.get("start"), source.get("end"))
        if kind == "file":
            path = Path(str(source.get("path", "")))
            if not path.is_file():
                raise PluginError(f"Nie znaleziono pliku: {path}", code="not_found")
            return {"path": str(path), "title": path.stem, "original": True, **ranges(start, end)}
        if kind == "files":
            joined = self._join(ctx, [Path(str(p)) for p in source.get("paths") or []])
            return {**joined, **ranges(start, end)}
        if kind == "url":
            return self._youtube(ctx, str(source.get("url", "")).strip(), start, end)
        raise PluginError("Nieznany rodzaj źródła", code="bad_source")

    def _join(self, ctx: Context, paths: list[Path]) -> dict[str, Any]:
        """Several takes from the camera, in the given order, as one file (stream copy).
        The originals stay untouched; the joined file is a new artifact."""
        if len(paths) < 2:
            raise PluginError("Podaj co najmniej dwa pliki", code="bad_source")
        for p in paths:
            if not p.is_file():
                raise PluginError(f"Nie znaleziono pliku: {p}", code="not_found")
        probes = []
        for i, p in enumerate(paths):
            ctx.progress(0.05 * i / len(paths), f"Analiza pliku {i + 1}/{len(paths)}")
            out = run_tool(
                ctx,
                [ctx.tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(p)],
                error_message=f"ffprobe nie odczytał pliku {p.name}",
            )
            probes.append(json.loads(out))
        sigs = [join.signature(pr) for pr in probes]
        if diff := join.mismatch(sigs, [p.name for p in paths]):
            raise PluginError(
                "Tych plików nie da się połączyć bez ponownego kodowania, bo mają różne ustawienia nagrywania: "
                f"{diff}. Zrób z nich osobne rolki albo połącz je w Resolve.",
                code="join_mismatch",
            )
        total_s = sum(float(pr.get("format", {}).get("duration") or 0) for pr in probes)
        size = sum(p.stat().st_size for p in paths)
        out_path = ctx.output_path(f"{safe_name(paths[0].stem)} +{len(paths) - 1}.mp4")
        if shutil.disk_usage(out_path.parent).free < size * 1.1:
            raise PluginError(
                f"Za mało miejsca na dysku na połączony plik (potrzeba ok. {size / 1e9:.1f} GB).",
                code="no_space",
            )
        listing = ctx.output_path("join.ffconcat")
        listing.write_text(join.concat_list(paths), encoding="utf-8")
        rotation = sigs[0].get("rotation") or 0
        # The camera's rotation (portrait recording) is kept explicitly: concat takes stream
        # settings from the first file only.
        rot = ["-display_rotation:v:0", str(rotation)] if rotation else []
        audio = ["-map", "0:a:0"] if sigs[0].get("acodec") else []
        run_ffmpeg(
            ctx,
            ["-f", "concat", "-safe", "0", *rot, "-i", str(listing), "-map", "0:v:0", *audio,
             "-c", "copy", "-f", "mp4", str(out_path)],
            duration_s=total_s,
            label=f"Łączenie {len(paths)} plików",
            base=0.05,
            span=0.95,
        )  # fmt: skip
        return {"path": str(out_path), "title": paths[0].stem, "original": False, "parts": [str(p) for p in paths]}

    @capability("ingest.scan@1")
    def scan(
        self, ctx: Context, source: dict[str, Any], language: str = "pl", prefer_asr: bool = False
    ) -> dict[str, Any]:
        """Whole VOD for the Clip Radar: audio only, captions, live chat, most-replayed, chapters."""
        kind = source.get("kind")
        if kind == "file":
            path = Path(str(source.get("path", "")))
            if not path.is_file():
                raise PluginError(f"Nie znaleziono pliku: {path}", code="not_found")
            return {"audio_path": str(path), "title": path.stem, "url": None, "duration_ms": None, "was_live": False,
                    "transcript_path": None, "transcript_source": None, "need_asr": True, "chat_path": None,
                    "chat_messages": 0, "heatmap": [], "chapters": []}  # fmt: skip
        if kind != "url":
            raise PluginError("Nieznany rodzaj źródła", code="bad_source")
        url = str(source.get("url", "")).strip()
        if not re.match(r"^https?://", url):
            raise PluginError("To nie wygląda na link (http/https)", code="bad_url")
        ytdlp = ctx.tool("yt-dlp")
        ctx.progress(0.01, "Pobieranie informacji o filmie")
        info = json.loads(
            run_tool(ctx, [ytdlp, "-J", "--no-playlist", "--no-warnings", url],
                     error_message="yt-dlp nie odczytał filmu (prywatny? zły link?)")
        )  # fmt: skip
        duration = info.get("duration")
        duration_ms = round(float(duration) * 1000) if duration else None
        ctx.work_dir.mkdir(parents=True, exist_ok=True)

        # 1) captions + chat replay: fast, and optional (a failure here never stops the scan)
        ctx.progress(0.03, "Napisy i czat z YouTube")
        langs = f"{language}-orig,{language}" + (",live_chat" if info.get("was_live") else "")
        try:
            run_tool(
                ctx,
                [ytdlp, "--no-playlist", "--no-warnings", "--skip-download", "--write-subs", "--write-auto-subs",
                 "--sub-langs", langs, "--sub-format", "json3/best", "-o", str(ctx.work_dir / "subs.%(ext)s"), url],
                error_message="Napisy/czat niedostępne",
            )  # fmt: skip
        except PluginError as exc:
            ctx.log(f"{exc} – radar użyje samej transkrypcji", level="warning")
        transcript_path = None
        subs = scan.pick_subtitles(sorted(ctx.work_dir.glob("subs.*.json3")), language)
        if subs is not None:
            tr = scan.json3_to_transcript(subs, language, duration_ms)
            if tr["words"]:
                transcript_path = ctx.output_path("transcript.json")
                transcript_path.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
        for f in ctx.work_dir.glob("subs.*.json3"):
            f.unlink()
        chat_path, chat_n = None, 0
        raw_chat = ctx.work_dir / "subs.live_chat.json"
        if raw_chat.is_file():
            chat = scan.parse_live_chat(raw_chat)
            raw_chat.unlink()  # contains author names and channel ids: never kept
            if chat:
                chat_path = ctx.output_path("chat.json")
                chat_path.write_text(json.dumps(chat, ensure_ascii=False), encoding="utf-8")
                chat_n = len(chat)

        # 2) audio of the whole VOD (energy signal; Whisper input when there are no captions)
        def on_line(line: str) -> None:
            m = _PROGRESS.search(line)
            if m:
                ctx.progress(0.1 + 0.88 * float(m.group(1)) / 100, "Pobieranie dźwięku całego filmu")

        run_tool(
            ctx,
            [ytdlp, "--no-playlist", "--newline", "--no-part", "-f", "ba[acodec^=mp4a]/ba", "-o",
             str(ctx.work_dir / "audio.%(ext)s"), url],
            on_line=on_line, error_message="Pobieranie dźwięku z YouTube nie powiodło się",
        )  # fmt: skip
        audio = sorted(ctx.work_dir.glob("audio.*"))
        if not audio:
            raise PluginError("yt-dlp nie zapisał dźwięku", code="no_output")
        ctx.progress(1.0, "Gotowe")
        return {
            "audio_path": str(audio[0]),
            "title": str(info.get("title") or "film"),
            "url": url,
            "channel": info.get("channel"),
            "duration_ms": duration_ms,
            "was_live": bool(info.get("was_live")),
            "transcript_path": str(transcript_path) if transcript_path else None,
            "transcript_source": "youtube" if transcript_path else None,
            "need_asr": prefer_asr or transcript_path is None,
            "chat_path": str(chat_path) if chat_path else None,
            "chat_messages": chat_n,
            "heatmap": scan.heatmap(info),
            "chapters": scan.chapters(info),
        }

    def _youtube(self, ctx: Context, url: str, start: Fraction | None, end: Fraction | None) -> dict[str, Any]:
        if not re.match(r"^https?://", url):
            raise PluginError("To nie wygląda na link (http/https)", code="bad_url")
        ytdlp = ctx.tool("yt-dlp")
        ctx.progress(0.02, "Pobieranie informacji o filmie")
        info = json.loads(
            run_tool(
                ctx,
                [ytdlp, "-J", "--no-playlist", "--no-warnings", url],
                error_message="yt-dlp nie odczytał filmu (prywatny? zły link?)",
            )
        )
        title = str(info.get("title") or "film")
        duration = info.get("duration")
        if start is None and end is None and duration and duration > 20 * 60:
            raise PluginError("Film ma ponad 20 minut. Podaj początek i koniec fragmentu.", code="range_required")
        out_tmpl = str(ctx.work_dir / "source.%(ext)s")
        args = [
            ytdlp,
            "--no-playlist",
            "--newline",
            "--no-part",
            "-f",
            FORMAT,
            "--merge-output-format",
            "mp4",
            "--ffmpeg-location",
            str(Path(ctx.tool("ffmpeg")).parent),
            "-o",
            out_tmpl,
        ]
        w0, w1 = window(start, end)
        if duration and w1 is not None:
            w1 = min(w1, Fraction(str(duration)))
        if start is not None or end is not None:
            s = format_clock(w0 or Fraction(0))
            e = format_clock(w1) if w1 is not None else "inf"
            args += ["--download-sections", f"*{s}-{e}", "--force-keyframes-at-cuts"]
        args.append(url)

        def on_line(line: str) -> None:
            m = _PROGRESS.search(line)
            if m:
                ctx.progress(0.05 + 0.8 * float(m.group(1)) / 100, "Pobieranie z YouTube")

        ctx.work_dir.mkdir(parents=True, exist_ok=True)
        run_tool(ctx, args, on_line=on_line, error_message="Pobieranie z YouTube nie powiodło się")
        files = sorted(p for p in ctx.work_dir.glob("source.*") if p.suffix.lower() in (".mp4", ".mkv", ".webm"))
        if not files:
            raise PluginError("yt-dlp nie zapisał pliku", code="no_output")
        path = self._ensure_aac(ctx, files[0])
        final = path.with_name(f"{safe_name(title)}{path.suffix}")
        path.replace(final)
        ctx.progress(1.0, "Pobrano")
        return {
            "path": str(final),
            "title": title,
            "original": False,
            # The file is the section from w0: the whole file is transcribed, the reel is inside it.
            **ranges(start, end, origin=w0 or Fraction(0)),
            "in_ms": 0,
            "out_ms": None,
            "url": url,
            "channel": info.get("channel"),
            "was_live": bool(info.get("was_live")),
            **recorded_at(info, w0 or Fraction(0)),
        }

    def _ensure_aac(self, ctx: Context, path: Path) -> Path:
        out = run_tool(
            ctx,
            [
                ctx.tool("ffprobe"),
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_name",
                "-of",
                "default=nw=1:nk=1",
                str(path),
            ],
        )
        codec = out.strip()
        if codec in ("aac", "") and path.suffix.lower() == ".mp4":
            return path
        ctx.progress(0.9, "Konwersja dźwięku do AAC (Resolve nie czyta Opus)")
        fixed = path.with_name("source_aac.mp4")
        run_tool(
            ctx,
            [
                ctx.tool("ffmpeg"),
                "-hide_banner",
                "-nostdin",
                "-y",
                "-i",
                str(path),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0?",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(fixed),
            ],
            error_message="Konwersja dźwięku nie powiodła się",
        )
        path.unlink()
        return fixed
