"""Every language has the same texts as strings.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "simple_pv"
LANGUAGES = sorted(p.stem for p in (INTEGRATION / "translations").glob("*.json"))


def _keys(tree: dict[str, Any], prefix: str = "") -> set[str]:
    """Return all leaf paths of a nested translation dict."""
    keys: set[str] = set()
    for key, value in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        keys |= _keys(value, path) if isinstance(value, dict) else {path}
    return keys


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_english_equals_strings() -> None:
    assert _load(INTEGRATION / "translations" / "en.json") == _load(
        INTEGRATION / "strings.json"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_language_has_all_keys(language: str) -> None:
    source = _keys(_load(INTEGRATION / "strings.json"))
    translated = _keys(_load(INTEGRATION / "translations" / f"{language}.json"))
    assert translated == source


def test_german_exists() -> None:
    assert "de" in LANGUAGES
