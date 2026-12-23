"""Shared test fixtures."""

import importlib.util
import logging
import os
import sys
from types import ModuleType

import pytest

# Prevent Kivy from intercepting pytest CLI flags if any test imports it.
os.environ.setdefault("KIVY_NO_ARGS", "1")


def _install_kivy_stub() -> None:
    """Provide the slice of Kivy the non-UI modules import at module level.

    Only used when Kivy is not installed. Checking sys.modules instead of the
    import system meant this always shadowed the real package, because conftest
    is imported before anything pulls Kivy in.
    """
    kivy_mock = ModuleType("kivy")
    kivy_mock.__path__ = []  # mark as a package so submodules can be imported

    utils_mock = ModuleType("kivy.utils")
    utils_mock.platform = "linux"

    logger_mock = ModuleType("kivy.logger")
    logger_mock.Logger = logging.getLogger("kivy")

    kivy_mock.utils = utils_mock
    kivy_mock.logger = logger_mock

    sys.modules["kivy"] = kivy_mock
    sys.modules["kivy.utils"] = utils_mock
    sys.modules["kivy.logger"] = logger_mock


if importlib.util.find_spec("kivy") is None:
    _install_kivy_stub()


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Point the database at a temporary directory without creating it."""
    from apno.utils import database

    monkeypatch.setattr(database, "get_data_dir", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def tmp_db(data_dir):
    """Create a temporary, initialised database for testing."""
    from apno.utils import database

    database.init_db()
    yield data_dir / "apno.db"
