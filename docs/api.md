# Python API

## Load a run

```python
from skillgit import load_config
from skillgit.runtime import build_trainer

config = load_config("configs/demo.toml")
state = build_trainer(config).run()
print(state.current_score, state.document.hash)
```

## Build a commit

```python
from skillgit import Commit, LocalExperience, SkillDocument
from skillgit.protocol import build_edit

document = SkillDocument("## RULE:answer\nOld body.\n")
edit = build_edit(
    operation="replace",
    target="answer",
    content="Return one final answer.",
    evidence=["incorrect answer format"],
)
commit = Commit.create(
    parent_hash=document.hash,
    client_id="client-01",
    dataset_hash="hash-of-private-slice",
    round_index=0,
    edits=[edit],
    experience=LocalExperience(
        summary="Output format caused failures.",
        failure_patterns=("Missing final answer block",),
    ),
)
commit.verify()
```

## Merge

```python
from skillgit.merge import DispositionMerger

application = DispositionMerger().merge(document, [commit])
print(application.document)
for record in application.dispositions:
    print(record.disposition, record.reason)
```

## Public exports

The top-level package exports protocol records, config loading, tasks, and skill
documents. Federation components are available from
`skillgit.federation`.
