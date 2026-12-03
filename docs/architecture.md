# Architecture

```text
client i                                 server
────────                                  ──────
private train D_i
private valid V_i
private values Q_i
    │
    ├─ Executor E(d, task)
    ├─ local score feedback
    ├─ Optimizer O(evidence, e)
    ├─ commit c_i
    ├─ Sanitizer S(c_i)
    ├─ Auditor A(c_i, Q_i) ── pass only ──► verify identities
                                               │
                                      deduplicate edits
                                               │
                                     update experience e
                                               │
                                      apply dispositions
                                               │
                                      candidate d~
                                               │
        fixed validation union V_1...V_n ◄─────┤
        client reports only score counts ─────►│
                                               │
                                 accept or roll back
```

## Modules

| Module | Responsibility |
|---|---|
| `skillgit.skill` | Parse named rules and apply deterministic edits. |
| `skillgit.protocol` | Immutable commit, experience, disposition, and result records. |
| `skillgit.privacy` | Sanitization, fail-closed audit, retry policy. |
| `skillgit.merge` | Semantic deduplication and conflict-safe dispositions. |
| `skillgit.federation.client` | Local execution, proposal, filtering, and validation. |
| `skillgit.federation.server` | Experience update, merge, gate, and stopping. |
| `skillgit.federation.engine` | Participation schedule and checkpointed loop. |
| `skillgit.backends` | Transport adapters; the shipped real backend uses Chat Completions. |
| `skillgit.agents` | Prompt-based executor, optimizer, sanitizer, and auditor. |

## Data flow

The executor receives only the published skill and one task. Local validation
scoring is used for optimizer evidence, but expected answers are not included
in the optimizer prompt.

A commit carries only:

- parent document hash;
- client id and private-slice hash;
- round number;
- named-rule edits;
- sanitized local experience.

It never carries raw task records, expected answers, full trajectories, or the
private-value set.

## Determinism

- Client participation is reproduced from `(seed, round)`.
- The edit budget is a cosine schedule from configured start to end.
- Merge order is sorted by semantic and provenance hashes.
- Reproduced edits are deduplicated by their semantic identity.
- Conflicting replacements are rejected rather than last-write-wins.
- Checkpoints serialize the complete protocol state.

Model inference is not assumed deterministic; the records and merges around it
are deterministic.
