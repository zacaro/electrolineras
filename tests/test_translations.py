"""Translation files must stay in sync with strings.json."""

import json
from pathlib import Path

import pytest

COMPONENT = Path(__file__).parent.parent / "custom_components" / "ripree"


def _keys(data: dict, prefix: str = "") -> set[str]:
    keys = set()
    for key, value in data.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict):
            keys |= _keys(value, f"{path}.")
        else:
            keys.add(path)
    return keys


@pytest.mark.parametrize("language", ["en", "es", "pt"])
def test_translation_matches_strings(language: str) -> None:
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    translation = json.loads(
        (COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8")
    )
    assert _keys(translation) == _keys(strings)
