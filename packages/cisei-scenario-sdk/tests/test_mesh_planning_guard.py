import csv
import hashlib
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from cisei_scenario_sdk.scenario_builder import ScenarioBuilder
from cisei_scenario_sdk.planning_guard import (
    PlanningGuardError,
    require_planning_ready,
    planning_access,
)
from cisei_scenario_sdk import planning_guard
from cisei_scenario_sdk.nodes_coordinates import resolve_coordinates


class TestMeshPlanningGuard(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.project = Path(self.tmp.name)
        self.nodes = self.project / "nodes.csv"
        self.poles = self.project / "poles.csv"
        self.scenario = self.project / "scenario.toml"

        self.spec = {
            "scenario": {
                "working_crs": "EPSG:31982",
            },
            "antennas": {
                "omni": {
                    "kind": "omni",
                    "height_m": 7.0,
                    "gain_dbi": 3.0,
                },
            },
            "interfaces": {
                "mesh_radio": {
                    "tech": "mesh",
                    "freq_mhz": 900.0,
                    "tx_power_dbm": 30.0,
                    "antenna_id": "omni",
                    "can_relay": True,
                },
                "mesh_leaf": {
                    "tech": "mesh",
                    "freq_mhz": 900.0,
                    "tx_power_dbm": 30.0,
                    "antenna_id": "omni",
                    "can_relay": False,
                },
                "wisun_radio": {
                    "tech": "wisun",
                    "freq_mhz": 915.0,
                    "tx_power_dbm": 23.0,
                    "antenna_id": "omni",
                    "can_relay": True,
                },
            },
            "devices": {
                "mesh_node": {
                    "connected": False,
                    "can_route": True,
                    "interfaces": ["mesh_radio"],
                },
                "mesh_terminal": {
                    "connected": False,
                    "can_route": False,
                    "interfaces": ["mesh_leaf"],
                },
                "wisun_node": {
                    "connected": False,
                    "can_route": True,
                    "interfaces": ["wisun_radio"],
                },
            },
            "metrics": {
                "mesh": {"spec": "default"},
            },
            "instances": {
                "source": "nodes.csv",
                "format": "csv",
                "profile_column": "device_profile",
            },
            "mesh": {
                "max_repeaters": 5,
                "max_candidates": 5,
                "segment_threshold": 2.0,
                "search_heuristic": "sector_band",
                "search_midpoint": True,
                "poles": {
                    "source": "poles.csv",
                    "format": "csv",
                    "profile_column": "device_profile",
                },
                "network": {
                    "parent_candidates": 3,
                    "corridor_m": 1500.0,
                    "final_degree": 3,
                },
            },
        }

        self.rows = [
            {
                "site_id": "access",
                "device_profile": "mesh_node",
                "kind": "cell",
                "lat": -25.4277,
                "lon": -49.2655,
                "x": "",
                "y": "",
                "mount_height_m": 7.0,
                "connected": True,
                "can_route": True,
                "rank": 0.0,
            },
            {
                "site_id": "terminal",
                "device_profile": "mesh_terminal",
                "kind": "leaf",
                "lat": -25.4327,
                "lon": -49.3392,
                "x": "",
                "y": "",
                "mount_height_m": 7.0,
                "connected": False,
                "can_route": False,
                "rank": "inf",
            },
        ]

        self.pole_rows = [
            {
                "pole_id": "pole01",
                "device_profile": "mesh_node",
                "lat": -25.4253,
                "lon": -49.2921,
                "mount_height_m": 7.0,
            },
            {
                "pole_id": "pole02",
                "device_profile": "wisun_node",
                "lat": -25.4351,
                "lon": -49.3177,
                "mount_height_m": 7.0,
            },
        ]

        self.write_nodes()
        self.write_poles()
        self.write_scenario()

    def write_nodes(self):
        rows = NodesCompiler.validate_rows(self.rows)

        rows = resolve_coordinates(
            rows,
            "EPSG:31982",
        )

        with self.nodes.open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=NodesCompiler.COLUMNS,
            )
            writer.writeheader()
            writer.writerows(rows)

    def write_poles(self):
        with self.poles.open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=(
                    "pole_id",
                    "device_profile",
                    "lat",
                    "lon",
                    "mount_height_m",
                ),
            )
            writer.writeheader()
            writer.writerows(self.pole_rows)

    def write_scenario(self):
        builder = ScenarioBuilder()
        builder.replace(self.spec)

        text = builder.generate_toml(
            require_confirmation=False,
        )

        self.scenario.write_text(
            text, encoding="utf-8"
        )

    def hashes(self):
        return {
            path.name: hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in (
                self.nodes,
                self.poles,
                self.scenario,
            )
        }

    def test_MG01_valid_mesh(self):
        report = require_planning_ready(self.project)

        self.assertTrue(report["planning_ready"])
        self.assertEqual(report["rows_checked"], 2)
        self.assertTrue(report["coordinates_persisted"])
        self.assertEqual(report["files"], self.hashes())

    def test_MG02_auxiliary_technology_without_metric(self):
        self.assertNotIn("wisun", self.spec["metrics"])

        report = require_planning_ready(self.project)

        self.assertTrue(report["planning_ready"])

    def test_MG03_missing_original_technology_metric(self):
        self.rows[1]["device_profile"] = "wisun_node"
        self.write_nodes()

        with self.assertRaisesRegex(
            PlanningGuardError, "metrics.wisun"
        ):
            require_planning_ready(self.project)

    def test_MG04_missing_poles(self):
        self.poles.unlink()

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG05_empty_poles(self):
        self.pole_rows.clear()
        self.write_poles()

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG06_pole_node_collision(self):
        self.pole_rows[0]["pole_id"] = "access"
        self.write_poles()

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG07_unknown_pole_profile(self):
        self.pole_rows[0]["device_profile"] = "unknown"
        self.write_poles()

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG08_poles_symlink(self):
        target = self.project / "external.csv"
        self.poles.rename(target)
        self.poles.symlink_to(target)

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG09_pending_nodes_transaction(self):
        (self.project / ".nodes_transaction").mkdir()

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG10_pending_scenario_transaction(self):
        (self.project / ".scenario_transaction").mkdir()

        with self.assertRaises(PlanningGuardError):
            require_planning_ready(self.project)

    def test_MG11_poles_changed_during_validation(self):
        original = planning_guard._validate_pair

        def validate_and_change(project):
            count = original(project)
            self.pole_rows[0]["mount_height_m"] = 9.0
            self.write_poles()
            return count

        with patch.object(
            planning_guard,
            "_validate_pair",
            side_effect=validate_and_change,
        ):
            with self.assertRaisesRegex(
                PlanningGuardError,
                "alterado durante a validacao: poles.csv",
            ):
                require_planning_ready(self.project)

    def test_MG12_conventional_without_poles(self):
        del self.spec["mesh"]
        del self.spec["interfaces"]["wisun_radio"]
        del self.spec["devices"]["wisun_node"]

        self.write_scenario()
        self.poles.unlink()

        report = require_planning_ready(self.project)

        self.assertTrue(report["planning_ready"])
        self.assertEqual(
            set(report["files"]),
            {"nodes.csv", "scenario.toml"},
        )

    def test_MG13_preserve_original_artifacts(self):
        before = self.hashes()

        require_planning_ready(self.project)

        self.assertEqual(before, self.hashes())

    def test_MG14_planning_access(self):
        before = self.hashes()

        with planning_access(self.project) as report:
            self.assertTrue(report["planning_ready"])
            self.assertEqual(report["files"], before)

        self.assertEqual(before, self.hashes())


if __name__ == "__main__":
    unittest.main()
