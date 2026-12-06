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
