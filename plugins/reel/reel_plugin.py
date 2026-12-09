"""Reel capabilities: caption layout, OTIO composition, express render, alpha caption overlay."""

from __future__ import annotations

import json
import shutil
from fractions import Fraction
from pathlib import Path
from typing import Any

import audio as reel_audio
import color
import geometry
from captions import build_chunks, style_with_defaults
from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk import reel_otio as timeline
from studioflow_sdk.procs import run_ffmpeg


def _sec(frames: int, fps: Fraction) -> str:
    """Frame count -> seconds string for ffmpeg arguments (format boundary)."""
    return f"{float(Fraction(frames) / fps):.6f}"


def _pieces(entry: dict[str, Any]) -> list[dict[str, Any]]:
    return entry.get("segments") or [
        {"start_frame": entry["start_frame"], "frames": entry["frames"], "record_frame": 0}
    ]


def _merged(pieces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pieces joined where they continue each other in the source and in the reel (a layer cut
    at camera moves reads the same frames as the audio)."""
    out: list[dict[str, Any]] = []
    for p in pieces:
        last = out[-1] if out else None
        if (
            last is not None
            and last["start_frame"] + last["frames"] == p["start_frame"]
            and last["record_frame"] + last["frames"] == p["record_frame"]
        ):
            out[-1] = {**last, "frames": last["frames"] + p["frames"]}
        else:
            out.append({k: p[k] for k in ("start_frame", "frames", "record_frame")})
    return out


def _window(entry: dict[str, Any], fps: Fraction) -> list[str]:
    """``-ss``/``-t`` reading the source once over all of the entry's pieces."""
    pieces = _merged(_pieces(entry))
    first = pieces[0]["start_frame"]
    span = max(p["start_frame"] + p["frames"] for p in pieces) - first
    return ["-ss", _sec(first, fps), "-t", _sec(span, fps)]


def audio_graph(idx: int, entry: dict[str, Any], fps: Fraction, post: list[str], label: str = "aout") -> list[str]:
    """Filter chains taking input ``idx``'s audio to ``[label]``: the kept pieces back to back
    (4 ms fades so the cuts do not click), then the ``post`` filters (clean-up, loudness)."""
    pieces = _pieces(entry)
    tail = ",".join(post) if post else "anull"
    if len(pieces) == 1:
        return [f"[{idx}:a:0]{tail}[{label}]"]
    first = pieces[0]["start_frame"]
    graph = []
    for k, p in enumerate(pieces):
        a, n = p["start_frame"] - first, p["frames"]
        graph.append(
            f"[{idx}:a:0]atrim=start={_sec(a, fps)}:end={_sec(a + n, fps)},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d=0.004,afade=t=out:st={float(Fraction(n) / fps) - 0.004:.6f}:d=0.004[ap{k}]"
        )
    graph.append("".join(f"[ap{k}]" for k in range(len(pieces))) + f"concat=n={len(pieces)}:v=0:a=1,{tail}[{label}]")
    return graph


def build_measure_args(plan: dict[str, Any], post: list[str], target: float) -> list[str]:
    """First loudness pass: only the reel's audio (same pieces and clean-up), report to the log."""
    entry = plan["audio"]
    fps: Fraction = plan["fps"]
    graph = audio_graph(0, entry, fps, [*post, reel_audio.measure_filter(target)], label="am")
    return [*_window(entry, fps), "-i", entry["path"], "-filter_complex", ";".join(graph),
            "-map", "[am]", "-f", "null", "-"]  # fmt: skip


def fx_graph(fx: list[dict[str, Any]], fps: Fraction, w: int, h: int, last: str) -> tuple[list[str], str]:
    """Effects on the composed camera picture (under graphics and captions): each one works on
    a copy cut to its frames (``trim``) laid over the picture only while it lasts. The motion
    comes from ``reel_otio.fx_exprs``, the same curves as the preview (``lib/fx.ts``)."""
    graph: list[str] = []
    half = Fraction(1, 2) / fps
    # A split screen's slide first: the other effects work on the moved picture.
    fx = sorted(fx, key=lambda x: x["kind"] != "slide")
    for i, x in enumerate(fx):
        e = timeline.fx_exprs(x, fps)
        a, b = Fraction(x["start"]) / fps, Fraction(x["start"] + x["frames"]) / fps
        trim = f"trim=start={float(a):.6f}:end={float(b):.6f}"
        on = f"enable='between(t,{float(a + half):.6f},{float(b - half):.6f})'"
        main, copy, out = f"fx{i}m", f"fx{i}c", f"fx{i}"
        graph.append(f"[{last}]split[{main}][{copy}]")
        kind, k = x["kind"], x["strength"]
        if kind == "slide":
            # The moved copy over the picture; the band it uncovers stays under the split.
            graph.append(f"[{copy}]{trim}[fx{i}x]")
            graph.append(f"[{main}][fx{i}x]overlay=x=0:y='{h}*{e['dy']}':eof_action=pass:{on}[{out}]")
        elif kind == "whip":
            blur = max(1, round(timeline.FX_WHIP_BLUR * k * w))
            d = e["dx"]
            graph.append(f"[{copy}]{trim},avgblur=sizeX={blur}:sizeY=1,split[fx{i}a][fx{i}b]")
            graph.append(f"[{main}][fx{i}a]overlay=x='{w}*{d}':y=0:eof_action=pass:{on}[fx{i}o]")
            # The copy that fills the gap: the same frame one width further.
            graph.append(f"[fx{i}o][fx{i}b]overlay=x='{w}*{d}+if(lt({d},0),{w},-{w})':y=0:eof_action=pass:{on}[{out}]")
        else:
            if kind == "zoom":
                z = e["zoom"]
                chain = (f"scale=w='2*ceil({w}*{z}/2)':h='2*ceil({h}*{z}/2)':eval=frame:flags=bicubic,"
                         f"crop={w}:{h}:x='(iw-{w})/2':y='(ih-{h})/2'")  # fmt: skip
            elif kind == "flash":
                chain = f"eq=brightness='{e['flash']}':eval=frame"
            else:  # shake, glitch: a slightly larger picture moved inside the frame
                m = 1.14
                sw, sh = 2 * round(w * m / 2), 2 * round(h * m / 2)
                dy = e.get("dy", "0")
                chain = (f"scale={sw}:{sh}:flags=bicubic,"
                         f"crop={w}:{h}:x='(iw-{w})/2+{w}*{e['dx']}':y='(ih-{h})/2+{h}*{dy}'")  # fmt: skip
                if kind == "glitch":
                    r = max(1, round(timeline.FX_RGB * k * w / 1080))
                    chain += f",rgbashift=rh=-{r}:bh={r}"
            graph.append(f"[{copy}]{trim},{chain}[fx{i}x]")
            graph.append(f"[{main}][fx{i}x]overlay=x=0:y=0:eof_action=pass:{on}[{out}]")
        last = out
    return graph, last


def build_render_args(
    plan: dict[str, Any], *, lut: str | None = None, audio_post: list[str] | None = None
) -> tuple[list[str], list[str]]:
    """Return (input args, filter/mapping args) for the express render of a plan.

    A rough cut (several source pieces) reads the source once over the whole span and keeps
    the pieces' frames with ``select``. ``lut``: a .cube file name (relative to the working
    directory, so no path escaping in the graph) applied to the camera layers after scaling.
    ``audio_post``: filters after the audio pieces are joined (clean-up, loudness)."""
    fps: Fraction = plan["fps"]
    w, h = plan["width"], plan["height"]
    inputs: list[tuple[Any, ...]] = []
    input_args: list[str] = []
    graph: list[str] = []

    def input_index(entry: dict[str, Any]) -> int:
        pieces = _merged(_pieces(entry))
        key = (entry["path"], tuple((p["start_frame"], p["frames"]) for p in pieces))
        if key not in inputs:
            inputs.append(key)
            input_args.extend([*_window(entry, fps), "-i", entry["path"]])
        return inputs.index(key)

    def video_in(entry: dict[str, Any]) -> str:
        """Filter chain start for the entry's video, cut to its pieces."""
        idx = input_index(entry)
        pieces = _merged(_pieces(entry))
        if len(pieces) == 1:
            return f"[{idx}:v]"
        first = pieces[0]["start_frame"]
        keep = "+".join(
            f"between(n,{p['start_frame'] - first},{p['start_frame'] - first + p['frames'] - 1})" for p in pieces
        )
        return f"[{idx}:v]select='{keep}',setpts=N*{fps.denominator}/{fps.numerator}/TB,"

    total = max((v["frames"] for v in plan["video"]), default=0)
    rate = f"{fps.numerator}/{fps.denominator}"
    graph.append(f"color=c=black:s={w}x{h}:r={rate}:d={_sec(total, fps)}[bg]")
    last = "bg"
    half = Fraction(1, 2) / fps  # time tests at frame centres, never on a boundary
    grade = f",lut3d=file={lut}:interp=tetrahedral" if lut else ""

    def spans(pieces: list[dict[str, Any]]) -> str:
        return "+".join(
            f"between(t,{float(Fraction(p['record_frame']) / fps + half):.6f},"
            f"{float(Fraction(p['record_frame'] + p['frames']) / fps - half):.6f})"
            for p in pieces
        )

    for i, v in enumerate(plan["video"]):
        s = v["slot"]
        src = video_in(v)  # "[i:v]" or "[i:v]select=…,setpts=…," (a rough cut)
        # Still pieces grouped by crop (the punch-in changes it): the first crop covers the whole
        # layer, each other one is laid over it only while its pieces play. A piece inside a
        # camera move gets its own chain: only its frames, scaled up frame by frame (smooth zoom).
        crops: dict[tuple[int, int, int, int], list[dict[str, Any]]] = {}
        chains: list[tuple[str, str]] = []  # (filters, enable expression or "")
        moving = []
        for piece in _pieces(v):
            if piece.get("camera"):
                moving.append(piece)
                continue
            c = piece.get("crop") or v["crop"]
            crops.setdefault((c["x"], c["y"], c["w"], c["h"]), []).append(piece)
        for j, ((cx, cy, cw, ch), pieces) in enumerate(crops.items()):
            chain = f"crop={cw}:{ch}:{cx}:{cy},scale={s['w']}:{s['h']}:flags=lanczos,setsar=1{grade}"
            chains.append((chain, spans(pieces) if j > 0 else ""))
        for p in moving:
            cam, b = p["camera"], p["camera"]["base"]
            z = timeline.camera_expr(cam, fps)
            sw, sh = s["w"], s["h"]
            chain = (
                f"trim=start={_sec(p['record_frame'], fps)}:end={_sec(p['record_frame'] + p['frames'], fps)},"
                f"crop={b['w']}:{b['h']}:{b['x']}:{b['y']},"
                f"scale=w='2*ceil({sw}*{z}/2)':h='2*ceil({sh}*{z}/2)':eval=frame:flags=lanczos,"
                f"crop={sw}:{sh}:x='(iw-{sw})*{cam['ax']:.4f}':y='(ih-{sh})*{cam['ay']:.4f}',setsar=1{grade}"
            )
            chains.append((chain, spans([p])))
        if len(chains) > 1:
            graph.append(f"{src}split={len(chains)}" + "".join(f"[s{i}_{j}]" for j in range(len(chains))))
        for j, (chain, enable) in enumerate(chains):
            inp = f"[s{i}_{j}]" if len(chains) > 1 else src
            graph.append(f"{inp}{chain}[l{i}_{j}]")
            when = f":enable='{enable}'" if enable else ""
            graph.append(f"[{last}][l{i}_{j}]overlay=x={s['x']}:y={s['y']}:eof_action=pass{when}[o{i}_{j}]")
            last = f"o{i}_{j}"
    fx_lines, last = fx_graph(plan.get("fx") or [], fps, w, h, last)
    graph.extend(fx_lines)
    for k, g in enumerate(plan.get("graphics", [])):
        inputs.append((g["path"], -1, k))  # keep input numbering shared with input_index()
        input_args.extend(["-i", g["path"]])
        start = _sec(g["record_frame"], fps)
        end = _sec(g["record_frame"] + g["frames"], fps)
        graph.append(f"[{len(inputs) - 1}:v]setpts=PTS-STARTPTS+{start}/TB[g{k}]")
        graph.append(f"[{last}][g{k}]overlay=x=0:y=0:eof_action=pass:enable='between(t,{start},{end})'[go{k}]")
        last = f"go{k}"
    graph.append(f"[{last}]format=yuv420p[vout]")
    maps = ["-map", "[vout]"]
    audio = plan.get("audio")
    if audio:
        idx = input_index(audio)
        if len(_pieces(audio)) == 1 and not audio_post:
            maps += ["-map", f"{idx}:a:0"]
        else:
            graph.extend(audio_graph(idx, audio, fps, audio_post or []))
            maps += ["-map", "[aout]"]
    maps = ["-filter_complex", ";".join(graph), *maps, "-r", rate, "-fps_mode", "cfr", "-t", _sec(total, fps)]
    return input_args, maps


ENCODERS = {
    "h264_nvenc": [
        "-c:v",
        "h264_nvenc",
        "-preset",
        "p5",
        "-tune",
        "hq",
        "-rc",
        "vbr",
        "-cq",
        "19",
        "-b:v",
        "0",
        "-profile:v",
        "high",
    ],
    "libx264": ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high"],
}


class ReelPlugin(Plugin):
    @capability("captions.layout@1")
    def layout(self, ctx: Context, transcript_path: str, style: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.loads(Path(transcript_path).read_text(encoding="utf-8"))
        return {"captions": build_chunks(data.get("words", []), style)}

    @capability("reel.compose@1")
    def compose(
        self,
        ctx: Context,
        *,
        title: str,
        source_path: str,
        media: dict[str, Any],
        in_ms: int,
        out_ms: int | None,
        spec: dict[str, Any],
        graphics: list[dict[str, Any]] | None = None,
        caption_clips: list[dict[str, Any]] | None = None,
        segments: list[list[int]] | None = None,
        markers: list[dict[str, Any]] | None = None,
        camera: list[dict[str, Any]] | None = None,
        fx: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """``camera``: camera moves in reel time (smooth zooms, ADR 0007). ``fx``: transitions at
        cuts and picture effects (whip, zoom, flash, glitch, shake) in reel time. ``markers``: notes for
        the editor in reel time (cuts, hook, unchecked captions), put on the timeline for Resolve.
        ``graphics``: clips from motion.render@1 (full frame, alpha, with start_frame); the clip
        with id "captions" is the caption layer and goes on the top track.
        ``segments``: source ranges (ms) kept by a rough cut, played back to back (default:
        ``in_ms..out_ms``)."""
        out_ms = out_ms if out_ms is not None else int(media["duration_ms"])
        if out_ms <= in_ms:
            raise PluginError("Pusty zakres rolki", code="bad_range")
        fps = Fraction(int(media["fps"]["num"]), int(media["fps"]["den"]))
        out_w = int(spec.get("output", {}).get("width", geometry.OUT_W))
        out_h = int(spec.get("output", {}).get("height", geometry.OUT_H))
        layers = geometry.layers(spec, int(media["width"]), int(media["height"]))
        style = style_with_defaults(spec.get("style"))
        extra: dict[str, Any] = {"layout": spec.get("layout"), "style": style}
        col = spec.get("color") or {}
        if col.get("input") == "slog3":
            # The conversion travels with the reel document: express render and Resolve use this file.
            exposure = float(col.get("exposure") or 0.0)
            lut = color.write_cube(ctx.output_path("slog3_to_rec709.cube"), exposure)
            extra["color"] = {"input": "slog3", "exposure": exposure, "lut": str(lut)}
        if spec.get("audio"):
            extra["audio"] = spec["audio"]
        tl = timeline.build_timeline(
            title=title,
            source=source_path,
            fps=fps,
            in_ms=in_ms,
            out_ms=out_ms,
            layers=layers,
            has_audio=bool(media.get("has_audio")),
            out_w=out_w,
            out_h=out_h,
            extra=extra,
            graphics=[*(graphics or []), *(caption_clips or [])],
            segments=segments,
            cut_zoom=float(spec.get("cut_zoom") or 1.0),
            markers=markers,
            camera=camera,
            fx=fx,
        )
        otio_path = ctx.output_path("reel.otio")
        import opentimelineio as otio

        otio.adapters.write_to_file(tl, str(otio_path))
        frames = sum(n for _, n in timeline.segment_frames(segments or [(in_ms, out_ms)], fps))
        return {"otio_path": str(otio_path), "duration_ms": round(Fraction(frames) / fps * 1000), "layers": layers}

    @capability("reel.render@1")
    def render(
        self, ctx: Context, otio_path: str, file_name: str = "rolka.mp4", encoder: str = "auto"
    ) -> dict[str, Any]:
        plan = timeline.read_plan(otio_path)
        meta = plan["meta"]
        duration = float(Fraction(max(v["frames"] for v in plan["video"])) / plan["fps"])
        lut = None
        lut_src = (meta.get("color") or {}).get("lut")
        if lut_src:
            # Copied next to the run: a bare file name in the graph needs no Windows path escaping.
            shutil.copyfile(lut_src, ctx.output_path("grade.cube"))
            lut = "grade.cube"
        post, loudness = self._audio_post(ctx, plan, duration)
        inputs, maps = build_render_args(plan, lut=lut, audio_post=post)
        out = ctx.output_path(file_name)
        audio = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if plan.get("audio") else []
        order = ["h264_nvenc", "libx264"] if encoder == "auto" else [encoder]
        last_err: PluginError | None = None
        for enc in order:
            try:
                run_ffmpeg(
                    ctx,
                    [*inputs, *maps, *ENCODERS[enc], *audio, "-movflags", "+faststart", str(out)],
                    duration_s=duration,
                    label=f"Render rolki ({enc})",
                    cwd=ctx.work_dir,
                    base=0.1 if loudness else 0.0,
                    span=0.9 if loudness else 1.0,
                )
                return {"path": str(out), "encoder": enc, "loudness": loudness, "graded": bool(lut)}
            except PluginError as exc:
                last_err = exc
                ctx.log(f"Enkoder {enc} nie zadziałał: {exc.details or exc.message}", level="warning")
                ctx.check_cancelled()
        assert last_err is not None
        raise last_err

    def _audio_post(self, ctx: Context, plan: dict[str, Any], duration: float) -> tuple[list[str], dict | None]:
        """Audio filters for the render; with a loudness target, the first pass measures the
        reel's audio. Returns (filters, {"target", "measured"}) or no loudness report."""
        settings = plan["meta"].get("audio") or {}
        post = reel_audio.voice_filters(bool(settings.get("voice")))
        target = settings.get("loudness")
        if not plan.get("audio") or target is None:
            return post, None
        target = float(target)
        lines: list[str] = []
        run_ffmpeg(
            ctx,
            build_measure_args(plan, post, target),
            duration_s=duration,
            label="Pomiar głośności",
            span=0.1,
            on_err_line=lines.append,
        )
        measured = reel_audio.parse_report(lines)
        if measured is None:
            ctx.log("Głośność: brak dźwięku do zmierzenia, bez normalizacji", level="warning")
            return post, None
        ctx.log(f"Głośność: {measured['input_i']:.1f} LUFS → {target:g} LUFS")
        return [*post, *reel_audio.normalize_filters(target, measured)], {"target": target, "measured": measured}
