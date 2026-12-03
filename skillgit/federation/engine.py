"""End-to-end federated training loop."""

from __future__ import annotations

from skillgit.config import RunConfig
from skillgit.federation.checkpoint import RunStore, TrainingState
from skillgit.federation.client import FederatedClient
from skillgit.federation.scheduler import edit_budget, participants_for_round
from skillgit.federation.server import FederatedServer
from skillgit.privacy import payload_byte_size
from skillgit.protocol import GlobalExperience
from skillgit.skill import SkillDocument


class FederatedTrainer:
    def __init__(
        self,
        *,
        config: RunConfig,
        clients: list[FederatedClient],
        server: FederatedServer,
        store: RunStore,
    ) -> None:
        self.config = config
        self.clients = {client.client_id: client for client in sorted(clients, key=lambda c: c.client_id)}
        self.server = server
        self.store = store

    def initialize(self) -> TrainingState:
        store = self.store
        store.prepare()
        existing = store.load()
        if existing is not None:
            return existing
        initial = SkillDocument(self.config.data.initial_skill.read_text(encoding="utf-8"))
        initial_score, baseline_validation = self.server.baseline_score(initial)
        state = TrainingState(
            config_hash=store.config_hash,
            run_name=self.config.run.name,
            initial_document_hash=initial.hash,
            document=initial,
            experience=GlobalExperience(),
            initial_score=initial_score,
            current_score=initial_score,
            baseline_validation=baseline_validation,
            next_round=0,
            consecutive_rejections=0,
            convergence_round=None,
            status="running",
            history=(),
        )
        store.reset_evidence()
        store.save(state)
        store.append_event(
            {
                "event": "baseline",
                "round": -1,
                "score": initial_score,
                "validation": baseline_validation,
                "document_hash": initial.hash,
            }
        )
        return state

    def run(self) -> TrainingState:
        state = self.initialize()
        while state.status == "running" and state.next_round < self.config.protocol.max_rounds:
            round_index = state.next_round
            participants = participants_for_round(
                tuple(self.clients),
                participation_rate=self.config.protocol.participation_rate,
                seed=self.config.run.seed,
                round_index=round_index,
            )
            budget = edit_budget(
                round_index,
                max_rounds=self.config.protocol.max_rounds,
                start=self.config.protocol.edit_budget_start,
                end=self.config.protocol.edit_budget_end,
            )
            outcomes = [
                self.clients[client_id].train_round(
                    state.document,
                    state.experience,
                    round_index=round_index,
                    edit_budget=budget,
                    max_document_tokens=self.config.protocol.max_document_tokens,
                )
                for client_id in participants
            ]
            commits = [outcome.commit for outcome in outcomes if outcome.commit is not None]
            privacy_rejections = sum(
                outcome.commit is None and outcome.privacy_attempts > 0
                for outcome in outcomes
            )
            local_failures = sum(
                outcome.commit is None and outcome.privacy_attempts == 0
                for outcome in outcomes
            )
            server_outcome = self.server.execute_round(
                document=state.document,
                experience=state.experience,
                current_score=state.current_score,
                round_index=round_index,
                participants=participants,
                commits=commits,
                consecutive_rejections=state.consecutive_rejections,
                convergence_round=state.convergence_round,
                privacy_rejected_count=privacy_rejections,
            )
            result = server_outcome.round_result
            completed_rounds = round_index + 1
            if self.server.should_stop(server_outcome.round_result.consecutive_rejections):
                status = "converged"
            elif completed_rounds >= self.config.protocol.max_rounds:
                status = "max_rounds"
            else:
                status = "running"
            state = TrainingState(
                config_hash=state.config_hash,
                run_name=state.run_name,
                initial_document_hash=state.initial_document_hash,
                document=server_outcome.document,
                experience=server_outcome.experience,
                initial_score=state.initial_score,
                current_score=server_outcome.current_score,
                baseline_validation=state.baseline_validation,
                next_round=completed_rounds,
                consecutive_rejections=server_outcome.round_result.consecutive_rejections,
                convergence_round=server_outcome.convergence_round,
                status=status,
                history=(*state.history, server_outcome.round_result),
            )
            self.store.save(state)
            self.store.append_event(
                {
                    "event": "round",
                    "round": round_index,
                    "participants": list(participants),
                    "edit_budget": budget,
                    "executed_items": {
                        outcome.client_id: outcome.executed_items for outcome in outcomes
                    },
                    "failed_items": {
                        outcome.client_id: outcome.failed_items for outcome in outcomes
                    },
                    "privacy_rejected": privacy_rejections,
                    "local_failures": local_failures,
                    "commits": [
                        {
                            "client_id": commit.client_id,
                            "provenance_id": commit.provenance_id,
                            "semantic_key": commit.semantic_key,
                            "edit_count": len(commit.edits),
                            "bytes": payload_byte_size(commit),
                        }
                        for commit in commits
                    ],
                    "result": result.to_dict(),
                    "document_hash": state.document.hash,
                    "status": state.status,
                }
            )
        return state
