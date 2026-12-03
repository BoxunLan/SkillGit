# Reproducibility

## Offline verification

The hermetic suite requires no model, credential, or network:

```bash
python -m unittest discover -s tests -v
```

It covers deterministic identities, privacy failure paths, merge conflicts,
client scheduling, validation aggregation, transport behavior, CLI validation,
and a complete synthetic training/resume cycle.

## Run provenance

Every new run writes:

- `run_config.json`: non-secret semantic configuration;
- `run_manifest.json`: package version, Python version, config hash, and input
  file hashes;
- `state.json`: transactionally replaced checkpoint;
- `summary.json`: public metrics and round history;
- `evidence.jsonl`: hash-only event ledger.

The test split is not opened by the training loader. It is used only by the
explicit `skillgit eval --split test` command after training.

## Paper experiments

The repository provides the protocol implementation and configuration surface.
Exact paper-table reproduction additionally requires the three public corpora,
their dataset-specific preprocessing/evaluators, and the named model endpoints.
Adding a benchmark should not change the core protocol.

Never report the synthetic demo score as a paper result. Record model IDs,
provider endpoint version, seeds, split hashes, package revision, and all three
seed-level runs.

## Determinism boundary

The following are deterministic given the same commits and config:

- controlled non-IID partitions;
- participation schedule;
- edit-budget schedule;
- semantic deduplication;
- merge order and conflict rules;
- validation aggregation;
- publication and stopping decisions.

LLM outputs and remote provider behavior are not guaranteed deterministic.
Retain the returned commits and published artifact to distinguish protocol
determinism from model stochasticity.
