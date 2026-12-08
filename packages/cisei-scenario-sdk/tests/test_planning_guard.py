"""Tests for direct planning access protection."""

import ast
import csv
import hashlib
import io
import tempfile
import unittest

from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from cisei_scenario_sdk import planning_guard as guard

from cisei_scenario_sdk.nodes_coordinates import (
    persist_coordinates,
)

from test_scenario_transaction import (
    INVENTORY,
    SCENARIO,
    CRS,
)


def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


class PlanningGuardTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.nodes = self.root / "nodes.csv"
        self.scenario = self.root / "scenario.toml"

        self.nodes.write_text(
            INVENTORY,
            encoding="utf-8",
        )

        self.scenario.write_text(
            SCENARIO,
            encoding="utf-8",
        )

    def resolve(self):
        persist_coordinates(
            self.nodes,
            CRS,
            expected_sha256=digest(self.nodes),
        )

    def require(self):
        return guard.require_planning_ready(
            self.root
        )

    def change_row(self, **changes):
        with self.nodes.open(
            encoding="utf-8",
            newline="",
        ) as handle:
            reader = csv.DictReader(handle)
            columns = reader.fieldnames
            rows = list(reader)

        rows[0].update(changes)

        with self.nodes.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=columns,
            )

            writer.writeheader()
            writer.writerows(rows)

    def test_PG01_resolved_project_accepted(self):
        self.resolve()

        before = {
            "nodes.csv": digest(self.nodes),
            "scenario.toml": digest(self.scenario),
        }

        result = self.require()

        self.assertTrue(result["planning_ready"])
        self.assertTrue(
            result["coordinates_persisted"]
        )

        self.assertEqual(
            result["rows_checked"],
            4,
        )

        self.assertEqual(
            result["files"],
            before,
        )

        self.assertEqual(
            digest(self.nodes),
            before["nodes.csv"],
        )

        self.assertEqual(
            digest(self.scenario),
            before["scenario.toml"],
        )

    def test_PG02_unresolved_inventory_rejected(self):
        original = self.nodes.read_bytes()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

        self.assertEqual(
            self.nodes.read_bytes(),
            original,
        )

    def test_PG03_inconsistent_coordinates_rejected(self):
        self.resolve()

        self.change_row(x="0", y="0")

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG04_partial_coordinates_rejected(self):
        self.resolve()

        self.change_row(x="")

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG05_pending_scenario_transaction(self):
        self.resolve()

        pending = self.root / ".scenario_transaction"
        pending.mkdir()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

        self.assertTrue(pending.is_dir())

    def test_PG06_pending_inventory_transaction(self):
        self.resolve()

        pending = self.root / ".nodes_transaction"
        pending.mkdir()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

        self.assertTrue(pending.is_dir())

    def test_PG07_missing_inventory(self):
        self.nodes.unlink()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG08_missing_scenario(self):
        self.scenario.unlink()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG09_undefined_device_profile(self):
        self.resolve()

        self.change_row(
            device_profile="undefined_profile"
        )

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG10_invalid_working_crs(self):
        self.resolve()

        self.scenario.write_text(
            SCENARIO.replace(
                CRS,
                "EPSG:4326",
            ),
            encoding="utf-8",
        )

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG11_symbolic_inventory_rejected(self):
        self.resolve()

        alternate = self.root / "alternate.csv"

        self.nodes.rename(alternate)

        self.nodes.symlink_to(alternate)

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG12_symbolic_pending_transaction(self):
        self.resolve()

        pending = self.root / ".scenario_transaction"

        pending.symlink_to(
            self.root / "nonexistent"
        )

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            self.require()

    def test_PG13_context_manager_accepts_valid_project(self):
        self.resolve()

        with guard.planning_access(
            self.root
        ) as report:

            self.assertTrue(
                report["planning_ready"]
            )

            self.assertTrue(
                (
                    self.root
                    / ".nodes_transaction.lock"
                ).is_file()
            )

    def test_PG14_context_manager_rejects_invalid_project(self):
        entered = False

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            with guard.planning_access(
                self.root
            ):
                entered = True

        self.assertFalse(entered)

    def load_build_candidates(self):
        source = (
            Path(guard.__file__).parent
            / "notebook_app"
            / "planning_app.py"
        )

        tree = ast.parse(
            source.read_text(encoding="utf-8")
        )

        functions = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node.name == "build_candidates"
        ]

        self.assertEqual(
            len(functions),
            1,
        )

        helper_names = {
            "_current_language",
            "_remember_view",
        }

        helpers = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in helper_names
        ]

        self.assertEqual(
            {node.name for node in helpers},
            helper_names,
        )

        helper_names = {
            "_current_language",
            "_remember_view",
        }

        helpers = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in helper_names
        ]

        self.assertEqual(
            {node.name for node in helpers},
            helper_names,
        )

        module = ast.Module(
            body=helpers + [functions[0]],
            type_ignores=[],
        )

        namespace = {
            "config": {
                "path": self.root,
                "planner": "cell",
                "primary_tech": "lorawan",
                "limit_m": 10000,
                "degree": None,
                "sector_aware": None,
                "geo_timeout": 120,
            },
            "geo": None,
            "WORKSPACE": self.root,
            "PlanningClient": Mock(),
            "PlanningProject": Mock(),
            "plot_network": Mock(),
            "_planner_views": {},
        }

        namespace[
            "PlanningProject"
        ].return_value.path = self.root

        exec(
            compile(
                module,
                str(source),
                "exec",
            ),
            namespace,
        )

        return namespace

    def test_PG15_invalid_project_never_contacts_sdk(self):
        namespace = self.load_build_candidates()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            namespace["build_candidates"]()

        namespace[
            "PlanningClient"
        ].assert_not_called()

        namespace[
            "PlanningProject"
        ].assert_not_called()

        namespace[
            "plot_network"
        ].assert_not_called()

    def test_PG16_valid_project_reaches_planning_sdk(self):
        self.resolve()

        namespace = self.load_build_candidates()

        with redirect_stdout(io.StringIO()):
            namespace["build_candidates"]()

        client = namespace[
            "PlanningClient"
        ]

        client.assert_called_once()

        client.return_value.open_project.assert_called_once()

        scenario = (
            client.return_value
            .open_project.return_value
        )

        scenario.build_candidate_edges.assert_called_once_with(
            planner="cell",
            primary_tech="lorawan",
            limit_m=10000,
        )

        namespace[
            "plot_network"
        ].assert_called_once()

        self.assertEqual(
            namespace["plot_network"].call_args.kwargs["language"],
            "pt",
        )

        self.assertIs(
            namespace["_planner_views"]["candidate_network"],
            namespace["plot_network"].return_value,
        )

        self.assertEqual(
            namespace["plot_network"].call_args.kwargs["language"],
            "pt",
        )

        self.assertIs(
            namespace["_planner_views"]["candidate_network"],
            namespace["plot_network"].return_value,
        )

    def test_PG17_pending_transaction_never_contacts_sdk(self):
        self.resolve()

        (
            self.root
            / ".scenario_transaction"
        ).mkdir()

        namespace = self.load_build_candidates()

        with self.assertRaises(
            guard.PlanningGuardError
        ):
            namespace["build_candidates"]()

        namespace[
            "PlanningClient"
        ].assert_not_called()


if __name__ == "__main__":
    unittest.main()
