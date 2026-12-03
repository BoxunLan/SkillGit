# Getting started

## Requirements

- Python 3.10 or newer.
- No provider SDK dependency for the core and offline demo.
- Python 3.10 installs `tomli`; later versions use standard-library `tomllib`.
- A model endpoint is required only for real model-backed runs.

## Install from a source checkout

```bash
git clone https://github.com/BoxunLan/SkillGit.git
cd SkillGit
python -m pip install -e .
```

## Run the synthetic protocol

```bash
skillgit demo --output-dir outputs/demo
```

The deterministic executor initially omits arithmetic rules and answers every
task with its first operand. Local failures support new addition, subtraction,
and multiplication rules; the server deduplicates concurrent copies and gates
the merged document. The resulting artifact scores 12/12 on the synthetic test
split.

## Evaluate a frozen artifact

```bash
skillgit eval \
  --config configs/demo.toml \
  --skill outputs/demo/published_skill.md \
  --split test \
  --output outputs/demo/test_eval.json
```

Evaluation is a separate command. Training never uses the sealed test split
for candidate selection, prompt selection, or stopping.

## Configure a real backend

1. Copy `configs/openai-compatible.toml`.
2. Set `backend.model` to a model served by your endpoint.
3. Set `backend.base_url` to the API root ending in `/v1`.
4. Export the environment variable named by `backend.api_key_env`.
5. Replace the synthetic data paths with disjoint JSONL splits.
6. Run the preflight:

```bash
skillgit check-config --config my-run.toml --require-data
```

Then run training:

```bash
skillgit train --config my-run.toml
```

## Resume

Re-running the same `skillgit train` command resumes from `state.json`.
Configuration identity, including data paths and protocol settings, must match.
Use a new output directory for a deliberately different experiment.
