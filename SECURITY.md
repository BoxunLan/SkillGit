# Security policy

## Reporting a vulnerability

Please do not open a public issue for a vulnerability involving credential
exposure, sandbox escape, private-data disclosure, or unsafe publication.
Contact the maintainers privately through the repository security advisory
flow after the public repository is created. Include a minimal reproduction and
the affected version. Do not include real client data or API keys.

## Security model

SkillGit assumes:

- clients trust their local executor, optimizer, sanitizer, and auditor;
- the server is honest but curious and may correlate commits over time;
- other clients do not observe individual commits;
- validation scores are reported honestly;
- model providers and prompts are part of the trusted computing base.

The sanitizer and semantic auditor reduce leakage in transmitted payloads. They
do not provide differential privacy, protect against membership inference from
accepted revisions, or defend against colluding or actively malicious clients.
Use a formal privacy mechanism when a quantitative guarantee is required.

## Operational guidance

- Keep API keys in environment variables, never configuration files.
- Run `skillgit check-config --require-data` before a costly run.
- Keep the sealed test split outside the training configuration.
- Treat JSONL examples and remote model endpoints as untrusted input.
- Use an isolated working directory for generated artifacts.
- Review `published_skill.md` before deployment even after a successful gate.
- Pin package versions and retain the hash-only evidence ledger with results.
