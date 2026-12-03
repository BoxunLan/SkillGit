from __future__ import annotations

import unittest

from skillgit.merge import DispositionMerger
from skillgit.protocol import Commit, Disposition, LocalExperience, build_edit
from skillgit.skill import SkillDocument


class MergeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = SkillDocument(
            "# Skill\n\n## RULE:one\nFirst.\n\n## RULE:two\nSecond.\n"
        )

    def _commit(self, client: str, operation: str, target: str, content: str) -> Commit:
        return Commit.create(
            parent_hash=self.document.hash,
            client_id=client,
            dataset_hash=f"{client}-data",
            round_index=0,
            edits=[build_edit(operation, target, content, ["evidence"])],
            experience=LocalExperience(summary=f"{client} summary"),
        )

    def test_identical_edits_are_deduplicated_independent_of_order(self) -> None:
        first = self._commit("client-a", "append", "three", "Third.")
        second = self._commit("client-b", "append", "three", "Third.")
        merger = DispositionMerger()
        left = merger.merge(self.document, [first, second])
        right = merger.merge(self.document, [second, first])
        self.assertEqual(left.document, right.document)
        self.assertEqual(
            sorted(record.disposition.value for record in left.dispositions),
            ["deduplicate", "keep"],
        )

    def test_conflicting_replacements_do_not_silently_overwrite(self) -> None:
        first = self._commit("client-a", "replace", "one", "Version A.")
        second = self._commit("client-b", "replace", "one", "Version B.")
        application = DispositionMerger().merge(self.document, [first, second])
        values = sorted(record.disposition.value for record in application.dispositions)
        self.assertEqual(values, ["keep", "reject"])
        self.assertTrue(
            "Version A." in application.document or "Version B." in application.document
        )

    def test_invalid_edit_is_recorded_and_does_not_change_document(self) -> None:
        commit = self._commit("client-a", "replace", "missing", "No target.")
        application = DispositionMerger().merge(self.document, [commit])
        self.assertEqual(application.document, self.document.text)
        self.assertEqual(application.dispositions[0].disposition, Disposition.REJECT)

    def test_kept_text_is_exact_client_text(self) -> None:
        commit = self._commit("client-a", "replace", "one", "  Preserve this exact body.  ")
        application = DispositionMerger().merge(self.document, [commit])
        self.assertIn("Preserve this exact body.", SkillDocument(application.document).rule_map()["one"].body)


if __name__ == "__main__":
    unittest.main()
