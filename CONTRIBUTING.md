# Contributing to SkillGit

Thank you for helping improve federated skill evolution.

## Development setup

The core uses the Python standard library, plus the `tomli` backport on
Python 3.10:

```bash
python -m unittest discover -s tests -v
```

For linting and packaging:

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
python -m build
```

## Design invariants

Changes must preserve these invariants unless the protocol itself is being
revised with documentation and tests:

- Raw training examples and sealed test items never enter a transmitted commit.
- The executor never receives the global experience document.
- A failed, malformed, or unavailable privacy audit does not upload a commit.
- The server never accepts a model-proposed rewrite of client edit text.
- Client selection does not depend on observed performance.
- Published validation scores are non-decreasing within the configured
  numerical tolerance.
- The test split is not used for candidate, prompt, model, or stopping-point
  selection.
- Deduplication and merge order are deterministic.

## Pull requests

1. Open an issue for protocol changes before implementation.
2. Add focused tests for success, failure, and malformed-input paths.
3. Run the full offline suite and documentation build.
4. Describe privacy or reproducibility implications in the pull request.
5. Never include credentials, private client data, or unpublished experiment
   artifacts.

## Adding a backend

Implement `ModelBackend.complete(messages, role)` in
`skillgit/backends/base.py`, add a factory branch in
`skillgit/backends/factory.py`, and keep unit tests network-free through
injected request functions or an in-memory backend.

## Adding a benchmark

Provide JSONL records with unique `id`, `prompt`, and `expected` fields. Keep
train, validation, and test IDs disjoint. The validation set is a private
per-client split; the test set is sealed.

## Code style

- Python 3.10 or newer.
- Type hints on public APIs.
- Standard-library-first runtime dependencies.
- Fail closed on malformed model output and privacy audit errors.
- Concise docstrings; document non-obvious protocol choices.

By contributing, you agree that your contribution is licensed under the MIT
License.
