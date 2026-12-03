"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from skillgit import __version__
from skillgit.config import config_health, load_config
from skillgit.demo_assets import create_demo_config
from skillgit.errors import SkillGitError
from skillgit.runtime import (
    build_trainer,
    evaluate_tasks,
    evaluate_validation_union,
    load_run_data,
)
from skillgit.skill import SkillDocument
from skillgit.utils import write_json


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillgit",
        description="Federated skill evolution through versioned semantic commits.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    train = subparsers.add_parser("train", help="run or resume a federated training job")
    train.add_argument("--config", required=True, type=Path)

    evaluate = subparsers.add_parser("eval", help="evaluate a frozen skill on one split")
    evaluate.add_argument("--config", required=True, type=Path)
    evaluate.add_argument("--skill", required=True, type=Path)
    evaluate.add_argument("--split", choices=("validation", "test"), default="test")
    evaluate.add_argument("--output", type=Path, default=None)

    check = subparsers.add_parser(
        "check-config",
        help="validate configuration, paths, credentials, and split integrity",
    )
    check.add_argument("--config", required=True, type=Path)
    check.add_argument("--require-data", action="store_true")
    check.add_argument("--json", action="store_true")

    demo = subparsers.add_parser("demo", help="run the synthetic no-network demonstration")
    demo.add_argument(
        "--config",
        type=Path,
        default=None,
        help="optional checked-in config; omitted creates a self-contained demo",
    )
    demo.add_argument("--output-dir", type=Path, default=None)
    return parser


def _run_train(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    state = build_trainer(config).run()
    print(
        f"SkillGit {state.status}: rounds={len(state.history)} "
        f"validation={state.current_score:.4f} "
        f"document={state.document.hash[:12]}"
    )
    print(f"Artifacts: {config.run.output_dir}")
    return 0


def _run_eval(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    document = SkillDocument.from_file(str(args.skill))
    if args.split == "validation":
        result = evaluate_validation_union(config, document=document)
    else:
        data = load_run_data(config)
        result = evaluate_tasks(config, document=document, tasks=data.test)
    if args.output:
        write_json(args.output, result)
        print(f"Wrote evaluation to {args.output}")
    print(
        f"{args.split}: {result['success_count']}/{result['item_count']} "
        f"score={float(result['score']):.4f} document={document.hash[:12]}"
    )
    return 0


def _run_check(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    health = config_health(config, require_data=args.require_data)
    if args.json:
        print(json.dumps(health, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for check in health["checks"]:
            marker = "PASS" if check["ok"] else "FAIL"
            print(f"[{marker}] {check['name']}: {check['detail']}")
    return 0 if health["ok"] else 1


def _run_demo(args: argparse.Namespace) -> int:
    if args.config is None:
        config = create_demo_config(args.output_dir or Path("outputs/demo"))
    else:
        config = load_config(args.config)
        if args.output_dir is not None:
            # Reconstruct the small mutable slice needed by this convenience
            # command without weakening the public config type.
            from dataclasses import replace

            config = replace(
                config,
                run=replace(config.run, output_dir=args.output_dir.resolve()),
            )
    state = build_trainer(config).run()
    print(
        f"SkillGit demo {state.status}: rounds={len(state.history)} "
        f"validation={state.current_score:.4f} "
        f"document={state.document.hash[:12]}"
    )
    print(f"Artifacts: {config.run.output_dir}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "train":
            return _run_train(args)
        if args.command == "eval":
            return _run_eval(args)
        if args.command == "check-config":
            return _run_check(args)
        if args.command == "demo":
            return _run_demo(args)
        parser.error(f"unknown command: {args.command}")
    except (SkillGitError, OSError, ValueError) as exc:
        print(f"skillgit: error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
