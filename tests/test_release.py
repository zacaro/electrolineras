"""Release hygiene: a single version source and a changelog that matches it."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _manifest_version() -> str:
    manifest = ROOT / "custom_components" / "ripree" / "manifest.json"
    return json.loads(manifest.read_text(encoding="utf-8"))["version"]


def test_manifest_version_is_semver() -> None:
    assert SEMVER.match(_manifest_version())


def test_changelog_top_entry_matches_manifest() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    versions = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
    assert versions, "CHANGELOG.md has no version entries"
    assert versions[0] == _manifest_version()
