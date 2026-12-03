"""Packaged prompt templates for model-backed protocol roles."""

from __future__ import annotations

import re
from importlib.resources import files


def load_prompt(name: str) -> str:
    if not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("invalid prompt name")
    resource = files("skillgit").joinpath("prompts", f"{name}.md")
    return resource.read_text(encoding="utf-8")


def render_prompt(name: str, **values: str) -> str:
    template = load_prompt(name)

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return values.get(key, match.group(0))

    # Replace only named SkillGit slots. Literal JSON braces and typed privacy
    # placeholders such as {PATH} must survive verbatim.
    return re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", replace, template)
