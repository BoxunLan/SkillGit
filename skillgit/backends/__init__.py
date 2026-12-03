"""Model backends used by real SkillGit experiments."""

from skillgit.backends.base import CallableBackend, ChatMessage, ModelBackend
from skillgit.backends.factory import build_backend
from skillgit.backends.openai_compatible import OpenAICompatibleBackend

__all__ = [
    "CallableBackend",
    "ChatMessage",
    "ModelBackend",
    "OpenAICompatibleBackend",
    "build_backend",
]
