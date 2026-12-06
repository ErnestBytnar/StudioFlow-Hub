"""User settings stored in SQLite."""

from __future__ import annotations

from studioflow_core.db.models import Setting
from studioflow_core.db.session import Database
from studioflow_core.schemas import AppSettings

KEY = "app"


class SettingsService:
    def __init__(self, db: Database, default_workspace: str) -> None:
        self.db = db
        self.default_workspace = default_workspace

    def get(self) -> AppSettings:
        with self.db.session() as s:
            row = s.get(Setting, KEY)
            data = dict(row.value) if row else {}
        data.setdefault("workspace", self.default_workspace)
        return AppSettings.model_validate(data)

    def put(self, settings: AppSettings) -> AppSettings:
        with self.db.session() as s:
            row = s.get(Setting, KEY)
            if row:
                row.value = settings.model_dump()
            else:
                s.add(Setting(key=KEY, value=settings.model_dump()))
        return settings

    def asr(self) -> dict[str, object]:
        st = self.get()
        return {"model": st.asr_model, "device": st.asr_device, "threads": st.asr_threads}
