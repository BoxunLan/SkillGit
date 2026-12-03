from __future__ import annotations

import unittest

from skillgit.privacy import (
    AuditResult,
    LiteralPrivacyAuditor,
    LiteralSanitizer,
    PrivacyFilter,
)
from skillgit.protocol import Commit, LocalExperience, build_edit
from skillgit.skill import SkillDocument


class AlwaysFail:
    def audit(self, commit: Commit, private_values: tuple[str, ...]) -> AuditResult:
        return AuditResult(passed=False, evidence=("forced failure",))


class RaisingSanitizer:
    def sanitize(self, commit: Commit) -> Commit:
        raise RuntimeError("provider unavailable")


class PrivacyTests(unittest.TestCase):
    def _commit(self) -> Commit:
        document = SkillDocument("## RULE:one\nBody.\n")
        edit = build_edit(
            "replace",
            "one",
            "Private object ORG-ALPHA-9F31 should become reusable guidance.",
            ["Seen in ORG-ALPHA-9F31"],
        )
        return Commit.create(
            parent_hash=document.hash,
            client_id="client-a",
            dataset_hash="slice-hash",
            round_index=0,
            edits=[edit],
            experience=LocalExperience(
                summary="The ORG-ALPHA-9F31 slice repeatedly failed.",
                failure_patterns=("ORG-ALPHA-9F31 appears in a private record",),
            ),
        )

    def test_literal_filter_removes_declared_values_and_passes_audit(self) -> None:
        commit = self._commit()
        sanitized = LiteralSanitizer(("ORG-ALPHA-9F31",)).sanitize(commit)
        self.assertNotIn("ORG-ALPHA-9F31", sanitized.canonical_payload())
        self.assertIn("{PRIVATE_VALUE}", sanitized.edits[0].content)
        self.assertTrue(
            LiteralPrivacyAuditor().audit(sanitized, ("ORG-ALPHA-9F31",)).passed
        )

    def test_audit_fails_closed_on_direct_disclosure(self) -> None:
        result = LiteralPrivacyAuditor().audit(self._commit(), ("ORG-ALPHA-9F31",))
        self.assertFalse(result.passed)
        self.assertTrue(result.evidence)

    def test_filter_never_returns_a_failed_commit(self) -> None:
        outcome = PrivacyFilter(
            LiteralSanitizer(),
            AlwaysFail(),
            max_attempts=2,
        ).apply(self._commit(), ())
        self.assertIsNone(outcome.commit)
        self.assertEqual(outcome.attempts, 2)

    def test_filter_fails_closed_on_stage_exception(self) -> None:
        outcome = PrivacyFilter(
            RaisingSanitizer(),
            LiteralPrivacyAuditor(),
            max_attempts=3,
        ).apply(self._commit(), ())
        self.assertIsNone(outcome.commit)
        self.assertEqual(outcome.attempts, 1)
        self.assertIn("RuntimeError", outcome.reason)

    def test_common_paths_are_replaced(self) -> None:
        document = SkillDocument("## RULE:one\nBody.\n")
        edit = build_edit("replace", "one", r"Open C:\private\client\data.csv next.")
        commit = Commit.create(
            parent_hash=document.hash,
            client_id="client-a",
            dataset_hash="dataset",
            round_index=0,
            edits=[edit],
            experience=LocalExperience(summary="Path failure"),
        )
        sanitized = LiteralSanitizer().sanitize(commit)
        self.assertIn("{PATH}", sanitized.edits[0].content)
        self.assertNotIn("data.csv", sanitized.edits[0].content)


if __name__ == "__main__":
    unittest.main()
