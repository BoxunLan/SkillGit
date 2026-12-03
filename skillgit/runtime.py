"""Composition root for real and offline SkillGit runs."""

from __future__ import annotations

import json
from dataclasses import dataclass

from skillgit.agents import (
    ModelCommitSanitizer,
    ModelExecutor,
    ModelOptimizer,
    ModelPrivacyAuditor,
    ModelPrivateValueExtractor,
)
from skillgit.backends.factory import build_backend
from skillgit.config import RunConfig
from skillgit.datasets import (
    Task,
    deterministic_private_values,
    load_and_validate_splits,
    load_jsonl_tasks,
    partition_non_iid,
    private_values_for,
)
from skillgit.demo import DemoExecutor, DemoOptimizer
from skillgit.evaluation import ExactMatchEvaluator
from skillgit.federation.checkpoint import RunStore
from skillgit.federation.client import FederatedClient
from skillgit.federation.engine import FederatedTrainer
from skillgit.federation.server import FederatedServer
from skillgit.merge import DispositionMerger
from skillgit.privacy import LiteralPrivacyAuditor, LiteralSanitizer
from skillgit.skill import SkillDocument


@dataclass(frozen=True, slots=True)
class LoadedData:
    train: list[Task]
    validation: list[Task]
    test: list[Task]
    initial_skill: SkillDocument


@dataclass(frozen=True, slots=True)
class TrainingData:
    train: list[Task]
    validation: list[Task]
    initial_skill: SkillDocument


def load_training_data(config: RunConfig) -> TrainingData:
    """Load only train/validation data; the sealed test split is never opened."""

    train = load_jsonl_tasks(config.data.train, split="train")
    validation = load_jsonl_tasks(config.data.validation, split="validation")
    overlap = {task.task_id for task in train} & {task.task_id for task in validation}
    if overlap:
        sample = ", ".join(sorted(overlap)[:5])
        from skillgit.errors import ConfigurationError

        raise ConfigurationError(f"train/validation task ids overlap: {sample}")
    initial_text = config.data.initial_skill.read_text(encoding="utf-8")
    return TrainingData(
        train=train,
        validation=validation,
        initial_skill=SkillDocument(initial_text),
    )


def load_run_data(config: RunConfig) -> LoadedData:
    train, validation, test = load_and_validate_splits(
        config.data.train,
        config.data.validation,
        config.data.test,
    )
    initial_text = config.data.initial_skill.read_text(encoding="utf-8")
    return LoadedData(
        train=train,
        validation=validation,
        test=test,
        initial_skill=SkillDocument(initial_text),
    )


def build_clients(
    config: RunConfig,
    data: LoadedData | TrainingData,
    *,
    extract_private_values: bool = True,
) -> list[FederatedClient]:
    train_slices = partition_non_iid(
        data.train,
        num_clients=config.data.num_clients,
        seed=config.run.seed,
        partition_key=config.data.partition_key,
    )
    validation_slices = partition_non_iid(
        data.validation,
        num_clients=config.data.num_clients,
        seed=config.run.seed + 1009,
        partition_key=config.data.partition_key,
    )
    backend = build_backend(config.backend)
    if config.backend.kind == "demo":
        executor = DemoExecutor()
        optimizer = DemoOptimizer()
        value_extractor = None
    else:
        executor = ModelExecutor(backend)
        optimizer = ModelOptimizer(backend)
        if config.backend.privacy_mode == "model":
            value_extractor = ModelPrivateValueExtractor(backend)
        else:
            value_extractor = None
    evaluator = ExactMatchEvaluator()
    clients: list[FederatedClient] = []
    for index, (train_tasks, validation_tasks) in enumerate(
        zip(train_slices, validation_slices, strict=True),
        start=1,
    ):
        if not extract_private_values:
            values = ()
        elif value_extractor is None:
            values = (
                deterministic_private_values(train_tasks)
                if config.backend.kind == "demo"
                else private_values_for(train_tasks)
            )
        else:
            sample = json.dumps(
                [task.to_dict() for task in train_tasks[: min(10, len(train_tasks))]],
                ensure_ascii=False,
            )
            values = value_extractor.extract(sample)
        if config.backend.kind == "demo" or config.backend.privacy_mode == "literal":
            sanitizer = LiteralSanitizer(values)
            auditor = LiteralPrivacyAuditor()
        else:
            sanitizer = ModelCommitSanitizer(backend)
            auditor = ModelPrivacyAuditor(backend)
        clients.append(
            FederatedClient(
                client_id=f"client-{index:02d}",
                train_tasks=train_tasks,
                validation_tasks=validation_tasks,
                private_values=values,
                executor=executor,
                optimizer=optimizer,
                evaluator=evaluator,
                sanitizer=sanitizer,
                auditor=auditor,
                privacy_max_attempts=config.protocol.privacy_max_attempts,
                train_items_per_round=config.protocol.train_items_per_round,
                seed=config.run.seed,
            )
        )
    return clients


def build_trainer(config: RunConfig) -> FederatedTrainer:
    data = load_training_data(config)
    clients = build_clients(config, data)
    server = FederatedServer(
        clients=clients,
        merger=DispositionMerger(),
        max_document_tokens=config.protocol.max_document_tokens,
        validation_tolerance=config.protocol.validation_tolerance,
        max_experience_entries=config.protocol.max_experience_entries,
        stop_after_consecutive_rejections=(
            config.protocol.stop_after_consecutive_rejections
        ),
    )
    store = RunStore(config.run.output_dir, config)
    return FederatedTrainer(config=config, clients=clients, server=server, store=store)


def evaluate_tasks(
    config: RunConfig,
    *,
    document: SkillDocument,
    tasks: list[Task],
) -> dict[str, object]:
    backend = build_backend(config.backend)
    executor = DemoExecutor() if config.backend.kind == "demo" else ModelExecutor(backend)
    evaluator = ExactMatchEvaluator()
    rows: list[dict[str, object]] = []
    for task in tasks:
        execution = executor.execute(document, task)
        evaluation = evaluator.evaluate(task, execution.response)
        rows.append(
            {
                "task_id": task.task_id,
                "answer": evaluation.answer,
                "success": evaluation.success,
                "score": evaluation.score,
            }
        )
    success_count = sum(bool(row["success"]) for row in rows)
    return {
        "item_count": len(rows),
        "success_count": success_count,
        "score": success_count / len(rows) if rows else 0.0,
        "document_hash": document.hash,
        "rows": rows,
    }


def evaluate_validation_union(
    config: RunConfig,
    *,
    document: SkillDocument,
) -> dict[str, object]:
    data = load_run_data(config)
    clients = build_clients(config, data, extract_private_values=False)
    reports = [client.validate(document) for client in clients]
    item_count = sum(report.item_count for report in reports)
    success_count = sum(report.success_count for report in reports)
    return {
        "item_count": item_count,
        "success_count": success_count,
        "score": success_count / item_count,
        "document_hash": document.hash,
        "clients": [report.to_dict() for report in reports],
    }
