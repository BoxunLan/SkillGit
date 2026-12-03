from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from skillgit.cli import main
from skillgit.config import load_config
from skillgit.errors import ConfigurationError

ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def test_demo_configuration_resolves_relative_paths(self) -> None:
        config = load_config(ROOT / "configs" / "demo.toml")
        self.assertEqual(config.run.name, "synthetic-demo")
        self.assertTrue(config.data.train.is_absolute())
        self.assertEqual(config.backend.kind, "demo")

    def test_unknown_key_is_rejected(self) -> None:
        text = (ROOT / "configs" / "demo.toml").read_text(encoding="utf-8")
        text = text.replace('name = "synthetic-demo"', 'name = "synthetic-demo"\nunknown = 1')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.toml"
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ConfigurationError, "unknown key"):
                load_config(path)

    def test_invalid_participation_is_rejected(self) -> None:
        text = (ROOT / "configs" / "demo.toml").read_text(encoding="utf-8")
        text = text.replace("participation_rate = 0.67", "participation_rate = 0.0")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.toml"
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ConfigurationError):
                load_config(path)


class CliTests(unittest.TestCase):
    def test_check_config_returns_success(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(
                [
                    "check-config",
                    "--config",
                    str(ROOT / "configs" / "demo.toml"),
                    "--require-data",
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("[PASS] dataset-integrity", output.getvalue())

    def test_missing_config_returns_usage_error(self) -> None:
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            code = main(["check-config", "--config", "does-not-exist.toml"])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", error.getvalue())


if __name__ == "__main__":
    unittest.main()
