# SkillGit

SkillGit evolves one natural-language skill across data owners without pooling
raw examples or execution traces. It replaces full-document uploads with
bounded semantic commits over named rules.

The implementation follows five protocol invariants:

1. **Local evidence.** Execution trajectories and gold answers remain on the
   client.
2. **Bounded commits.** A client proposes at most the current edit budget.
3. **Local privacy filter.** A sanitized commit is transmitted only after the
   audit succeeds; audit errors fail closed.
4. **Deterministic integration.** The server deduplicates semantic identities,
   applies dispositions without rewriting client text, and keeps the global
   experience out of executor prompts.
5. **Version validation.** A candidate is published only if the fixed
   population validation union does not regress.

## Run the offline demo

```bash
python -m pip install -e .
skillgit demo --output-dir outputs/demo
```

The command creates synthetic inputs inside the output directory, runs the
complete protocol, and writes:

```text
published_skill.md
global_experience.md
state.json
summary.json
evidence.jsonl
run_manifest.json
run_config.json
```

These are synthetic smoke-test results. They are not the paper's experimental
results.

## Relationship to the paper

The code implements the client/server roles, rule-level semantic commit,
two-stage payload privacy filter, global experience, disposition-based merge,
population validation gate, cosine edit budget, and two-consecutive-rejection
stopping rule from *SkillGit: Federated Skill Evolution via Version Control*.

The reference server uses deterministic disposition rules by default. This
choice makes merges reproducible and prevents a merge model from silently
rewriting a client's text. The `FederatedServer` merger is injectable for
research variants.
