# Security and privacy

## Threat model

The server is honest but curious and may correlate sanitized commits over
rounds. Clients trust their local execution, optimization, sanitization, and
auditing models. Other clients do not receive individual commits.

SkillGit does not defend against:

- colluding or actively malicious clients;
- inference from the sequence of accepted revisions;
- compromised model endpoints or prompts;
- dishonest validation scores;
- side channels in logs, provider telemetry, or filesystem artifacts.

## What leaves a client

Only a sanitized semantic commit is transmitted. It includes rule edits,
experience summaries, hashes, client id, round, and provenance. It excludes raw
task records, gold answers, full trajectories, and the private-value set.

## Two stages

The sanitizer replaces client-specific entities with typed placeholders while
preserving edit structure. The auditor evaluates direct and paraphrased
disclosure against the local private-value set.

`LiteralSanitizer` and `LiteralPrivacyAuditor` are deterministic baselines.
Model-backed implementations use the packaged prompt templates. Any exception
or malformed response from either stage blocks upload.

## No formal guarantee

This is payload-level filtering, not differential privacy. Do not describe a
successful audit as a privacy guarantee. Where a quantitative guarantee is
required, combine SkillGit with a formal privacy mechanism.

## Artifact hygiene

- Keep API credentials in environment variables.
- Keep `outputs/`, client data, and model transcripts out of source control.
- The evidence ledger contains hashes and counts, not commit text.
- Review the published skill before deployment.
