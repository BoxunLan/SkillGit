from __future__ import annotations

import unittest

from skillgit.errors import ProtocolError
from skillgit.protocol import build_edit
from skillgit.skill import SkillDocument


class SkillDocumentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = SkillDocument(
            "# Skill\n\n## RULE:first\nBody one.\n\n## RULE:second\nBody two.\n"
        )

    def test_named_rules_parse_with_canonical_spacing(self) -> None:
        self.assertEqual([rule.rule_id for rule in self.document.rules], ["first", "second"])
        self.assertEqual(self.document.rule_map()["first"].body, "Body one.")

    def test_replace_preserves_other_client_text(self) -> None:
        changed = self.document.apply(build_edit("replace", "first", "Replacement text."))
        self.assertEqual(changed.rule_map()["first"].body, "Replacement text.")
        self.assertEqual(changed.rule_map()["second"].body, "Body two.")
        self.assertIn("# Skill", changed.text)

    def test_append_adds_new_rule_at_end(self) -> None:
        changed = self.document.apply(build_edit("append", "third", "A third rule."))
        self.assertEqual([rule.rule_id for rule in changed.rules], ["first", "second", "third"])
        self.assertEqual(changed.rule_map()["third"].body, "A third rule.")

    def test_insert_after_places_complete_rule_immediately_after_anchor(self) -> None:
        changed = self.document.apply(
            build_edit("insert-after", "first", "## RULE:middle\nMiddle body.")
        )
        self.assertEqual(
            [rule.rule_id for rule in changed.rules],
            ["first", "middle", "second"],
        )

    def test_append_rejects_existing_rule(self) -> None:
        with self.assertRaises(ProtocolError):
            self.document.apply(build_edit("append", "first", "Duplicate."))

    def test_replace_requires_existing_target(self) -> None:
        with self.assertRaises(ProtocolError):
            self.document.apply(build_edit("replace", "missing", "Text."))

    def test_insert_requires_exactly_one_complete_rule(self) -> None:
        with self.assertRaises(ProtocolError):
            self.document.apply(build_edit("insert-after", "first", "Only a body."))

    def test_unsupported_operation_is_rejected(self) -> None:
        with self.assertRaises(ProtocolError):
            build_edit("delete", "first", "No.")

    def test_serialization_is_stable(self) -> None:
        first = self.document.apply(build_edit("append", "third", "Third."))
        second = self.document.apply(build_edit("append", "third", "Third."))
        self.assertEqual(first.text, second.text)
        self.assertEqual(first.hash, second.hash)


if __name__ == "__main__":
    unittest.main()
