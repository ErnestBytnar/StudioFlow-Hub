import json

from studioflow_sdk import Plugin, capability

WORDS = ["Bitcoin", "dzisiaj", "wybił", "w", "górę", "patrzcie", "na", "wykres"]


class FakeTranscribe(Plugin):
    @capability("transcribe@1")
    def transcribe(self, ctx, path, in_ms=0, out_ms=None, language="pl", glossary=""):
        words = [{"text": w, "start_ms": i * 300, "end_ms": i * 300 + 280, "p": 1.0} for i, w in enumerate(WORDS)]
        out = ctx.output_path("transcript.json")
        out.write_text(json.dumps({"schema": "Transcript@1", "language": language, "words": words}), "utf-8")
        ctx.progress(1.0, "ok")
        return {
            "transcript_path": str(out),
            "language": language,
            "device": "cpu",
            "model": "fake",
            "words": len(words),
        }

    @capability("graphics.suggest@2")
    def suggest(
        self,
        ctx,
        transcript_path,
        shift_ms=0,
        length_ms=None,
        layout=None,
        stamps=True,
        as_of="",
        camera=True,
        recipe=None,
        seed="",
        temperature=0.0,
        recent=None,
        ranges=None,
        max_still_ms=3000,
        recorded_on="",
        seams=None,
    ):
        """Echoes what the core sent: one graphic and one camera move (in the range when filling)."""
        recipe = recipe or {}
        reroll = int(seed.rsplit(":", 1)[-1] or 0)
        at = ranges[0][0] + 100 if ranges else 500
        item = {
            "template": "big_number",
            "params": {"value": "+40%", "label": ""},
            "start_ms": at,
            "end_ms": at + 900,
            "x": 0.5,
            "y": 0.6,
            "w": 0.5,
            "rotation": 0,
            "anim_in": ["zoom_blur", "pop", "drop"][reroll % 3],
            "anim_out": "pop",
            "idle": "pulse",
            "note": f"T={temperature:.2f} recent={len(recent or [])}",
            "at_ms": at,
        }
        move = {
            "start_ms": at,
            "end_ms": at + 800,
            "zoom": 1.2,
            "ease_in_ms": 200,
            "ease_out_ms": 300,
            "target": "speaker",
            "note": "Zbliżenie",
        }
        items = [item]
        if recipe.get("id") == "analiza-techniczna" and not ranges:
            # Technical talk: candles of the spoken minute, fetched by the core (sf.market).
            items.append({**item, "template": "chart_ta", "start_ms": 1500, "end_ms": 3800, "at_ms": 1500,
                          "params": {"levels": "82000 WSPARCIE", "indicator": "rsi"}, "note": "„RSI”",
                          "market": {"symbol": "btc", "coin_id": "bitcoin", "name": "Bitcoin", "interval": "1h",
                                     "at_ms": 1500}})  # fmt: skip
        if recipe.get("id") == "explainer" and not ranges:
            # A spoken topic: b-roll proposal waiting for a clip picked by the editor.
            items.append({**item, "template": "video_card", "start_ms": 2000, "end_ms": 3500, "at_ms": 2000,
                          "params": {"query": "stock market trading screen", "label": ""},
                          "note": "„giełda” – przebitka", "broll": "stock market trading screen"})  # fmt: skip
        return {
            "items": items,
            "logos": {},
            "camera": [move] if camera else [],
            # A transition at the first cut (echo of the seams the core sent).
            "fx": [
                {
                    "kind": "whip",
                    "start_ms": s - 200,
                    "end_ms": s + 240,
                    "lead_ms": 200,
                    "strength": 1.0,
                    "direction": "left",
                    "note": "Przejście whip na cięciu",
                }
                for s in (seams or [])[:1]
            ],
            "fingerprint": {"recipe": recipe.get("id", ""), "anim_in": {"big_number": item["anim_in"]}},
        }
