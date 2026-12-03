"""Local sanitization and privacy auditing for outgoing commits."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from skillgit.protocol import Commit, Edit, LocalExperience
from skillgit.utils import canonical_json, normalize_text


@dataclass(frozen=True, slots=True)
class AuditResult:
    passed: bool
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.passed and self.evidence:
            raise ValueError("a passing audit cannot include disclosure evidence")


@dataclass(frozen=True, slots=True)
class PrivacyOutcome:
    commit: Commit | None
    attempts: int
    reason: str


class Sanitizer(Protocol):
    def sanitize(self, commit: Commit) -> Commit:
        """Return a same-structured commit with sensitive literals removed."""


class PrivacyAuditor(Protocol):
    def audit(self, commit: Commit, private_values: tuple[str, ...]) -> AuditResult:
        """Return a fail-closed semantic privacy verdict."""


class LiteralSanitizer:
    """Replace declared private literals and common sensitive path forms.

    This is a deterministic baseline and is useful for testing and deployments
    whose private-value set is explicit. It is not a semantic sanitizer.
    """

    _EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
    _WINDOWS_PATH = re.compile(r"\b[A-Z]:\\(?:[^\\\s]+\\)+[^\\\s]+")
    _POSIX_HOME_PATH = re.compile(r"(?<!\w)/(?:home|Users)/[^\s]+")

    def __init__(self, private_values: tuple[str, ...] = ()) -> None:
        self.private_values = tuple(
            sorted((value for value in private_values if value.strip()), key=len, reverse=True)
        )

    def sanitize(self, commit: Commit) -> Commit:
        def rewrite(value: str) -> str:
            result = value
            for private in self.private_values:
                result = re.sub(re.escape(private), "{PRIVATE_VALUE}", result, flags=re.IGNORECASE)
            result = self._EMAIL.sub("{EMAIL}", result)
            result = self._WINDOWS_PATH.sub("{PATH}", result)
            result = self._POSIX_HOME_PATH.sub("{PATH}", result)
            return result

        edits = tuple(
            Edit(
                edit_id=edit.edit_id,
                operation=edit.operation,
                target=edit.target,
                content=rewrite(edit.content),
                evidence=tuple(rewrite(item) for item in edit.evidence),
            )
            for edit in commit.edits
        )
        experience = LocalExperience(
            summary=rewrite(commit.experience.summary),
            failure_patterns=tuple(
                rewrite(item) for item in commit.experience.failure_patterns
            ),
            expected_effect=rewrite(commit.experience.expected_effect),
        )
        return Commit.create(
            parent_hash=commit.parent_hash,
            client_id=commit.client_id,
            dataset_hash=commit.dataset_hash,
            round_index=commit.round_index,
            edits=edits,
            experience=experience,
        )


class LiteralPrivacyAuditor:
    """Fail closed on direct occurrence of any declared private value.

    It does not detect arbitrary paraphrase and must not be represented as a
    formal privacy guarantee.
    """

    def audit(self, commit: Commit, private_values: tuple[str, ...]) -> AuditResult:
        payload = normalize_text(commit.canonical_payload()).casefold()
        evidence = [
            f"direct literal match for private value at index {index}"
            for index, value in enumerate(private_values, start=1)
            if normalize_text(value).casefold() and normalize_text(value).casefold() in payload
        ]
        return AuditResult(passed=not evidence, evidence=tuple(evidence))


class ModelSanitizer(Protocol):
    """Marker protocol for a model-backed sanitizer."""


class ModelPrivacyAuditor(Protocol):
    """Marker protocol for a model-backed semantic auditor."""


class PrivacyFilter:
    """Apply sanitization and audit retries without transmitting failed commits."""

    def __init__(
        self,
        sanitizer: Sanitizer,
        auditor: PrivacyAuditor,
        *,
        max_attempts: int = 2,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.sanitizer = sanitizer
        self.auditor = auditor
        self.max_attempts = max_attempts

    def apply(self, commit: Commit, private_values: tuple[str, ...]) -> PrivacyOutcome:
        current = commit
        last_reason = "privacy audit did not run"
        for attempt in range(1, self.max_attempts + 1):
            try:
                current = self.sanitizer.sanitize(current)
                result = self.auditor.audit(current, private_values)
            except Exception as exc:  # noqa: BLE001 - privacy must fail closed
                return PrivacyOutcome(
                    commit=None,
                    attempts=attempt,
                    reason=f"privacy stage error: {type(exc).__name__}",
                )
            if result.passed:
                current.verify()
                return PrivacyOutcome(commit=current, attempts=attempt, reason="passed")
            last_reason = "; ".join(result.evidence) or "semantic privacy audit failed"
        return PrivacyOutcome(commit=None, attempts=self.max_attempts, reason=last_reason)


def payload_byte_size(commit: Commit) -> int:
    return len(canonical_json(commit.transmission_dict()).encode("utf-8"))
