"""Deterministic, network-free agents for the repository smoke demo."""

from __future__ import annotations

import re

from skillgit.agents import CommitProposal, Execution
from skillgit.datasets import Task
from skillgit.protocol import ExecutionEvidence, GlobalExperience, LocalExperience, build_edit
from skillgit.skill import SkillDocument

_ARITHMETIC = re.compile(r"^\s*(-?\d+)\s*([+\-*])\s*(-?\d+)\s*[?.]?\s*$")
_TYPE_TO_RULE = {
    "addition": ("addition", "When the task asks to add two integers, compute the sum and return only the integer."),
    "subtraction": (
        "subtraction",
        "When the task asks to subtract the second integer from the first, compute the difference and return only the integer.",
    ),
    "multiplication": (
        "multiplication",
        "When the task asks to multiply two integers, compute the product and return only the integer.",
    ),
}


class DemoExecutor:
    def execute(self, document: SkillDocument, task: Task) -> Execution:
        match = _ARITHMETIC.fullmatch(task.prompt)
        if not match:
            return Execution(task_id=task.task_id, prompt=task.prompt, response="<answer>unknown</answer>")
        left, operator, right = match.groups()
        task_type = {
            "+": "addition",
            "-": "subtraction",
            "*": "multiplication",
        }[operator]
        rule_id, _ = _TYPE_TO_RULE[task_type]
        if not document.has_rule(rule_id):
            return Execution(task_id=task.task_id, prompt=task.prompt, response=f"<answer>{left}</answer>")
        left_value = int(left)
        right_value = int(right)
        value = {
            "+": left_value + right_value,
            "-": left_value - right_value,
            "*": left_value * right_value,
        }[operator]
        return Execution(task_id=task.task_id, prompt=task.prompt, response=f"<answer>{value}</answer>")


class DemoOptimizer:
    def propose(
        self,
        document: SkillDocument,
        experience: GlobalExperience,
        evidence: list[ExecutionEvidence] | tuple[ExecutionEvidence, ...],
        *,
        edit_budget: int,
        max_document_tokens: int,
        round_index: int,
    ) -> CommitProposal:
        failed_types = {
            str(item.prompt).split()[0]
            for item in evidence
            if not item.success
        }
        del failed_types
        observed: set[str] = set()
        for item in evidence:
            if item.success:
                continue
            match = _ARITHMETIC.fullmatch(item.prompt)
            if not match:
                continue
            task_type = {"+": "addition", "-": "subtraction", "*": "multiplication"}[match.group(2)]
            if task_type in observed:
                continue
            rule_id, body = _TYPE_TO_RULE[task_type]
            if document.has_rule(rule_id):
                continue
            observed.add(task_type)
            if len(observed) >= edit_budget:
                break
        edits = tuple(
            build_edit(
                operation="append",
                target=rule_id,
                content=body,
                evidence=[f"incorrect arithmetic trajectory for type {task_type}"],
            )
            for task_type in sorted(observed, key=list(_TYPE_TO_RULE).index)
            for rule_id, body in [_TYPE_TO_RULE[task_type]]
        )
        failures = sorted(
            {
                f"Incorrect {task_type} tasks require a reusable arithmetic rule."
                for item in evidence
                if not item.success
                for match in [_ARITHMETIC.fullmatch(item.prompt)]
                if match
                for task_type in [
                    {"+": "addition", "-": "subtraction", "*": "multiplication"}[match.group(2)]
                ]
            }
        )
        experience_value = LocalExperience(
            summary=(
                f"Observed {sum(not item.success for item in evidence)} failures "
                f"in local round {round_index}."
            ),
            failure_patterns=tuple(failures),
            expected_effect=(
                "Apply explicit arithmetic procedures before producing the final answer."
                if edits
                else "No additional rule was supported by this round."
            ),
        )
        return CommitProposal(edits=edits, experience=experience_value)
