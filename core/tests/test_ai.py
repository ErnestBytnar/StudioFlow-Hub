from pathlib import Path

from studioflow_core.keystore import KeyStore
from studioflow_core.plugins.host import PluginHost
from studioflow_core.plugins.registry import PluginInfo, load_plugin
from studioflow_core.recipes import resolve_refs

ROOT = Path(__file__).resolve().parents[2]


def test_fallback_refs_and_skipped_steps():
    scope = {"params": {"x": 1}, "steps": {"scan": {"transcript_path": "yt.json"}}}
    assert resolve_refs("$steps.transcribe.transcript_path|$steps.scan.transcript_path", scope) == "yt.json"
    scope["steps"]["transcribe"] = {"transcript_path": "asr.json"}
    assert resolve_refs("$steps.transcribe.transcript_path|$steps.scan.transcript_path", scope) == "asr.json"
    assert resolve_refs("$steps.llm.result_path", scope) is None


def test_secrets_only_reach_plugins_that_declare_them(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "developer-own-key")
    keys = KeyStore(memory=True)
    keys.set("anthropic_api_key", "sk-ant-test-123")
    host = PluginHost(venvs_dir=tmp_path, models_dir=tmp_path, tools=dict, uv=lambda: "uv", gpu_extras=False)
    host.secret = keys.get
    claude = load_plugin(ROOT / "plugins" / "llm-claude" / "plugin.toml")
    media = load_plugin(ROOT / "plugins" / "media" / "plugin.toml")
    assert claude.secrets == ("anthropic_api_key",)
    env = host.environment(claude)
    assert env["SF_SECRET_ANTHROPIC_API_KEY"] == "sk-ant-test-123"  # noqa: S105 - fake test key
    assert "ANTHROPIC_API_KEY" not in env
    other = host.environment(media)
    assert not any(k.startswith("SF_SECRET_") or k == "ANTHROPIC_API_KEY" for k in other)
    assert keys.status() == {"anthropic_api_key": True, "gemini_api_key": False, "pexels_api_key": False,
                             "pixabay_api_key": False}  # fmt: skip


def test_keystore_rejects_unknown_names():
    keys = KeyStore(memory=True)
    try:
        keys.set("db_password", "x" * 10)
    except KeyError:
        pass
    else:
        raise AssertionError("unknown secret accepted")
    assert keys.get("db_password") is None


def test_plugin_manifests_declare_llm_capability():
    for name, locality in (("llm-claude", "cloud"), ("llm-gemini", "cloud"), ("llm-ollama", "local")):
        info: PluginInfo = load_plugin(ROOT / "plugins" / name / "plugin.toml")
        prov = next(p for p in info.provides if p.capability == "llm.structured@1")
        assert prov.locality == locality
    gemini = load_plugin(ROOT / "plugins" / "llm-gemini" / "plugin.toml")
    assert {p.capability for p in gemini.provides} == {"llm.structured@1", "llm.video@1"}


def test_failed_gpu_environment_falls_back_to_cpu(tmp_path):
    """A CUDA extra that cannot be installed (e.g. a Linux-only wheel) must not break the call."""
    import sys

    from studioflow_core.plugins.host import CancelToken

    host = PluginHost(venvs_dir=tmp_path, models_dir=tmp_path, tools=dict, uv=lambda: "uv", gpu_extras=True)
    whisper = load_plugin(ROOT / "plugins" / "transcribe-whisper" / "plugin.toml")
    assert whisper.gpu_extras
    answer = 'import sys; sys.stdin.readline(); print(\'{"jsonrpc":"2.0","id":1,"result":{"cpu":true}}\', flush=True)'
    calls: list[bool] = []

    def command(plugin: PluginInfo, *, gpu: bool = True) -> list[str]:
        calls.append(gpu)
        return [sys.executable, "-c", "import sys; sys.exit(2)" if gpu else answer]

    host.command = command  # type: ignore[method-assign]
    logs: list[str] = []
    out = host.invoke(
        whisper, "transcribe@1", inputs={}, settings={}, work_dir=tmp_path / "w",
        on_progress=lambda *_: None, on_log=logs.append, cancel=CancelToken.new(),
    )  # fmt: skip
    assert out == {"cpu": True} and calls == [True, False]
    assert any("bez bibliotek CUDA" in line for line in logs)
