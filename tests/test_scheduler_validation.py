from __future__ import annotations

import unittest

from skillgit.errors import ProtocolError
from skillgit.federation.scheduler import edit_budget, participant_count, participants_for_round
from skillgit.federation.validation import aggregate_validation, should_publish
from skillgit.protocol import ValidatorReport


class SchedulerTests(unittest.TestCase):
    def test_participant_count_uses_paper_floor_and_at_least_one(self) -> None:
        self.assertEqual(participant_count(10, 0.3), 3)
        self.assertEqual(participant_count(3, 0.67), 2)
        self.assertEqual(participant_count(10, 0.01), 1)

    def test_schedule_is_reproducible(self) -> None:
        clients = tuple(f"c{index}" for index in range(10))
        first = participants_for_round(clients, participation_rate=0.3, seed=7, round_index=4)
        second = participants_for_round(clients, participation_rate=0.3, seed=7, round_index=4)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 3)
        self.assertEqual(len(set(first)), 3)

    def test_cosine_budget_hits_endpoints(self) -> None:
        values = [
            edit_budget(index, max_rounds=8, start=4, end=2)
            for index in range(8)
        ]
        self.assertEqual(values[0], 4)
        self.assertEqual(values[-1], 2)
        self.assertTrue(all(2 <= value <= 4 for value in values))


class ValidationTests(unittest.TestCase):
    def test_aggregation_is_over_items_not_client_means(self) -> None:
        score = aggregate_validation(
            [
                ValidatorReport(client_id="small", item_count=1, success_count=1),
                ValidatorReport(client_id="large", item_count=9, success_count=0),
            ]
        )
        self.assertAlmostEqual(score.value, 0.1)
        self.assertEqual(score.item_count, 10)

    def test_duplicate_client_report_is_rejected(self) -> None:
        report = ValidatorReport(client_id="one", item_count=1, success_count=1)
        with self.assertRaises(ProtocolError):
            aggregate_validation([report, report])

    def test_gate_accepts_tie_with_tolerance(self) -> None:
        self.assertTrue(should_publish(0.9999999999995, 1.0, tolerance=1e-12))
        self.assertFalse(should_publish(0.9, 1.0, tolerance=1e-12))


if __name__ == "__main__":
    unittest.main()
