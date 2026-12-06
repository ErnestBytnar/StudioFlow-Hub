"""Plugin worker: ``python -m studioflow_sdk.worker <module>:<Class>``.

Protocol (JSON-RPC 2.0, one JSON object per line, UTF-8):

* host -> worker: ``{"jsonrpc": "2.0", "id": 1, "method": "invoke",
  "params": {"capability", "inputs", "settings", "work_dir", "tools"}}``
  and later optionally ``{"jsonrpc": "2.0", "method": "cancel"}``.
* worker -> host notifications: ``progress`` and ``log``;
  then exactly one response with ``result`` or ``error``.

Anything a plugin prints goes to stderr (the job log); stdout carries only protocol.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import threading
import traceback
from pathlib import Path
from typing import Any

from studioflow_sdk.plugin import Cancelled, Context, Plugin, PluginError

PROTOCOL_VERSION = 1


def main(argv: list[str]) -> int:
    if len(argv) != 2 or ":" not in argv[1]:
        print("usage: python -m studioflow_sdk.worker module:Class", file=sys.stderr)
        return 2

    # Keep the real stdout for the protocol; send stray prints to stderr.
    proto_out = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n")
    sys.stdout = sys.stderr
    lock = threading.Lock()

    def send(obj: dict[str, Any]) -> None:
        with lock:
            proto_out.write(json.dumps(obj, ensure_ascii=False) + "\n")
            proto_out.flush()

    def emit(method: str, params: dict[str, Any]) -> None:
        send({"jsonrpc": "2.0", "method": method, "params": params})

    # Read the host pipe through a private duplicate and point the process's standard input at NUL.
    # On Windows a thread blocked reading the stdin pipe serializes every other operation on that
    # handle, and DLL initialization (numpy/OpenBLAS, CUDA...) touches the standard input handle:
    # importing such a library while the cancel watcher waits would deadlock forever.
    stdin = os.fdopen(os.dup(0), "rb")
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)
    sys.stdin = open(os.devnull, encoding="utf-8")  # lives as long as the process
    first = stdin.readline()
    if not first:
        return 1
    request = json.loads(first.decode("utf-8"))
    req_id = request.get("id")
    cancel = threading.Event()

    def watch_stdin() -> None:
        for raw in stdin:
            try:
                msg = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
            if msg.get("method") == "cancel":
                cancel.set()
        # Host closed the pipe: treat as cancellation.
        cancel.set()

    try:
        module_name, class_name = argv[1].split(":", 1)
        plugin_cls = getattr(importlib.import_module(module_name), class_name)
        threading.Thread(target=watch_stdin, daemon=True).start()
        if not (isinstance(plugin_cls, type) and issubclass(plugin_cls, Plugin)):
            raise TypeError(f"{argv[1]} is not a studioflow_sdk.Plugin")
        params = request.get("params") or {}
        cap = params["capability"]
        method_name = plugin_cls.capabilities().get(cap)
        if method_name is None:
            raise PluginError(f"Wtyczka nie obsługuje możliwości {cap}", code="capability_missing")
        ctx = Context(
            work_dir=Path(params["work_dir"]),
            settings=params.get("settings") or {},
            tools=params.get("tools") or {},
            emit=emit,
            cancel_event=cancel,
        )
        plugin = plugin_cls()
        plugin.warmup(ctx)
        result = getattr(plugin, method_name)(ctx, **(params.get("inputs") or {}))
        send({"jsonrpc": "2.0", "id": req_id, "result": result if result is not None else {}})
        return 0
    except Cancelled:
        send({"jsonrpc": "2.0", "id": req_id, "error": {"code": "cancelled", "message": "Anulowano"}})
        return 3
    except PluginError as exc:
        send({"jsonrpc": "2.0", "id": req_id, "error": {"code": exc.code, "message": exc.message, "data": exc.details}})
        return 1
    except Exception as exc:  # noqa: BLE001 - report every failure to the host
        traceback.print_exc()
        send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": "internal",
                    "message": f"{type(exc).__name__}: {exc}",
                    "data": traceback.format_exc(limit=8),
                },
            }
        )
        return 1


if __name__ == "__main__":
    code = main(sys.argv)
    sys.stderr.flush()
    # Hard exit: the stdin watcher thread may be blocked in a read; a normal interpreter
    # shutdown would then abort with "could not acquire lock for <stdin>".
    os._exit(code)
