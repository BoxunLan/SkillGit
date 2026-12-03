"""Backend contracts."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str


class ModelBackend(Protocol):
    def complete(self, messages: Sequence[ChatMessage], *, role: str) -> str:
        """Return one text completion for a SkillGit role."""


class CallableBackend:
    """Network-free backend for tests and advanced integrations."""

    def __init__(self, function: Callable[[Sequence[ChatMessage], str], str]) -> None:
        self._function = function
        self.calls: list[tuple[tuple[ChatMessage, ...], str]] = []

    def complete(self, messages: Sequence[ChatMessage], *, role: str) -> str:
        frozen = tuple(messages)
        self.calls.append((frozen, role))
        result = self._function(frozen, role)
        if not isinstance(result, str):
            raise TypeError("backend callable must return str")
        return result
