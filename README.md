# SkillGit

**Federated skill evolution through versioned semantic commits.**

[![CI](https://github.com/BoxunLan/SkillGit/actions/workflows/ci.yml/badge.svg)](https://github.com/BoxunLan/SkillGit/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

SkillGit evolves one shared natural-language skill across data owners without
pooling raw examples or execution traces. Clients turn local execution evidence
into bounded rule-level edits, filter the resulting commit locally, and submit
only provenance-preserving semantic commits. The server deduplicates edits,
updates a private optimization experience document, applies surviving edits
without rewriting client text, and publishes a candidate only after the
population validates it.

This repository is the reference implementation of
*SkillGit: Federated Skill Evolution via Version Control*. It is designed for
protocol research and practical integration: the core has no provider SDK
dependency, the mock path runs end to end offline, and an OpenAI-compatible
backend is included for real experiments. Python 3.10 installs the `tomli`
TOML-parser backport; Python 3.11+ uses the standard library.

> **Research software.** SkillGit reduces payload-level privacy risk but does
> not provide differential privacy or protection against inference from a
> sequence of accepted revisions. See [Security and privacy](docs/security.md).

Versioned documentation lives under [`docs/`](docs/index.md) and is built with
MkDocs.

## Why rule-level commits?

Uploading an evolved document has three problems:

1. The document can contain client-specific values distilled from private data.
2. Sending a nearly unchanged document spends communication on shared context.
3. A client's contribution is buried inside a large artifact and is hard to
   attribute.

SkillGit instead exchanges semantic commits. Each commit contains bounded edits
to named rules plus a sanitized local experience summary. A canonical semantic
hash supports exact deduplication; a separate provenance hash preserves the
parent version, client, private-slice hash, round, and payload hash.

## Protocol

```text
published skill d(r-1)          global experience e(r-1)
          |                              |
          +-------- selected clients ----+
                         |
                 execute local tasks
                         |
             propose rule-level edits
                         |
              sanitize -> audit (fail closed)
                         |
                  semantic commits
                         |
          deduplicate -> update experience
                         |
             apply dispositions -> d~(r)
                         |
          validate on every client's fixed local split
                         |
          accept if score(d~) >= score(d), else roll back
                         |
          stop after two consecutive rejected candidates
```

The executor reads only the shared skill. The global experience document is
visible only to local optimizers and the server merge stage.

## Quick start

The offline demo uses synthetic arithmetic data and deterministic agents. It
makes no network calls and should complete in a few seconds.

```bash
git clone https://github.com/BoxunLan/SkillGit.git
cd SkillGit
python -m pip install -e .
skillgit demo
```

Expected output includes a published skill, a global experience document, a
machine-readable run summary, and a hash-only evidence ledger under
`outputs/demo/`.

Run the test suite without third-party packages:

```bash
python -m unittest discover -s tests -v
```

For contributor tooling:

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
```

## Real model configuration

Copy [`configs/openai-compatible.toml`](configs/openai-compatible.toml), set the
API key in the named environment variable, and point the three data fields at
disjoint JSONL splits. SkillGit calls an OpenAI-compatible
`POST /chat/completions` endpoint using only the Python standard library.

```bash
export SKILLGIT_API_KEY="..."
skillgit check-config --config configs/openai-compatible.toml --require-data
skillgit train --config configs/openai-compatible.toml
skillgit eval --config configs/openai-compatible.toml \
  --skill outputs/openai-compatible/published_skill.md \
  --split test
```

The sealed test split is never passed to the training engine. Evaluate it only
after freezing the published artifact.

## Repository map

```text
skillgit/
  agents.py          executor and optimizer roles
  backends/          standard-library model transports
  config.py          strict TOML/JSON configuration
  federation/        client, server, validation, and training engine
  privacy.py         sanitizer/auditor interfaces and fail-closed defaults
  protocol.py        immutable protocol records and commit identity
  skill.py           named-rule parser and deterministic patch application
configs/             paper-shaped and smoke-test configurations
docs/                architecture, protocol, security, and extension guides
examples/            synthetic offline demo
tests/               hermetic unit and integration tests
```

## What is implemented

- Named-rule skill parser with `append`, `insert-after`, and `replace`.
- Bounded per-client edits and cosine edit-budget schedule.
- Provenance and canonical semantic commit identities.
- Exact cross-client edit deduplication with conflict-safe dispositions.
- Structured global experience, capped and deduplicated across rounds.
- Local sanitizer and semantic audit stages; failed audits are never uploaded.
- Seeded non-replacement client participation independent of observed scores.
- Micro-averaged validation over the fixed union of client validation sets.
- Non-decreasing publication gate and two-consecutive-rejection stopping rule.
- Atomic checkpoints and resume.
- Final sealed-test evaluation as a separate command.
- OpenAI-compatible model agents with robust JSON extraction and secret redaction.
- Offline synthetic integration test, unit tests, CI, and release checks.

## Scope

SkillGit evolves one shared document for clients working on the same task
family. It deliberately does not implement per-client skill libraries, formal
differential privacy, malicious-client defenses, or causal attribution. The
validation gate requires an automatic score or a stronger human/LLM judging
procedure.

## Citation

```bibtex
@inproceedings{skillgit2027,
  title     = {SkillGit: Federated Skill Evolution via Version Control},
  author    = {{SkillGit Authors}},
  booktitle = {International Conference on Learning Representations},
  year      = {2027}
}
```

The author list will be updated to match the camera-ready paper.

## License

MIT. See [LICENSE](LICENSE).
