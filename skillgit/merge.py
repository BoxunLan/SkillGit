"""Deterministic disposition-based skill merging."""

from __future__ import annotations

from dataclasses import dataclass

from skillgit.errors import ProtocolError
from skillgit.protocol import (
    Commit,
    Disposition,
    DispositionRecord,
    EditOperation,
    GlobalExperience,
    MergeApplication,
)
from skillgit.skill import SkillDocument


@dataclass(frozen=True, slots=True)
class MergeStats:
    submitted_edits: int
    kept: int
    deduplicated: int
    promoted: int
    rejected: int


class DispositionMerger:
    """Apply surviving edits without rewriting or averaging client text.

    The merge order depends only on semantic and provenance hashes, not on
    network arrival order. A later conflicting replacement is rejected rather
    than silently overwriting the first replacement.
    """

    def merge(
        self,
        document: SkillDocument,
        commits: list[Commit] | tuple[Commit, ...],
    ) -> MergeApplication:
        ordered = sorted(commits, key=lambda item: (item.semantic_key, item.provenance_id))
        dispositions: list[DispositionRecord] = []
        seen_edit_keys: set[str] = set()
        replaced_targets: set[str] = set()
        appended_targets: set[str] = set()
        candidate = document
        for commit in ordered:
            commit.verify()
            if commit.parent_hash != document.hash:
                raise ProtocolError(
                    f"commit {commit.provenance_id[:12]} does not target the current document"
                )
            for edit in commit.edits:
                semantic_key = edit.semantic_key(commit.parent_hash)
                disposition = Disposition.KEEP
                reason = "new structurally valid edit"
                if semantic_key in seen_edit_keys:
                    disposition = Disposition.DEDUPLICATE
                    reason = "identical semantic edit already kept"
                elif edit.operation is EditOperation.REPLACE and edit.target in replaced_targets:
                    disposition = Disposition.REJECT
                    reason = "conflicting replacement for an already replaced rule"
                elif edit.operation is EditOperation.APPEND and edit.target in appended_targets:
                    disposition = Disposition.REJECT
                    reason = "conflicting append for the same new rule name"
                elif edit.operation is EditOperation.INSERT_AFTER:
                    try:
                        fragment = SkillDocument(edit.content.strip() + "\n")
                        new_ids = {rule.rule_id for rule in fragment.rules}
                        conflicts = new_ids & {rule.rule_id for rule in candidate.rules}
                    except ProtocolError as exc:
                        disposition = Disposition.REJECT
                        reason = f"structurally invalid edit: {exc}"
                    else:
                        if conflicts:
                            disposition = Disposition.REJECT
                            reason = "insert content conflicts with an existing rule name"
                if disposition is Disposition.KEEP:
                    try:
                        candidate = candidate.apply(edit)
                    except ProtocolError as exc:
                        disposition = Disposition.REJECT
                        reason = f"structurally invalid edit: {exc}"
                    else:
                        seen_edit_keys.add(semantic_key)
                        if edit.operation is EditOperation.REPLACE:
                            replaced_targets.add(edit.target)
                        elif edit.operation is EditOperation.APPEND:
                            appended_targets.add(edit.target)
                dispositions.append(
                    DispositionRecord(
                        client_id=commit.client_id,
                        edit_id=edit.edit_id,
                        disposition=disposition,
                        reason=reason,
                    )
                )
        return MergeApplication(document=candidate.text, dispositions=tuple(dispositions))

    def stats(self, application: MergeApplication) -> MergeStats:
        counts = {item: 0 for item in Disposition}
        for record in application.dispositions:
            counts[record.disposition] += 1
        return MergeStats(
            submitted_edits=len(application.dispositions),
            kept=counts[Disposition.KEEP],
            deduplicated=counts[Disposition.DEDUPLICATE],
            promoted=counts[Disposition.PROMOTE],
            rejected=counts[Disposition.REJECT],
        )


def merge_experience(
    current: GlobalExperience,
    commits: list[Commit] | tuple[Commit, ...],
    *,
    round_index: int,
    max_entries: int,
) -> GlobalExperience:
    return GlobalExperience.from_commits(
        current,
        commits,
        round_index=round_index,
        max_entries=max_entries,
    )
