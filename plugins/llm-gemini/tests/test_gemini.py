import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import gemini_plugin
import pytest
from studioflow_sdk import PluginError
from studioflow_sdk.testing import RecordingContext, invoke

SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"]}
RESPONSE = {
    "id": "v1_x", "status": "completed", "object": "interaction", "model": "gemini-4-hydrogen",
    "usage": {"total_tokens": 30, "total_input_tokens": 20, "total_output_tokens": 10},
    "steps": [{"type": "thought", "signature": "abc"},
              {"type": "model_output",
               "content": [{"type": "text", "text": '{"a": '}, {"type": "text", "text": "5}"}]}],
}  # fmt: skip


@pytest.fixture
def server(monkeypatch):
    seen: dict = {"status": 200}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["headers"] = dict(self.headers)
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(seen["status"])
            self.end_headers()
            self.wfile.write(json.dumps(RESPONSE if seen["status"] == 200 else {"error": "x"}).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(gemini_plugin, "URL", f"http://127.0.0.1:{srv.server_port}/v1beta/interactions")
    monkeypatch.setenv("SF_SECRET_GEMINI_API_KEY", "g-key")
    yield seen
    srv.shutdown()


def _run(tmp_path: Path, name: str):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"system": "SYS", "user": "USR"}), encoding="utf-8")
    return invoke(gemini_plugin.GeminiPlugin(), "llm.structured@1", RecordingContext(tmp_path / name),
                  prompt_path=str(p), schema=SCHEMA)  # fmt: skip


def test_interactions_request_and_parsing(server, tmp_path):
    out = _run(tmp_path, "ok")
    assert json.loads(Path(out["result_path"]).read_text(encoding="utf-8")) == {"a": 5}
    assert out["usage"] == {"input_tokens": 20, "output_tokens": 10} and out["provider"] == "gemini"
    h = {k.lower(): v for k, v in server["headers"].items()}
    assert h["x-goog-api-key"] == "g-key" and h["api-revision"] == gemini_plugin.API_REVISION
    b = server["body"]
    assert b["model"] == "gemini-4-hydrogen" and b["input"] == "SYS\n\nUSR"
    assert b["response_format"] == {"type": "text", "mime_type": "application/json", "schema": SCHEMA}


def test_free_limit_message(server, tmp_path):
    server["status"] = 429
    with pytest.raises(PluginError, match="darmowy limit"):
        _run(tmp_path, "limit")
