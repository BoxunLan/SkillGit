"""SkillGit: federated skill evolution through versioned semantic commits."""

from __future__ import annotations

__version__ = "0.1.0"

from skillgit.config import RunConfig, load_config
from skillgit.datasets import Task
from skillgit.protocol import (
    Commit,
    Disposition,
    Edit,
    EditOperation,
    GlobalExperience,
    LocalExperience,
)
from skillgit.skill import SkillDocument

__all__ = [
    "Commit",
    "Disposition",
    "Edit",
    "EditOperation",
    "GlobalExperience",
    "LocalExperience",
    "RunConfig",
    "SkillDocument",
    "Task",
    "__version__",
    "load_config",
]
