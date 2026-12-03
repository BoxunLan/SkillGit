# Protocol

## Named rules

SkillGit uses an explicit Markdown convention:

```markdown
## RULE:answer-format
Return exactly one `<answer>...</answer>` block.

## RULE:retrieval
Verify the retrieved entity before answering.
```

Rule identifiers are stable across revisions.

## Edit operations

- `append`: `target` is a new rule name and `content` is only the new body.
- `insert-after`: `target` is an existing rule and `content` is one complete
  `## RULE:name` block.
- `replace`: `target` is an existing rule and `content` replaces only its body.

The server never generates or paraphrases rule text. It applies the exact text
submitted by a client.

## Commit identity

Each edit has a canonical semantic key:

```text
H(parent_document_hash, normalized_operation, normalized_target,
  normalized_revision_content)
```

The provenance identifier is separate:

```text
H(parent_document_hash, client_id, private_slice_hash, round,
  canonical_commit_payload_hash)
```

Semantic identity enables exact cross-client deduplication. Provenance retains
authorship and audit context.

## Dispositions

Every submitted edit receives one result:

| Disposition | Meaning |
|---|---|
| `keep` | New, structurally valid edit applied in deterministic order. |
| `deduplicate` | Semantically identical to an edit already kept. |
| `promote` | Reserved for a merger that identifies a shared-rule promotion. |
| `reject` | Invalid syntax, stale parent, or target conflict. |

The deterministic reference merger never chooses `promote`; a custom merger
may use it when it has an explicit, auditable promotion rule.

## Experience

Global experience contains typed entries such as `failure-pattern`,
`local-summary`, and `rejected-revision`. It is deduplicated, capped, and
rendered only for optimizer and merge context.

## Publication gate

For candidate `d~`, every client evaluates the same private validation split it
used before evolution. The server aggregates raw success and item counts:

```text
s(d~) = sum_i successes_i / sum_i items_i
```

Candidate publication uses:

```text
accept(d~) = s(d~) + tolerance >= s(d)
```

The tolerance is small and explicit; it absorbs floating-point noise while
assuming a non-decreasing contract. A rejected candidate is discarded and the
previous document is retained.

Evolution stops after two consecutive rejected candidates by default. The
convergence round is the last accepted round.
