"""StudioFlow Hub plugin SDK.

A plugin is a class deriving from :class:`Plugin` whose methods are marked with
:func:`capability`. The core never imports plugin code: it starts the plugin in its
own venv (``python -m studioflow_sdk.worker <module>:<Class>``) and talks JSON-RPC
over stdio. Only file paths cross the pipe, never binary data.
"""

from studioflow_sdk.plugin import Context, Plugin, PluginError, capability

SDK_VERSION = "1.0.0"

__all__ = ["SDK_VERSION", "Context", "Plugin", "PluginError", "capability"]
