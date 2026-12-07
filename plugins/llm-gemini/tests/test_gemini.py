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


def test_video_by_link_in_parts_and_without_fps(monkeypatch, tmp_path):
    bodies: list = []
    answer = {"moments": [{"start": "0:50:10", "end": "0:50:40", "score": 80, "why": "ok"}]}
    reply = {**RESPONSE, "steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(answer)}]}]}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            bodies.append(body)
            bad = "fps" in json.dumps(body)  # this API revision does not know the frame-rate option
            self.send_response(400 if bad else 200)
            self.end_headers()
            self.wfile.write(json.dumps({"error": "fps"} if bad else reply).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(gemini_plugin, "URL", f"http://127.0.0.1:{srv.server_port}/v1beta/interactions")
    monkeypatch.setenv("SF_SECRET_GEMINI_API_KEY", "g-key")
    p = tmp_path / "v.json"
    p.write_text(json.dumps({"system": "S", "user": "Część: {{segment}}"}), encoding="utf-8")
    url = "https://www.youtube.com/watch?v=abc"
    out = invoke(gemini_plugin.GeminiPlugin(), "llm.video@1", RecordingContext(tmp_path / "v"), video_url=url,
                 prompt_path=str(p), schema=SCHEMA, parts=[[0, 2_700_000], [2_700_000, 5_040_000]])  # fmt: skip
    srv.shutdown()
    ok = [b for b in bodies if "fps" not in json.dumps(b)]
    assert len(ok) == 2 and len(bodies) == 3  # one rejected try with fps, then both parts without it
    text, video = ok[1]["input"]
    assert "Część: od 0:45:00 do 1:24:00" in text["text"] and video["uri"] == url
    assert video["processing"] == {"type": "static", "start_offset": "2700s", "end_offset": "5040s"}
    parts = json.loads(Path(out["result_path"]).read_text(encoding="utf-8"))["parts"]
    assert [x["start_ms"] for x in parts] == [0, 2_700_000] and json.loads(parts[1]["text"]) == answer
    assert out["usage"]["input_tokens"] == 40


def _fake_google(statuses: dict, models: list):
    """Local stand-in for the API: HTTP status per model (missing = 200)."""

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            models.append(body["model"])
            code = statuses.get(body["model"], 200)
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps({"error": "x"} if code != 200 else RESPONSE).encode())

        def log_message(self, *a):
            pass

    return H


def test_busy_and_exhausted_models_fall_down_the_free_chain(monkeypatch, tmp_path):
    models: list = []
    # chosen busy, first fallback out of its daily quota, second one gone -> the last one answers
    statuses = {"gemini-4-hydrogen": 503, "gemini-3.8-flash": 429, "gemini-3.6-flash": 404}
    srv = HTTPServer(("127.0.0.1", 0), _fake_google(statuses, models))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(gemini_plugin, "URL", f"http://127.0.0.1:{srv.server_port}/v1beta/interactions")
    monkeypatch.setattr(gemini_plugin, "RETRY_DELAYS_S", (0,))
    monkeypatch.setenv("SF_SECRET_GEMINI_API_KEY", "g-key")
    out = _run(tmp_path, "chain")
    srv.shutdown()
    assert models == ["gemini-4-hydrogen", "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash",
                      "gemini-3.5-flash-lite"]  # fmt: skip
    assert json.loads(Path(out["result_path"]).read_text(encoding="utf-8")) == {"a": 5}


def test_all_busy_waits_once_then_says_so(monkeypatch, tmp_path):
    models: list = []
    chain = gemini_plugin.model_chain("gemini-4-hydrogen")
    srv = HTTPServer(("127.0.0.1", 0), _fake_google(dict.fromkeys(chain, 503), models))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(gemini_plugin, "URL", f"http://127.0.0.1:{srv.server_port}/v1beta/interactions")
    monkeypatch.setattr(gemini_plugin, "RETRY_DELAYS_S", ())
    monkeypatch.setattr(gemini_plugin, "FINAL_WAIT_S", 0)
    monkeypatch.setenv("SF_SECRET_GEMINI_API_KEY", "g-key")
    with pytest.raises(PluginError) as err:
        _run(tmp_path, "all-busy")
    srv.shutdown()
    assert err.value.code == "overloaded" and models == chain * 2


def test_overloaded_model_is_retried_then_falls_back(monkeypatch, tmp_path):
    models: list = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            models.append(body["model"])
            busy = body["model"] == "gemini-4-hydrogen"
            self.send_response(503 if busy else 200)
            self.end_headers()
            self.wfile.write(json.dumps({"error": "high demand"} if busy else RESPONSE).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(gemini_plugin, "URL", f"http://127.0.0.1:{srv.server_port}/v1beta/interactions")
    monkeypatch.setattr(gemini_plugin, "RETRY_DELAYS_S", (0, 0))
    monkeypatch.setenv("SF_SECRET_GEMINI_API_KEY", "g-key")
    out = _run(tmp_path, "busy")
    srv.shutdown()
    assert models == ["gemini-4-hydrogen"] * 3 + ["gemini-3.8-flash"]
    assert json.loads(Path(out["result_path"]).read_text(encoding="utf-8")) == {"a": 5}
