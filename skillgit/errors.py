"""Public exception hierarchy for SkillGit."""

from __future__ import annotations


class SkillGitError(Exception):
    """Base class for expected SkillGit failures."""


class ConfigurationError(SkillGitError):
    """The run configuration is invalid or unavailable."""


class ProtocolError(SkillGitError):
    """A protocol record or state transition is invalid."""


class WorkspaceError(SkillGitError):
    """A run directory or artifact is unsafe or inconsistent."""


class PrivacyError(SkillGitError):
    """A commit failed the privacy filter."""


class ModelError(SkillGitError):
    """A model backend returned an invalid or failed response."""


class StateError(SkillGitError):
    """A checkpoint is corrupt or incompatible with the active run."""
