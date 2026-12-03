# Extending SkillGit

## Custom executor

Implement:

```python
class Executor:
    def execute(self, document: SkillDocument, task: Task) -> Execution:
        ...
```

The executor must not receive global experience.

## Custom optimizer

Implement:

```python
class Optimizer:
    def propose(
        self,
        document: SkillDocument,
        experience: GlobalExperience,
        evidence: list[ExecutionEvidence],
        *,
        edit_budget: int,
        max_document_tokens: int,
        round_index: int,
    ) -> CommitProposal:
        ...
```

Return exact rule edits and typed local experience. Do not include expected
answers in evidence.

## Custom backend

Implement `ModelBackend.complete(messages, role)`.

For a network backend:

- read credentials from a named environment variable;
- redact credentials from all errors;
- use finite timeouts and bounded retries;
- reject malformed/empty responses;
- keep tests network-free through request injection.

## Custom merger

Pass an object with the `DispositionMerger` interface to `FederatedServer`.
For research variants:

- preserve one disposition per submitted edit;
- never silently rewrite a client's revision;
- make ordering deterministic or persist a decision record;
- reject stale parents and target conflicts;
- record enough evidence to audit every kept edit.

## Custom evaluator

Implement:

```python
class Evaluator:
    def evaluate(self, task: Task, response: str) -> Evaluation:
        ...
```

Feedback must not expose the gold answer to the optimizer.
