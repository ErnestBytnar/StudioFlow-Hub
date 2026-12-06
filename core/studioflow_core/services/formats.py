"""Client formats CRUD."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from studioflow_core.db.models import Format
from studioflow_core.db.session import Database
from studioflow_core.schemas import FormatIn, FormatOut, ReelSpec
from studioflow_core.services.reels import NotFoundError


def format_to_out(f: Format) -> FormatOut:
    return FormatOut(
        id=f.id,
        client=f.client,
        name=f.name,
        spec=ReelSpec.model_validate(f.spec or {}),
        updated_at=f.updated_at.isoformat() if f.updated_at else None,
    )


class FormatService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self) -> list[FormatOut]:
        with self.db.session() as s:
            return [format_to_out(f) for f in s.scalars(select(Format).order_by(Format.client, Format.name))]

    def create(self, data: FormatIn) -> FormatOut:
        with self.db.session() as s:
            f = Format(
                id=str(uuid.uuid4()),
                client=data.client.strip(),
                name=data.name.strip(),
                spec=data.spec.model_dump(mode="json"),
            )
            s.add(f)
            s.flush()
            return format_to_out(f)

    def update(self, format_id: str, data: FormatIn) -> FormatOut:
        with self.db.session() as s:
            f = s.get(Format, format_id)
            if f is None:
                raise NotFoundError(format_id)
            f.client, f.name, f.spec = data.client.strip(), data.name.strip(), data.spec.model_dump(mode="json")
            s.flush()
            return format_to_out(f)

    def delete(self, format_id: str) -> None:
        with self.db.session() as s:
            f = s.get(Format, format_id)
            if f is None:
                raise NotFoundError(format_id)
            s.delete(f)
