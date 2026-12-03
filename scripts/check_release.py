"""Hermetic repository and package readiness checks."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = [
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "CITATION.cff",
    "pyproject.toml",
    "mkdocs.yml",
    "skillgit/__init__.py",
    "skillgit/py.typed",
    "configs/demo.toml",
    "configs/openai-compatible.toml",
    "tests/test_integration.py",
]

MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def _version_from_pyproject() -> str:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        value = tomllib.load(stream)
    return str(value["project"]["version"])


def _check_versions(errors: list[str]) -> None:
    sys.path.insert(0, str(ROOT))
    from skillgit import __version__

    pyproject_version = _version_from_pyproject()
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    citation_version = re.search(r"^version:\s*([^\s]+)", citation, re.MULTILINE)
    versions = {
        "package": __version__,
        "pyproject": pyproject_version,
        "citation": citation_version.group(1) if citation_version else None,
    }
    if len(set(versions.values())) != 1:
        errors.append(f"version mismatch: {versions}")


def _check_local_markdown_links(errors: list[str]) -> None:
    for source in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        text = source.read_text(encoding="utf-8")
        for target in MARKDOWN_LINK.findall(text):
            target = target.strip().strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                continue
            path_text = target.split("#", 1)[0]
            if not path_text:
                continue
            resolved = (source.parent / path_text).resolve()
            if not resolved.exists():
                errors.append(f"{source.relative_to(ROOT)}: missing link target {target}")


def _check_data(errors: list[str]) -> None:
    from skillgit.datasets import load_and_validate_splits

    try:
        load_and_validate_splits(
            ROOT / "examples/data/train.jsonl",
            ROOT / "examples/data/validation.jsonl",
            ROOT / "examples/data/test.jsonl",
        )
    except Exception as exc:  # noqa: BLE001
        errors.append(f"demo dataset integrity: {exc}")


def main() -> int:
    errors: list[str] = []
    missing = [path for path in REQUIRED if not (ROOT / path).exists()]
    if missing:
        errors.append(f"missing required files: {', '.join(missing)}")
    _check_versions(errors)
    _check_local_markdown_links(errors)
    _check_data(errors)
    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(f"PASS: release checks ({len(REQUIRED)} required files and documentation links)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
