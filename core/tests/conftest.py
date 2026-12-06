import os
from pathlib import Path

import pytest

REAL = Path(os.environ.get("LOCALAPPDATA", "")) / "StudioFlow"


@pytest.fixture(autouse=True)
def _shared_tools_and_venvs(monkeypatch):
    # Reuse downloaded tools and plugin venvs between test runs (speed); data dir stays temporary.
    monkeypatch.setenv("SF_TOOLS_DIR", str(REAL / "tools"))
    monkeypatch.setenv("SF_VENVS_DIR", str(REAL / "venvs-test"))
    monkeypatch.setenv("SF_NO_GPU_EXTRAS", "1")
