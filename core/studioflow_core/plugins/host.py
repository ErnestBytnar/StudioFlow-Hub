"""Run a plugin capability in its isolated uv venv and speak JSON-RPC over stdio."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from studioflow_core.plugins.registry import PluginInfo

log = logging.getLogger(__name__)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class PluginCallError(Exception):
    def __init__(self, code: str, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


@dataclass
class CancelToken:
    event: threading.Event

    @classmethod
    def new(cls) -> CancelToken:
        return cls(threading.Event())

    @property
    def cancelled(self) -> bool:
        return self.event.is_set()

    def cancel(self) -> None:
        self.event.set()


def find_uv(tools_dir: Path) -> str:
    local = tools_dir / "uv" / "uv.exe"
    if local.exists():
        return str(local)
    found = shutil.which("uv")
    if found:
        return found
    home = Path.home() / ".local" / "bin" / "uv.exe"
    if home.exists():
        return str(home)
    raise FileNotFoundError("uv not found")


def kill_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW, check=False
        )
    else:
        proc.kill()


class PluginHost:
    def __init__(
        self,
        *,
        venvs_dir: Path,
        models_dir: Path,
        tools: Callable[[], dict[str, str]],
        uv: Callable[[], str],
        gpu_extras: bool,
    ) -> None:
        self.venvs_dir = venvs_dir
        self.models_dir = models_dir
        self._tools = tools
        self._uv = uv
        self.gpu_extras = gpu_extras
        self.secret: Callable[[str], str | None] = lambda _name: None  # set by the Hub (keyring)

    def command(self, plugin: PluginInfo, *, gpu: bool = True) -> list[str]:
        cmd = [self._uv(), "run", "--project", str(plugin.dir), "--python", plugin.python, "--quiet", "--no-dev"]
        if self.gpu_extras and gpu:
            for extra in plugin.gpu_extras:
                cmd += ["--extra", extra]
        cmd += ["python", "-m", "studioflow_sdk.worker", plugin.entry]
        return cmd

    def environment(self, plugin: PluginInfo) -> dict[str, str]:
        env = dict(os.environ)
        env["UV_PROJECT_ENVIRONMENT"] = str(self.venvs_dir / plugin.id)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(plugin.dir)  # plugin modules (entry, helper child processes)
        env["HF_HOME"] = str(self.models_dir / "huggingface")
        env["SF_MODELS_DIR"] = str(self.models_dir)  # downloaded model files, shared by plugins
        env.pop("VIRTUAL_ENV", None)
        tool_dirs = {str(Path(p).parent) for p in self._tools().values()}
        env["PATH"] = os.pathsep.join([*sorted(tool_dirs), env.get("PATH", "")])
        # Plugins get only the secrets they declare in plugin.toml, never anything else from the
        # environment (API keys of other tools, a developer's own ANTHROPIC_API_KEY...).
        for key in list(env):
            if key.startswith(("ANTHROPIC_", "OPENAI_", "GEMINI_", "GOOGLE_API", "SF_SECRET_")):
                env.pop(key)
        for name in plugin.secrets:
            value = self.secret(name)
            if value:
                env[f"SF_SECRET_{name.upper()}"] = value
        return env

    def invoke(
        self,
        plugin: PluginInfo,
        capability: str,
        *,
        inputs: dict[str, Any],
        settings: dict[str, Any],
        work_dir: Path,
        on_progress: Callable[[float, str], None],
        on_log: Callable[[str], None],
        cancel: CancelToken,
        timeout_s: float | None = None,
        gpu: bool = True,
    ) -> dict[str, Any]:
        """``gpu``: install the plugin's GPU extras (CUDA libraries). When their install fails
        (the worker never starts), the call is repeated once without them, on the CPU."""
        work_dir.mkdir(parents=True, exist_ok=True)
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "invoke",
            "params": {
                "capability": capability,
                "inputs": inputs,
                "settings": settings,
                "work_dir": str(work_dir),
                "tools": self._tools(),
            },
        }
        proc = subprocess.Popen(
            self.command(plugin, gpu=gpu),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(work_dir),
            env=self.environment(plugin),
            creationflags=_NO_WINDOW,
        )
        assert proc.stdin and proc.stdout and proc.stderr
        proc.stdin.write((json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8"))
        proc.stdin.flush()

        def pump_stderr() -> None:
            assert proc.stderr
            for raw in proc.stderr:
                on_log(raw.decode("utf-8", "replace").rstrip())

        err_thread = threading.Thread(target=pump_stderr, daemon=True)
        err_thread.start()

        def watchdog() -> None:
            waited = 0.0
            while proc.poll() is None:
                if cancel.event.wait(0.25):
                    try:
                        assert proc.stdin
                        proc.stdin.write(b'{"jsonrpc":"2.0","method":"cancel"}\n')
                        proc.stdin.flush()
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        kill_tree(proc)
                    return
                waited += 0.25
                if timeout_s and waited > timeout_s:
                    on_log(f"Przekroczono limit czasu ({timeout_s:.0f} s) – przerywam")
                    kill_tree(proc)
                    return

        threading.Thread(target=watchdog, daemon=True).start()

        response: dict[str, Any] | None = None
        heard = False  # any message from the worker: its environment was installed and it started
        for raw in proc.stdout:
            try:
                msg = json.loads(raw.decode("utf-8"))
            except ValueError:
                on_log(raw.decode("utf-8", "replace").rstrip())
                continue
            heard = True
            method = msg.get("method")
            if method == "progress":
                p = msg.get("params", {})
                on_progress(float(p.get("fraction", 0.0)), str(p.get("message", "")))
            elif method == "log":
                on_log(str(msg.get("params", {}).get("message", "")))
            elif "id" in msg:
                response = msg
        proc.wait()
        err_thread.join(timeout=5)
        try:
            proc.stdin.close()
        except OSError:
            pass

        if cancel.cancelled:
            raise PluginCallError("cancelled", "Anulowano")
        if response is None and not heard and gpu and self.gpu_extras and plugin.gpu_extras:
            on_log(
                f"Środowisko GPU wtyczki {plugin.id} nie zainstalowało się (kod {proc.returncode}) – "
                "uruchamiam ją bez bibliotek CUDA, na procesorze"
            )
            return self.invoke(
                plugin, capability, inputs=inputs, settings=settings, work_dir=work_dir, on_progress=on_progress,
                on_log=on_log, cancel=cancel, timeout_s=timeout_s, gpu=False,
            )  # fmt: skip
        if response is None:
            raise PluginCallError(
                "crashed", f"Wtyczka {plugin.id} zakończyła się bez odpowiedzi (kod {proc.returncode})"
            )
        if "error" in response:
            err = response["error"]
            raise PluginCallError(str(err.get("code", "error")), str(err.get("message", "Błąd")), err.get("data"))
        result = response.get("result")
        return result if isinstance(result, dict) else {"value": result}
