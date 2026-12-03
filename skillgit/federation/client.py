"""A data-owning SkillGit client."""

from __future__ import annotations

import random
from dataclasses import dataclass

from skillgit.agents import Executor, Optimizer
from skillgit.datasets import Task, dataset_hash
from skillgit.evaluation import Evaluator
from skillgit.privacy import PrivacyAuditor, PrivacyFilter, Sanitizer
from skillgit.protocol import (
    Commit,
    ExecutionEvidence,
    GlobalExperience,
    ValidatorReport,
)
from skillgit.skill import SkillDocument


@dataclass(frozen=True, slots=True)
class ClientRoundOutcome:
    client_id: str
    commit: Commit | None
    executed_items: int
    failed_items: int
    privacy_attempts: int
    reason: str


class FederatedClient:
    """Owns private execution and validation data for one data owner."""

    def __init__(
        self,
        *,
        client_id: str,
        train_tasks: list[Task],
        validation_tasks: list[Task],
        private_values: tuple[str, ...],
        executor: Executor,
        optimizer: Optimizer,
        evaluator: Evaluator,
        sanitizer: Sanitizer,
        auditor: PrivacyAuditor,
        privacy_max_attempts: int = 2,
        train_items_per_round: int = 8,
        seed: int = 7,
    ) -> None:
        if not client_id.strip():
            raise ValueError("client_id must not be empty")
        if not train_tasks or not validation_tasks:
            raise ValueError("each client requires non-empty train and validation splits")
        if train_items_per_round < 1:
            raise ValueError("train_items_per_round must be positive")
        self.client_id = client_id
        self.train_tasks = tuple(train_tasks)
        self.validation_tasks = tuple(validation_tasks)
        self.private_values = tuple(private_values)
        self.executor = executor
        self.optimizer = optimizer
        self.evaluator = evaluator
        self.privacy_filter = PrivacyFilter(
            sanitizer,
            auditor,
            max_attempts=privacy_max_attempts,
        )
        self.train_items_per_round = train_items_per_round
        self.seed = seed
        self._dataset_hash = dataset_hash(self.train_tasks)

    def _sample_training_tasks(self, round_index: int) -> tuple[Task, ...]:
        rng = random.Random(f"{self.seed}:{self.client_id}:{round_index}")
        tasks = list(self.train_tasks)
        rng.shuffle(tasks)
        return tuple(tasks[: min(self.train_items_per_round, len(tasks))])

    def train_round(
        self,
        document: SkillDocument,
        experience: GlobalExperience,
        *,
        round_index: int,
        edit_budget: int,
        max_document_tokens: int,
    ) -> ClientRoundOutcome:
        selected_tasks = self._sample_training_tasks(round_index)
        evidence: list[ExecutionEvidence] = []
        try:
            for task in selected_tasks:
                execution = self.executor.execute(document, task)
                evaluation = self.evaluator.evaluate(task, execution.response)
                evidence.append(
                    ExecutionEvidence(
                        task_id=task.task_id,
                        prompt=task.prompt,
                        response=evaluation.answer,
                        success=evaluation.success,
                        feedback=evaluation.feedback,
                    )
                )
            proposal = self.optimizer.propose(
                document,
                experience,
                evidence,
                edit_budget=edit_budget,
                max_document_tokens=max_document_tokens,
                round_index=round_index,
            )
            if len(proposal.edits) > edit_budget:
                raise ValueError("optimizer exceeded the edit budget")
            candidate = Commit.create(
                parent_hash=document.hash,
                client_id=self.client_id,
                dataset_hash=self._dataset_hash,
                round_index=round_index,
                edits=proposal.edits,
                experience=proposal.experience,
            )
        except Exception as exc:  # noqa: BLE001 - client failure never uploads
            return ClientRoundOutcome(
                client_id=self.client_id,
                commit=None,
                executed_items=len(evidence),
                failed_items=sum(not item.success for item in evidence),
                privacy_attempts=0,
                reason=f"local evolution failed: {type(exc).__name__}",
            )

        privacy = self.privacy_filter.apply(candidate, self.private_values)
        return ClientRoundOutcome(
            client_id=self.client_id,
            commit=privacy.commit,
            executed_items=len(evidence),
            failed_items=sum(not item.success for item in evidence),
            privacy_attempts=privacy.attempts,
            reason=privacy.reason,
        )

    def validate(self, document: SkillDocument) -> ValidatorReport:
        success_count = 0
        for task in self.validation_tasks:
            execution = self.executor.execute(document, task)
            evaluation = self.evaluator.evaluate(task, execution.response)
            success_count += int(evaluation.success)
        return ValidatorReport(
            client_id=self.client_id,
            item_count=len(self.validation_tasks),
            success_count=success_count,
        )
