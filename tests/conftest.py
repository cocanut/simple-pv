"""Shared fixtures for the Simple PV tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    recorder_mock: Any, enable_custom_integrations: None
) -> None:
    """Load the integration from custom_components, with a test recorder."""


@pytest.fixture(autouse=True)
def archive_in_tmp(tmp_path: Path) -> Any:
    """Each test gets its own learning archive file."""
    path = tmp_path / ".storage" / "simple_pv" / "archive.db"
    with patch("custom_components.simple_pv.archive.archive_path", return_value=path):
        yield path
