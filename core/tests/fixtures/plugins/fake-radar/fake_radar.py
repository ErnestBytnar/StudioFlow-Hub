import json
import re
import subprocess
from pathlib import Path

from studioflow_sdk import Plugin, PluginError, capability


class FakeRadar(Plugin):
    @capability("transcribe@1")
    def transcribe(self, ctx, path, in_ms=0, out_ms=None, language="pl", glossary="", ranges=None):
        """One 4-second sentence after another over the whole (requested part of the) file."""
        if out_ms is None:
            out = subprocess.run(
                [ctx.tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                check=True,
            ).stdout
            out_ms = round(float(out.strip()) * 1000)
        words, t, n = [], 0, 0
        while t + 3500 <= out_ms - in_ms:
            for k, w in enumerate(["Zdanie", f"numer{n}", "o", "bitcoinie."]):
                words.append({"text": w, "start_ms": t + k * 800, "end_ms": t + k * 800 + 700, "p": 1.0})
            t, n = t + 4000, n + 1
        if ranges:
            words = [w for w in words if any(a <= w["start_ms"] and w["end_ms"] <= b for a, b in ranges)]
        dest = ctx.output_path("transcript.json")
        data = {"schema": "Transcript@1", "language": language, "words": words, "ranges": ranges}
        dest.write_text(json.dumps(data), "utf-8")
        return {"transcript_path": str(dest), "language": language, "device": "cpu", "model": "fake",
                "words": len(words)}  # fmt: skip

    @capability("llm.structured@1")
    def structured(self, ctx, prompt_path, schema, max_output_tokens=32000, task="", nonce=None):
        prompt = json.loads(Path(prompt_path).read_text(encoding="utf-8"))
        ids = [int(i) for i in re.findall(r"^s(\d+) \[", prompt["user"], flags=re.M)]
        if task == "test":
            answer = {"ok": True, "jezyk": "pl"}
        elif task == "assist":  # the reel assistant: ops anchored on the numbered words it was given
            found = re.search(r"\[(\d+)\]wykres", prompt["user"])
            word = int(found.group(1)) if found else 0
            answer = {"summary": "Liczba na wykresie i zbliżenie", "ops": [
                {"op": "add_graphic", "template": "big_number", "word": word,
                 "params": [{"key": "value", "value": "+40%"}, {"key": "label", "value": "BTC"}]},
                {"op": "camera", "kind": "punch", "phrase": "bitcoin", "zoom": 1.25},
                {"op": "add_graphic", "template": "hologram", "ms": 100},
            ]}  # fmt: skip
        else:
            answer = {"moments": [{"start_id": ids[2], "end_id": ids[3], "score": 95, "title": "Najlepszy moment",
                                   "hook": "Patrz na to", "reason": "mocna teza"}]}  # fmt: skip
        dest = ctx.output_path("result.json")
        dest.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        model = ctx.settings.get("model", "fake")
        return {"result_path": str(dest), "provider": "claude", "model": model,
                "usage": {"input_tokens": 100_000, "output_tokens": 10_000}}  # fmt: skip

    @capability("market.ohlc@1")
    def ohlc(self, ctx, symbol, end, coin_id="", name="", interval="1h", count=72):
        candles = [[1765000000000 + i * 3600000, 100 + i, 102 + i, 99 + i, 101 + i, 5.0] for i in range(count)]
        data = ctx.output_path("ohlc.json")
        data.write_text(
            json.dumps(
                {
                    "symbol": symbol.upper(),
                    "interval": interval,
                    "source": "binance",
                    "candles": candles,
                    "ath": {"price": 200, "t_ms": 0},
                }
            ),
            encoding="utf-8",
        )
        png = ctx.output_path("preview.png")
        png.write_bytes(
            bytes.fromhex(
                "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
            )
        )
        return {
            "files": {"main": str(png), "thumb": str(png), "data": str(data)},
            "width": 1,
            "height": 1,
            "source": "binance",
            "quote": "USDT",
            "first_ms": candles[0][0],
            "last_ms": candles[-1][0],
            "candles": count,
            "ath": {"price": 200, "t_ms": 0},
        }

    @capability("llm.video@1")
    def video(self, ctx, video_url, prompt_path, schema, parts=None, fps=0.5, nonce=None):
        if "private" in video_url:
            raise PluginError("Film prywatny – Gemini go nie obejrzy", code="api_error")
        dest = ctx.output_path("result.json")
        answer = {"moments": [{"start": "0:00:10", "end": "0:00:30", "score": 90, "why": "widać wykres"}]}
        dest.write_text(json.dumps({"parts": [{"start_ms": 0, "end_ms": None, "text": json.dumps(answer)}]}), "utf-8")
        return {"result_path": str(dest), "provider": "gemini", "model": "fake", "usage": {}}
