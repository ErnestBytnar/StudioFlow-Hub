import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import ollama_plugin
import pytest
from studioflow_sdk import PluginError
from studioflow_sdk.testing import RecordingContext, invoke

SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"]}


@pytest.fixture
def server():
    seen: dict = {"status": 200}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(seen["status"])
            self.end_headers()
            if seen["status"] != 200:
                self.wfile.write(b'{"error":"model not found"}')
                return
            for piece in ('{"a"', ": 3}"):
                self.wfile.write((json.dumps({"message": {"content": piece}, "done": False}) + "\n").encode())
            self.wfile.write((json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 50,
                                          "eval_count": 6}) + "\n").encode())  # fmt: skip

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    seen["host"] = f"http://127.0.0.1:{srv.server_port}"
    yield seen
    srv.shutdown()


def _run(tmp_path: Path, host: str, name: str):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"system": "SYS", "user": "USR"}), encoding="utf-8")
    ctx = RecordingContext(tmp_path / name, settings={"host": host})
    return invoke(ollama_plugin.OllamaPlugin(), "llm.structured@1", ctx, prompt_path=str(p), schema=SCHEMA)


def test_streamed_json_schema_request(server, tmp_path, monkeypatch):
    monkeypatch.setattr(ollama_plugin, "resolve_running", lambda: True)
    out = _run(tmp_path, server["host"], "ok")
    assert json.loads(Path(out["result_path"]).read_text(encoding="utf-8")) == {"a": 3}
    assert out["usage"] == {"input_tokens": 50, "output_tokens": 6} and out["device"] == "cpu"
    b = server["body"]
    assert server["path"] == "/api/chat" and b["format"] == SCHEMA and b["stream"] is True
    assert b["options"]["num_gpu"] == 0  # Resolve open: keep the model off the GPU
    assert b["messages"] == [{"role": "system", "content": "SYS"}, {"role": "user", "content": "USR"}]


def test_missing_model_and_not_running(server, tmp_path, monkeypatch):
    monkeypatch.setattr(ollama_plugin, "resolve_running", lambda: False)
    server["status"] = 404
    with pytest.raises(PluginError, match="ollama pull"):
        _run(tmp_path, server["host"], "missing")
    with pytest.raises(PluginError, match="Ollama nie odpowiada"):
        _run(tmp_path, "http://127.0.0.1:9", "down")
