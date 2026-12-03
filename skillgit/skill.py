"""Named-rule skill documents and deterministic semantic patch application."""

from __future__ import annotations

import re
from dataclasses import dataclass

from skillgit.errors import ProtocolError
from skillgit.protocol import Edit, EditOperation
from skillgit.utils import estimate_tokens, sha256_text

_RULE_HEADING = re.compile(
    r"^(?P<prefix>\s*##\s+(?:RULE|Rule):\s*)(?P<id>[A-Za-z0-9][A-Za-z0-9_.-]*)\s*$",
    re.MULTILINE,
)
_RULE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    body: str


@dataclass(frozen=True, slots=True)
class SkillDocument:
    """An immutable Markdown document with explicitly named rules."""

    text: str

    def __post_init__(self) -> None:
        normalized = self.text.replace("\r\n", "\n").replace("\r", "\n")
        if normalized != self.text:
            object.__setattr__(self, "text", normalized)
        self._parse()

    @classmethod
    def from_file(cls, path: str) -> SkillDocument:
        from pathlib import Path

        return cls(Path(path).read_text(encoding="utf-8"))

    @property
    def hash(self) -> str:
        return sha256_text(self.text)

    @property
    def token_estimate(self) -> int:
        return estimate_tokens(self.text)

    def _matches(self) -> list[re.Match[str]]:
        return list(_RULE_HEADING.finditer(self.text))

    def _parse(self) -> None:
        matches = self._matches()
        rule_ids: list[str] = []
        for match in matches:
            rule_id = match.group("id")
            if rule_id in rule_ids:
                raise ProtocolError(f"duplicate skill rule: {rule_id}")
            rule_ids.append(rule_id)

    @property
    def rules(self) -> tuple[Rule, ...]:
        matches = self._matches()
        result: list[Rule] = []
        for index, match in enumerate(matches):
            body_start = self.text.find("\n", match.end())
            body_start = len(self.text) if body_start == -1 else body_start + 1
            body_end = matches[index + 1].start() if index + 1 < len(matches) else len(self.text)
            body = self.text[body_start:body_end].strip("\n")
            result.append(Rule(rule_id=match.group("id"), body=body))
        return tuple(result)

    def rule_map(self) -> dict[str, Rule]:
        return {rule.rule_id: rule for rule in self.rules}

    def has_rule(self, rule_id: str) -> bool:
        return rule_id in self.rule_map()

    def _block_for_new_rule(self, rule_id: str, body: str) -> str:
        if not _RULE_ID.fullmatch(rule_id):
            raise ProtocolError(f"invalid new rule id: {rule_id!r}")
        if self.has_rule(rule_id):
            raise ProtocolError(f"rule already exists: {rule_id}")
        body_text = body.strip("\n")
        if not body_text:
            raise ProtocolError("new rule body must not be empty")
        if any(line.startswith("## RULE:") or line.startswith("## Rule:") for line in body_text.splitlines()):
            raise ProtocolError("append content must contain only the new rule body")
        return f"## RULE:{rule_id}\n{body_text}\n"

    def _header(self) -> str:
        matches = self._matches()
        if not matches:
            return self.text.strip()
        return self.text[: matches[0].start()].rstrip()

    def _render(self, rules: list[Rule]) -> str:
        chunks: list[str] = []
        header = self._header()
        if header:
            chunks.append(header)
        chunks.extend(
            f"## RULE:{rule.rule_id}\n{rule.body.strip()}"
            for rule in rules
        )
        return "\n\n".join(chunks).rstrip() + "\n"

    def apply(self, edit: Edit) -> SkillDocument:
        rules = list(self.rules)
        target_index = next(
            (index for index, rule in enumerate(rules) if rule.rule_id == edit.target),
            None,
        )
        if edit.operation is EditOperation.APPEND:
            self._block_for_new_rule(edit.target, edit.content)
            rules.append(Rule(rule_id=edit.target, body=edit.content.strip()))
        elif edit.operation is EditOperation.INSERT_AFTER:
            if target_index is None:
                raise ProtocolError(f"insert-after target does not exist: {edit.target}")
            fragment = SkillDocument(edit.content.strip() + "\n")
            fragment_rules = fragment.rules
            if len(fragment_rules) != 1 or fragment._header():
                raise ProtocolError("insert-after content must be one complete named-rule block")
            new_rule = fragment_rules[0]
            if self.has_rule(new_rule.rule_id):
                raise ProtocolError(f"rule already exists: {new_rule.rule_id}")
            rules.insert(target_index + 1, new_rule)
        elif edit.operation is EditOperation.REPLACE:
            if target_index is None:
                raise ProtocolError(f"replace target does not exist: {edit.target}")
            replacement = edit.content.strip()
            if not replacement:
                raise ProtocolError("replacement rule body must not be empty")
            rules[target_index] = Rule(rule_id=edit.target, body=replacement)
        else:
            raise ProtocolError(f"unsupported edit operation: {edit.operation}")
        return SkillDocument(self._render(rules))

    def apply_all(self, edits: list[Edit] | tuple[Edit, ...]) -> SkillDocument:
        document = self
        for edit in edits:
            document = document.apply(edit)
        return document

    def to_dict(self) -> dict[str, str]:
        return {"text": self.text, "hash": self.hash}
