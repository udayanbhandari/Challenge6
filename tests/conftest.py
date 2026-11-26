"""Global pytest configuration, settings isolation, and external mock guards."""

import sys
from collections.abc import Generator
from typing import Any

import pytest

import app.config
from app.config import Settings as AppSettings

# Disable reading .env files globally during test runs
AppSettings.model_config["env_file"] = None

# Windows sandbox Proactor event loop dummy socket compatibility
if sys.platform == "win32":
    import asyncio.proactor_events

    class DummySocket:
        """Mock socket for Windows asyncio Proactor self-pipe in sandbox."""

        def fileno(self) -> int:
            return -1

        def setblocking(self, b: bool) -> None:
            pass

        def close(self) -> None:
            pass

    def dummy_make_self_pipe(self: Any) -> None:
        self._ssock = DummySocket()
        self._csock = DummySocket()
        self._internal_fds += 1

    def dummy_close_self_pipe(self: Any) -> None:
        self._internal_fds -= 1

    def dummy_write_to_self(self: Any) -> None:
        pass

    def dummy_loop_self_reading(self: Any, f: Any = None) -> None:
        pass

    loop_cls: Any = asyncio.proactor_events.BaseProactorEventLoop
    loop_cls._make_self_pipe = dummy_make_self_pipe
    loop_cls._close_self_pipe = dummy_close_self_pipe
    loop_cls._write_to_self = dummy_write_to_self
    loop_cls._loop_self_reading = dummy_loop_self_reading


@pytest.fixture(autouse=True)
def isolate_test_settings_and_mock_external(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[None, None, None]:
    """Ensure every test ignores the real .env, uses empty key, and mocks external APIs."""
    monkeypatch.setenv("GEMINI_API_KEY", "")

    # Clear cached settings so defaults are cleanly reloaded without .env
    app.config.get_settings.cache_clear()

    # Pre-create clean settings instances without .env
    clean_app_settings = AppSettings()
    monkeypatch.setattr(app.config, "get_settings", lambda: clean_app_settings)

    yield
