from __future__ import annotations

import dataclasses
import unittest

from skillgit.errors import ProtocolError
from skillgit.protocol import Commit, LocalExperience, build_edit
from skillgit.skill import SkillDocument


class CommitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = SkillDocument("## RULE:one\nBody.\n")
        self.edit = build_edit("replace", "one", "A better body.", ["evidence"])
        self.experience = LocalExperience(
            summary="A failure pattern",
            failure_patterns=("Repeated malformed answer",),
        )

    def _commit(self, client: str = "client-a") -> Commit:
        return Commit.create(
            parent_hash=self.document.hash,
            client_id=client,
            dataset_hash="dataset-hash",
            round_index=2,
            edits=[self.edit],
            experience=self.experience,
        )

    def test_identity_is_deterministic(self) -> None:
        first = self._commit()
        second = self._commit()
        self.assertEqual(first.provenance_id, second.provenance_id)
        self.assertEqual(first.semantic_key, second.semantic_key)

    def test_provenance_distinguishes_authors_but_semantics_do_not(self) -> None:
        first = self._commit("client-a")
        second = self._commit("client-b")
        self.assertNotEqual(first.provenance_id, second.provenance_id)
        self.assertEqual(first.semantic_key, second.semantic_key)

    def test_semantic_identity_ignores_experience_text(self) -> None:
        first = self._commit()
        second = Commit.create(
            parent_hash=self.document.hash,
            client_id="client-a",
            dataset_hash="dataset-hash",
            round_index=2,
            edits=[self.edit],
            experience=LocalExperience(summary="Different local wording"),
        )
        self.assertEqual(first.semantic_key, second.semantic_key)
        self.assertNotEqual(first.provenance_id, second.provenance_id)

    def test_verify_rejects_tampering(self) -> None:
        commit = self._commit()
        tampered = dataclasses.replace(commit, experience=LocalExperience(summary="Tampered"))
        with self.assertRaises(ProtocolError):
            tampered.verify()

    def test_round_trip(self) -> None:
        commit = self._commit()
        self.assertEqual(Commit.from_dict(commit.to_dict()), commit)

    def test_duplicate_edit_ids_in_one_commit_are_rejected(self) -> None:
        with self.assertRaises(ProtocolError):
            Commit.create(
                parent_hash=self.document.hash,
                client_id="client-a",
                dataset_hash="dataset-hash",
                round_index=0,
                edits=[self.edit, self.edit],
                experience=self.experience,
            )


if __name__ == "__main__":
    unittest.main()
