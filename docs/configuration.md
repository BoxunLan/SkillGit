# Configuration

SkillGit uses strict TOML. Unknown keys are errors. JSON is also accepted.
YAML is intentionally not silently interpreted by the dependency-free core.

## Example

```toml
[run]
name = "searchqa-experiment"
seed = 7
output_dir = "../outputs/searchqa"

[data]
train = "../data/searchqa/train.jsonl"
validation = "../data/searchqa/validation.jsonl"
test = "../data/searchqa/test.jsonl"
initial_skill = "../data/searchqa/seed_skill.md"
num_clients = 10
partition_key = "type"

[protocol]
max_rounds = 12
stop_after_consecutive_rejections = 2
participation_rate = 0.3
edit_budget_start = 4
edit_budget_end = 2
max_document_tokens = 4000
max_experience_entries = 120
privacy_max_attempts = 2
validation_tolerance = 0.000000000001
train_items_per_round = 8

[backend]
kind = "openai_compatible"
model = "MODEL_ID"
base_url = "https://provider.example/v1"
api_key_env = "SKILLGIT_API_KEY"
timeout_s = 60
max_retries = 2
temperature = 0.0
max_output_tokens = 2048
token_limit_field = "max_tokens"
privacy_mode = "model"
```

## Reference

| Key | Default | Meaning |
|---|---:|---|
| `run.name` | required | Human-readable run identity. |
| `run.seed` | `7` | Participation, partitioning, and sampling seed. |
| `run.output_dir` | required | Artifact and checkpoint directory. |
| `data.*` | required | JSONL train/validation/test and seed skill paths. |
| `data.num_clients` | required | Number of data owners. |
| `data.partition_key` | `type` | Metadata field for controlled non-IID partition. |
| `protocol.max_rounds` | `12` | Hard communication-round ceiling. |
| `protocol.stop_after_consecutive_rejections` | `2` | Rollback stopping rule. |
| `protocol.participation_rate` | `0.3` | Fraction sampled without replacement per round. |
| `protocol.edit_budget_start` | `4` | Maximum edits per client in round zero. |
| `protocol.edit_budget_end` | `2` | Cosine-schedule endpoint. |
| `protocol.max_document_tokens` | `4000` | Estimated token ceiling for a candidate. |
| `protocol.max_experience_entries` | `120` | Global experience cap. |
| `protocol.privacy_max_attempts` | `2` | Sanitize/audit retry cap. |
| `protocol.validation_tolerance` | `1e-12` | Tie tolerance for publication. |
| `protocol.train_items_per_round` | `8` | Deterministic private exposure per client. |
| `backend.kind` | `demo` | `demo` or `openai_compatible`. |
| `backend.privacy_mode` | `literal` | `literal` or model-backed `model`. |
| `backend.token_limit_field` | `max_tokens` | Use `max_completion_tokens` for endpoints/models that require it. |

Remote authenticated endpoints must use HTTPS. Plain HTTP is accepted only for
loopback model servers.

All relative paths resolve against the configuration file, not the current
working directory.
