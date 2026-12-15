import unittest

import test_poles_inventory_approval as fixtures

from cisei_scenario_sdk.scenario_session import (
    ScenarioSession,
)

from cisei_scenario_sdk.planning_guard import (
    PlanningGuardError,
    require_planning_ready,
)

from cisei_scenario_sdk.project_planner import (
    ProjectPlannerError,
    save_project_planner,
)

from cisei_scenario_sdk.poles_inventory_approval import (
    PolesApprovalError,
)


class TestPolesTransactionGuards(unittest.TestCase):

    def setUp(self):

        fixture = fixtures.TestPolesInventoryApproval()
        fixture.setUp()

        self.addCleanup(fixture.doCleanups)

        self.fixture = fixture
        self.project = fixture.project

        self.session = ScenarioSession(self.project)

        self.journal = (
            self.project / ".poles_transaction"
        )

        self.journal.mkdir()

    def test_PG01_block_new_proposal(self):

        with self.assertRaises(PolesApprovalError):
            self.fixture.prepare()

    def test_PG02_block_planner_metadata(self):

        with self.assertRaises(ProjectPlannerError):
            save_project_planner(
                self.project,
                "mesh",
            )

    def test_PG03_block_scenario_validation(self):

        result = self.session.validate()

        self.assertFalse(result.valid)

        self.assertTrue(
            any(
                "Pending pole transaction" in error
                for error in result.errors
            )
        )

    def test_PG04_block_scenario_confirmation(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Pending pole transaction",
        ):
            self.session.confirm()

        self.assertFalse(self.session.confirmed)

    def test_PG05_block_planning(self):

        with self.assertRaisesRegex(
            PlanningGuardError,
            "poles_transaction",
        ):
            require_planning_ready(self.project)

    def test_PG06_preserve_original_nodes(self):

        nodes = self.project / "nodes.csv"

        before = (
            nodes.read_bytes(),
            nodes.stat().st_ino,
        )

        self.session.validate()

        with self.assertRaises(RuntimeError):
            self.session.confirm()

        after = (
            nodes.read_bytes(),
            nodes.stat().st_ino,
        )

        self.assertEqual(before, after)
        self.assertTrue(self.journal.is_dir())

    def test_PG07_block_dangling_journal_symlink(self):

        self.journal.rmdir()

        self.journal.symlink_to(
            self.project / "nonexistent_transaction"
        )

        result = self.session.validate()

        self.assertTrue(
            any(
                "Pending pole transaction" in error
                for error in result.errors
            )
        )

        with self.assertRaises(RuntimeError):
            self.session.confirm()

    def test_PG08_proposal_after_journal_removed(self):

        self.journal.rmdir()

        proposal = self.fixture.prepare()

        self.assertEqual(
            proposal.preview.row_count,
            2,
        )


if __name__ == "__main__":
    unittest.main()
