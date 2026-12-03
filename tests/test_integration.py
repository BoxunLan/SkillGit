from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from skillgit.config import load_config
from skillgit.errors import WorkspaceError
from skillgit.runtime import build_trainer, evaluate_tasks, load_run_data

ROOT = Path(__file__).resolve().parents[1]


class EndToEndTests(unittest.TestCase):
    def test_offline_training_improves_and_resumes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            output = temporary / "run"
            config_path = temporary / "demo.toml"
            for source, filename in (
                (ROOT / "examples/data/train.jsonl", "train.jsonl"),
                (ROOT / "examples/data/validation.jsonl", "validation.jsonl"),
                (ROOT / "examples/data/test.jsonl", "test.jsonl"),
                (ROOT / "examples/skill.md", "skill.md"),
            ):
                shutil.copyfile(source, temporary / filename)
            config_path.write_text(
                f"""
[run]
name = "integration"
seed = 7
output_dir = "{output.as_posix()}"

[data]
train = "{(temporary / 'train.jsonl').as_posix()}"
validation = "{(temporary / 'validation.jsonl').as_posix()}"
test = "{(temporary / 'test.jsonl').as_posix()}"
initial_skill = "{(temporary / 'skill.md').as_posix()}"
num_clients = 3
partition_key = "type"

[protocol]
max_rounds = 4
stop_after_consecutive_rejections = 2
participation_rate = 0.67
edit_budget_start = 4
edit_budget_end = 2
max_document_tokens = 4000
max_experience_entries = 120
privacy_max_attempts = 2
validation_tolerance = 0.000000000001
train_items_per_round = 6

[backend]
kind = "demo"
model = "deterministic"
privacy_mode = "literal"
""".strip()
                + "\n",
                encoding="utf-8",
            )
            config = load_config(config_path)
            first = build_trainer(config).run()
            self.assertGreater(first.current_score, first.initial_score)
            self.assertGreaterEqual(first.current_score, 0.99)
            self.assertTrue(first.history)
            self.assertIn("## RULE:addition", first.document.text)
            self.assertTrue((output / "state.json").exists())
            self.assertTrue((output / "evidence.jsonl").exists())
            self.assertTrue((output / "published_skill.md").exists())

            data = load_run_data(config)
            test_result = evaluate_tasks(config, document=first.document, tasks=data.test)
            self.assertEqual(test_result["score"], 1.0)
            self.assertEqual(test_result["item_count"], 12)

            resumed = build_trainer(config).run()
            self.assertEqual(resumed.history, first.history)
            self.assertEqual(resumed.document.hash, first.document.hash)
            state = json.loads((output / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["document_hash"], first.document.hash)

            with (temporary / "validation.jsonl").open("a", encoding="utf-8") as stream:
                stream.write("\n")
            with self.assertRaisesRegex(WorkspaceError, "input files changed"):
                build_trainer(config).run()


if __name__ == "__main__":
    unittest.main()
