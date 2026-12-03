"""Server-side experience evolution, merging, and publication gate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from skillgit.federation.client import FederatedClient
from skillgit.federation.validation import aggregate_validation, should_publish
from skillgit.merge import DispositionMerger, merge_experience
from skillgit.protocol import (
    Commit,
    GlobalExperience,
    RoundResult,
)
from skillgit.skill import SkillDocument


@dataclass(frozen=True, slots=True)
class ServerRoundOutcome:
    round_result: RoundResult
    document: SkillDocument
    experience: GlobalExperience
    current_score: float
    convergence_round: int | None


class FederatedServer:
    def __init__(
        self,
        *,
        clients: list[FederatedClient],
        merger: DispositionMerger,
        max_document_tokens: int,
        validation_tolerance: float,
        max_experience_entries: int,
        stop_after_consecutive_rejections: int,
    ) -> None:
        if not clients:
            raise ValueError("server requires at least one client")
        if max_document_tokens < 1 or max_experience_entries < 1:
            raise ValueError("document and experience ceilings must be positive")
        self.clients = {client.client_id: client for client in clients}
        self.merger = merger
        self.max_document_tokens = max_document_tokens
        self.validation_tolerance = validation_tolerance
        self.max_experience_entries = max_experience_entries
        self.stop_after_consecutive_rejections = stop_after_consecutive_rejections

    @property
    def client_ids(self) -> tuple[str, ...]:
        return tuple(self.clients)

    def baseline_score(self, document: SkillDocument) -> tuple[float, dict[str, Any]]:
        reports = [client.validate(document) for client in self.clients.values()]
        score = aggregate_validation(reports)
        return score.value, score.to_dict()

    def _verify_commits(
        self,
        *,
        commits: list[Commit],
        document: SkillDocument,
        round_index: int,
    ) -> tuple[list[Commit], tuple[str, ...]]:
        valid: list[Commit] = []
        rejected: list[str] = []
        seen_provenance: set[str] = set()
        for commit in commits:
            try:
                commit.verify()
                if commit.round_index != round_index:
                    raise ValueError("wrong round")
                if commit.parent_hash != document.hash:
                    raise ValueError("wrong parent document")
                if commit.client_id not in self.clients:
                    raise ValueError("unknown client")
                if commit.provenance_id in seen_provenance:
                    raise ValueError("duplicate provenance")
            except Exception as exc:  # noqa: BLE001 - malformed commits fail closed
                rejected.append(f"{commit.provenance_id[:12]}:{type(exc).__name__}")
                continue
            seen_provenance.add(commit.provenance_id)
            valid.append(commit)
        return valid, tuple(rejected)

    def execute_round(
        self,
        *,
        document: SkillDocument,
        experience: GlobalExperience,
        current_score: float,
        round_index: int,
        participants: tuple[str, ...],
        commits: list[Commit],
        consecutive_rejections: int,
        convergence_round: int | None,
        privacy_rejected_count: int = 0,
    ) -> ServerRoundOutcome:
        previous_hash = document.hash
        previous_score = current_score
        valid_commits, protocol_rejections = self._verify_commits(
            commits=commits,
            document=document,
            round_index=round_index,
        )
        updated_experience = merge_experience(
            experience,
            valid_commits,
            round_index=round_index,
            max_entries=self.max_experience_entries,
        )
        merged = self.merger.merge(document, valid_commits)
        merge_stats = self.merger.stats(merged)
        candidate = SkillDocument(merged.document)
        candidate_score: float | None = None
        validation_value: dict[str, Any] | None = None
        next_consecutive = consecutive_rejections
        next_convergence = convergence_round

        if not valid_commits:
            action = "invalid_commits" if protocol_rejections else "no_commits"
        elif candidate.text == document.text:
            action = "no_effect"
        elif candidate.token_estimate > self.max_document_tokens:
            action = "size_reject"
            next_consecutive += 1
            updated_experience = self._record_rejection(
                updated_experience,
                valid_commits,
                round_index=round_index,
            )
        else:
            reports = [client.validate(candidate) for client in self.clients.values()]
            population = aggregate_validation(reports)
            candidate_score = population.value
            validation_value = population.to_dict()
            if should_publish(
                candidate_score,
                current_score,
                tolerance=self.validation_tolerance,
            ):
                action = "accept"
                document = candidate
                current_score = candidate_score
                next_consecutive = 0
                next_convergence = round_index
            else:
                action = "reject"
                next_consecutive += 1
                updated_experience = self._record_rejection(
                    updated_experience,
                    valid_commits,
                    round_index=round_index,
                )

        result = RoundResult(
            round_index=round_index,
            participants=participants,
            submitted_commit_count=len(commits),
            privacy_rejected_count=privacy_rejected_count,
            dispositions=merged.dispositions,
            previous_document_hash=previous_hash,
            candidate_hash=candidate.hash if valid_commits else None,
            published_hash=document.hash,
            previous_score=previous_score,
            candidate_score=candidate_score,
            published_score=current_score,
            action=action,
            consecutive_rejections=next_consecutive,
            validation=validation_value,
            merge_stats={
                "submitted_edits": merge_stats.submitted_edits,
                "kept": merge_stats.kept,
                "deduplicated": merge_stats.deduplicated,
                "promoted": merge_stats.promoted,
                "rejected": merge_stats.rejected,
            },
            protocol_rejections=protocol_rejections,
        )
        return ServerRoundOutcome(
            round_result=result,
            document=document,
            experience=updated_experience,
            current_score=current_score,
            convergence_round=next_convergence,
        )

    def _record_rejection(
        self,
        experience: GlobalExperience,
        commits: list[Commit],
        *,
        round_index: int,
    ) -> GlobalExperience:
        edit_keys = [
            edit.semantic_key(commit.parent_hash)
            for commit in commits
            for edit in commit.edits
        ]
        return experience.record_rejection(
            edit_keys=edit_keys,
            round_index=round_index,
            max_entries=self.max_experience_entries,
        )

    def should_stop(self, consecutive_rejections: int) -> bool:
        return consecutive_rejections >= self.stop_after_consecutive_rejections
