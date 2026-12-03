# Benchmarks and evaluators

The core accepts JSONL tasks:

```json
{"id":"unique-id","prompt":"task text","expected":"reference answer","metadata":{"type":"question-type"}}
```

Requirements:

- IDs are unique within and disjoint across train, validation, and test.
- `prompt` and `expected` are non-empty.
- `metadata` is a JSON object.
- `metadata.type` is used by the default controlled non-IID partitioner.
- Explicit private literals can be listed in `metadata.private_values`.

## Splits

SkillGit partitions train and each client's validation slice with separate
seeded non-IID assignments. The validation union is fixed after construction.
The test file remains sealed during training.

## Shipped evaluator

`ExactMatchEvaluator` extracts the last `<answer>` block and applies light
normalization for whitespace, punctuation, simple numeric forms, and single
multiple-choice labels. It is suitable for the demo and simple QA integration.

The paper's SearchQA, LiveMath, and DocVQA measurements use dataset-specific
evaluators. Integrators should provide the evaluator used for their benchmark
rather than treating generic exact match as equivalent.

## Common benchmark mapping

| Paper benchmark | Task family | Evaluator integration |
|---|---|---|
| SearchQA | Open-domain QA | Dataset exact-match/F1 plus the paper's retrieval executor. |
| LiveMath | Multiple-choice math | Choice extraction and label matching. |
| DocVQA | Document VQA | ANLS or the corpus-provided scorer. |

The protocol layer is benchmark-independent. Dataset-specific tool use and
scoring belong in the execution/evaluation adapter layer.
