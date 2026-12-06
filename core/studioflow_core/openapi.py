"""Dump the OpenAPI schema (for generating the UI's TypeScript types): ``python -m studioflow_core.openapi``."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from studioflow_core.api.app import create_app
from studioflow_core.config import Config
from studioflow_core.hub import Hub


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        hub = Hub(Config(data_dir=Path(tmp)))
        schema = create_app(hub).openapi()
        hub.db.engine.dispose()
    out = sys.argv[1] if len(sys.argv) > 1 else None
    text = json.dumps(schema, ensure_ascii=False, indent=1)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
