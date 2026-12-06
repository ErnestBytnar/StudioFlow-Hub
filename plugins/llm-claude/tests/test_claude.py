import json
from pathlib import Path
from types import SimpleNamespace

import anthropic
import claude_plugin
import pytest
from studioflow_sdk import PluginError
from studioflow_sdk.testing import RecordingContext, invoke

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["a"], "properties": {"a": {"type": "integer"}}}


class FakeStream:
    def __init__(self, text: str, stop: str = "end_turn") -> None:
        self.text, self.stop = text, stop

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @property
    def text_stream(self):
        yield from (self.text[:3], self.text[3:])

    def get_final_message(self):
        usage = SimpleNamespace(input_tokens=100, output_tokens=20, cache_read_input_tokens=5,
                                cache_creation_input_tokens=None)  # fmt: skip
        return SimpleNamespace(
            stop_reason=self.stop, usage=usage, content=[SimpleNamespace(type="text", text=self.text)]
        )


@pytest.fixture
def prompt(tmp_path: Path) -> Path:
    p = tmp_path / "prompt ł.json"
    p.write_text(json.dumps({"system": "S", "user": "U"}), encoding="utf-8")
    return p


def _fake(monkeypatch, stream: FakeStream, seen: dict):
    class Client:
        def __init__(self, **kw):
            seen["client"] = kw
            self.messages = SimpleNamespace(stream=lambda **kw: seen.setdefault("req", kw) and stream)

    monkeypatch.setattr(claude_plugin.anthropic, "Anthropic", Client)


def test_structured_output_request_and_result(monkeypatch, prompt, tmp_path):
    monkeypatch.setenv("SF_SECRET_ANTHROPIC_API_KEY", "sk-test")
    seen: dict = {}
    _fake(monkeypatch, FakeStream('{"a": 7}'), seen)
    out = invoke(claude_plugin.ClaudePlugin(), "llm.structured@1", RecordingContext(tmp_path / "o"),
                 prompt_path=str(prompt), schema=SCHEMA)  # fmt: skip
    assert json.loads(Path(out["result_path"]).read_text(encoding="utf-8")) == {"a": 7}
    assert out["usage"] == {"input_tokens": 105, "output_tokens": 20} and out["model"] == "claude-opus-5-5"
    req = seen["req"]
    assert req["model"] == "claude-opus-5-5" and req["system"] == "S"
    assert req["output_config"] == {"format": {"type": "json_schema", "schema": SCHEMA}}
    assert seen["client"]["api_key"] == "sk-test"


def test_missing_key_and_refusal(monkeypatch, prompt, tmp_path):
    monkeypatch.delenv("SF_SECRET_ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(PluginError, match="Brak klucza API Anthropic"):
        invoke(claude_plugin.ClaudePlugin(), "llm.structured@1", RecordingContext(tmp_path / "a"),
               prompt_path=str(prompt), schema=SCHEMA)  # fmt: skip
    monkeypatch.setenv("SF_SECRET_ANTHROPIC_API_KEY", "sk-test")
    _fake(monkeypatch, FakeStream("", stop="refusal"), {})
    with pytest.raises(PluginError, match="odmówił"):
        invoke(claude_plugin.ClaudePlugin(), "llm.structured@1", RecordingContext(tmp_path / "b"),
               prompt_path=str(prompt), schema=SCHEMA)  # fmt: skip


def test_error_mapping():
    assert claude_plugin._error(anthropic.APIConnectionError(request=None)).code == "network"  # type: ignore[arg-type]
