"""API keys in the Windows Credential Manager (``keyring``). Never in SQLite, files or logs.

The core only stores keys and hands each plugin the names it declares in its ``plugin.toml``.
The API can tell whether a key is set, but never returns its value.
"""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)

SERVICE = "StudioFlow Hub"
KNOWN: dict[str, str] = {
    "anthropic_api_key": "Anthropic (Claude)",
    "gemini_api_key": "Google Gemini",
    "pexels_api_key": "Pexels (przebitki)",
    "pixabay_api_key": "Pixabay (przebitki)",
}


class KeyStore:
    def __init__(self, memory: bool = False) -> None:
        self._memory: dict[str, str] | None = {} if memory else None

    def get(self, name: str) -> str | None:
        if name not in KNOWN:
            return None
        if self._memory is not None:
            return self._memory.get(name)
        try:
            import keyring

            return keyring.get_password(SERVICE, name)
        except Exception:  # noqa: BLE001 - a broken keyring backend must not crash a job
            log.warning("keyring read failed for %s", name)
            return None

    def set(self, name: str, value: str) -> None:
        if name not in KNOWN:
            raise KeyError(name)
        value = value.strip()
        if not value:
            raise ValueError("Pusty klucz")
        if self._memory is not None:
            self._memory[name] = value
            return
        import keyring

        keyring.set_password(SERVICE, name, value)

    def delete(self, name: str) -> None:
        if name not in KNOWN:
            raise KeyError(name)
        if self._memory is not None:
            self._memory.pop(name, None)
            return
        import keyring
        from keyring.errors import PasswordDeleteError

        try:
            keyring.delete_password(SERVICE, name)
        except PasswordDeleteError:
            pass

    def status(self) -> dict[str, bool]:
        return {name: bool(self.get(name)) for name in KNOWN}
