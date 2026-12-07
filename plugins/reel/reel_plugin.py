"""Reel capabilities: caption layout, OTIO composition, express render, alpha caption overlay."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import geometry
from captions import build_chunks, style_with_defaults, to_ass
from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk import reel_otio as timeline
from studioflow_sdk.procs import run_ffmpeg


def _sec(frames: int, fps: Fraction) -> str:
    """Frame count -> seconds string for ffmpeg arguments (format boundary)."""
    return f"{float(Fraction(frames) / fps):.6f}"


def build_render_args(plan: dict[str, Any], *, captions_file: str | None) -> tuple[list[str], list[str]]:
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
    tail = f"[{last}]"
    if captions_file:
        tail += f"ass={captions_file},"
    graph.append(f"{tail}format=yuv420p[vout]")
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
        captions: list[dict[str, Any]],
        graphics: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """``graphics``: clips from graphics.render_items@1 (full frame, alpha, with start_frame)."""
        out_ms = out_ms if out_ms is not None else int(media["duration_ms"])
        if out_ms <= in_ms:
            raise PluginError("Pusty zakres rolki", code="bad_range")
        fps = Fraction(int(media["fps"]["num"]), int(media["fps"]["den"]))
        out_w = int(spec.get("output", {}).get("width", geometry.OUT_W))
        out_h = int(spec.get("output", {}).get("height", geometry.OUT_H))
        layers = geometry.layers(spec, int(media["width"]), int(media["height"]))
        style = style_with_defaults(spec.get("style"))
        ass = ctx.output_path("captions.ass")
        ass.write_text(to_ass(captions, style, out_w, out_h), encoding="utf-8")
        tl = timeline.build_timeline(
            title=title,
            source=source_path,
            fps=fps,
            in_ms=in_ms,
            out_ms=out_ms,
            layers=layers,
            has_audio=bool(media.get("has_audio")),
            ass_path=str(ass),
            out_w=out_w,
            out_h=out_h,
            extra={"layout": spec.get("layout"), "style": style},
            graphics=graphics or [],
        )
        otio_path = ctx.output_path("reel.otio")
        import opentimelineio as otio

        otio.adapters.write_to_file(tl, str(otio_path))
        return {"otio_path": str(otio_path), "ass_path": str(ass), "duration_ms": out_ms - in_ms, "layers": layers}

    @capability("reel.render@1")
    def render(
        self, ctx: Context, otio_path: str, file_name: str = "rolka.mp4", encoder: str = "auto"
    ) -> dict[str, Any]:
        plan = timeline.read_plan(otio_path)
        cap = plan.get("captions")
        cwd = Path(cap["path"]).parent if cap else None
        inputs, maps = build_render_args(plan, captions_file=Path(cap["path"]).name if cap else None)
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
                    cwd=cwd,
                )
                return {"path": str(out), "encoder": enc}
            except PluginError as exc:
                last_err = exc
                ctx.log(f"Enkoder {enc} nie zadziałał: {exc.details or exc.message}", level="warning")
                ctx.check_cancelled()
        assert last_err is not None
        raise last_err

    @capability("captions.overlay@1")
    def overlay(self, ctx: Context, otio_path: str) -> dict[str, Any]:
        """Captions as a 1080x1920 ProRes 4444 clip with alpha, for the Resolve timeline."""
        plan = timeline.read_plan(otio_path)
        cap = plan.get("captions")
        if not cap:
            raise PluginError("Rolka nie ma napisów", code="no_captions")
        fps: Fraction = plan["fps"]
        frames = max(v["frames"] for v in plan["video"])
        rate = f"{fps.numerator}/{fps.denominator}"
        out = ctx.output_path("napisy_alpha.mov")
        run_ffmpeg(
            ctx,
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c=black@0.0:s={plan['width']}x{plan['height']}:r={rate}:d={_sec(frames, fps)},format=rgba",
                "-vf",
                f"ass={Path(cap['path']).name}",
                "-frames:v",
                str(frames),
                "-c:v",
                "prores_aw",  # ProRes 4444 with alpha, ~9x faster than prores_ks
                "-profile:v",
                "4",
                "-pix_fmt",
                "yuva444p10le",
                "-vendor",
                "apl0",
                str(out),
            ],
            duration_s=float(Fraction(frames) / fps),
            label="Napisy z kanałem alfa",
            cwd=Path(cap["path"]).parent,
        )
        return {"path": str(out), "frames": frames}
