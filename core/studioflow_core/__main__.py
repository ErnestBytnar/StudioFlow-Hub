"""Start the StudioFlow core: ``uv run studioflow`` (opens the UI in the browser)."""

from __future__ import annotations

import argparse
import json
import logging
import socket
import urllib.request
import webbrowser

import uvicorn

from studioflow_core.config import Config


def _running(cfg: Config) -> bool:
    try:
        with urllib.request.urlopen(f"http://{cfg.host}:{cfg.port}/api/health", timeout=2) as r:
            return json.loads(r.read()).get("status") == "ok"
    except OSError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(prog="studioflow")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = Config()
    cfg.ensure_dirs()
    session = cfg.data_dir / "session.json"
    if _running(cfg):
        token = json.loads(session.read_text(encoding="utf-8"))["token"]
        print("StudioFlow Hub już działa – otwieram okno.", flush=True)
        if not args.no_browser:
            webbrowser.open(f"http://{cfg.host}:{cfg.port}/#token={token}")
        return
    with socket.socket() as s:
        if s.connect_ex((cfg.host, cfg.port)) == 0:
            raise SystemExit(f"Port {cfg.port} jest zajęty przez inny program (ustaw SF_PORT).")
    session.write_text(json.dumps({"token": cfg.token, "port": cfg.port}), encoding="utf-8")

    from studioflow_core.api.app import create_app
    from studioflow_core.hub import Hub

    app = create_app(Hub(cfg))
    url = f"http://{cfg.host}:{cfg.port}/#token={cfg.token}"
    print(f"\n  StudioFlow Hub działa: {url}\n  (zamknij to okno, aby wyłączyć)\n", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="warning")


if __name__ == "__main__":
    main()
