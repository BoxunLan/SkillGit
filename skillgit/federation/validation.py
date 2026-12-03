"""Population-level validation aggregation and publication-gate logic."""

from __future__ import annotations

from skillgit.errors import ProtocolError
from skillgit.protocol import PopulationScore, ValidatorReport


def aggregate_validation(reports: list[ValidatorReport] | tuple[ValidatorReport, ...]) -> PopulationScore:
    if not reports:
        raise ProtocolError("at least one client validation report is required")
    client_ids = [report.client_id for report in reports]
    if len(client_ids) != len(set(client_ids)):
        raise ProtocolError("validation reports must contain one row per client")
    item_count = sum(report.item_count for report in reports)
    success_count = sum(report.success_count for report in reports)
    return PopulationScore(
        success_count=success_count,
        item_count=item_count,
        client_reports=tuple(reports),
    )


def should_publish(
    candidate_score: float,
    current_score: float,
    *,
    tolerance: float,
) -> bool:
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")
    return candidate_score + tolerance >= current_score
