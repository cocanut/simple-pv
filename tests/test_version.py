"""One version everywhere (agreed 7 Dec 2026).

The release workflow creates the GitHub release from manifest.json and takes
its notes from CHANGELOG.md, so all three must agree.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def _manifest_version() -> str:
    manifest = ROOT / "custom_components" / "simple_pv" / "manifest.json"
    return json.loads(manifest.read_text(encoding="utf-8"))["version"]  # type: ignore[no-any-return]


def test_pyproject_has_manifest_version() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == _manifest_version()


def test_changelog_starts_with_manifest_version() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    first = re.search(r"^## (\S+)", changelog, re.MULTILINE)
    assert first is not None
    assert first.group(1) == _manifest_version()
