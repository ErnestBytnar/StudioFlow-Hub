"""Reel capabilities: caption layout, OTIO composition, express render, alpha caption overlay."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import geometry
from captions import build_chunks, style_with_defaults
from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk import reel_otio as timeline
from studioflow_sdk.procs import run_ffmpeg


def _sec(frames: int, fps: Fraction) -> str:
    """Frame count -> seconds string for ffmpeg arguments (format boundary)."""
    return f"{float(Fraction(frames) / fps):.6f}"


def build_render_args(plan: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (input args, filter/mapping args) for the express render of a plan."""
    fps: Fraction = plan["fps"]
    w, h = plan["width"], plan["height"]
    inputs: list[tuple[str, int, int]] = []
    input_args: list[str] = []

    def input_index(entry: dict[str, Any]) -> int:
        key = (entry["path"], entry["start_frame"], entry["frames"])
        if key not in inputs:
            inputs.append(key)
            input_args.extend(
                ["-ss", _sec(entry["start_frame"], fps), "-t", _sec(entry["frames"], fps), "-i", entry["path"]]
            )
        return inputs.index(key)

    total = max((v["frames"] for v in plan["video"]), default=0)
    rate = f"{fps.numerator}/{fps.denominator}"
    graph = [f"color=c=black:s={w}x{h}:r={rate}:d={_sec(total, fps)}[bg]"]
    last = "bg"
    for i, v in enumerate(plan["video"]):
        idx = input_index(v)
        c, s = v["crop"], v["slot"]
        graph.append(
            f"[{idx}:v]crop={c['w']}:{c['h']}:{c['x']}:{c['y']},scale={s['w']}:{s['h']}:flags=lanczos,setsar=1[l{i}]"
        )
        graph.append(f"[{last}][l{i}]overlay=x={s['x']}:y={s['y']}:eof_action=pass[o{i}]")
        last = f"o{i}"
    for k, g in enumerate(plan.get("graphics", [])):
        inputs.append((g["path"], -1, k))  # keep input numbering shared with input_index()
        input_args.extend(["-i", g["path"]])
        start = _sec(g["record_frame"], fps)
        end = _sec(g["record_frame"] + g["frames"], fps)
        graph.append(f"[{len(inputs) - 1}:v]setpts=PTS-STARTPTS+{start}/TB[g{k}]")
        graph.append(f"[{last}][g{k}]overlay=x=0:y=0:eof_action=pass:enable='between(t,{start},{end})'[go{k}]")
        last = f"go{k}"
    graph.append(f"[{last}]format=yuv420p[vout]")
    maps = ["-filter_complex", ";".join(graph), "-map", "[vout]"]
    if plan.get("audio"):
        maps += ["-map", f"{input_index(plan['audio'])}:a:0"]
    maps += ["-r", rate, "-fps_mode", "cfr", "-t", _sec(total, fps)]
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
    ) -> dict[str, Any]:
        """``graphics``: clips from motion.render@1 (full frame, alpha, with start_frame); the clip
        with id "captions" is the caption layer and goes on the top track."""
        out_ms = out_ms if out_ms is not None else int(media["duration_ms"])
        if out_ms <= in_ms:
            raise PluginError("Pusty zakres rolki", code="bad_range")
        fps = Fraction(int(media["fps"]["num"]), int(media["fps"]["den"]))
        out_w = int(spec.get("output", {}).get("width", geometry.OUT_W))
        out_h = int(spec.get("output", {}).get("height", geometry.OUT_H))
        layers = geometry.layers(spec, int(media["width"]), int(media["height"]))
        style = style_with_defaults(spec.get("style"))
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
            extra={"layout": spec.get("layout"), "style": style},
            graphics=[*(graphics or []), *(caption_clips or [])],
        )
        otio_path = ctx.output_path("reel.otio")
        import opentimelineio as otio

        otio.adapters.write_to_file(tl, str(otio_path))
        return {"otio_path": str(otio_path), "duration_ms": out_ms - in_ms, "layers": layers}

    @capability("reel.render@1")
    def render(
        self, ctx: Context, otio_path: str, file_name: str = "rolka.mp4", encoder: str = "auto"
    ) -> dict[str, Any]:
        plan = timeline.read_plan(otio_path)
        inputs, maps = build_render_args(plan)
        out = ctx.output_path(file_name)
        duration = float(Fraction(max(v["frames"] for v in plan["video"])) / plan["fps"])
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
                )
                return {"path": str(out), "encoder": enc}
            except PluginError as exc:
                last_err = exc
                ctx.log(f"Enkoder {enc} nie zadziałał: {exc.details or exc.message}", level="warning")
                ctx.check_cancelled()
        assert last_err is not None
        raise last_err
