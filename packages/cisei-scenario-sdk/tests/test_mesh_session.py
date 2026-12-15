import csv
import hashlib
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from cisei_scenario_sdk.scenario_session import ScenarioSession


class TestMeshSession(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.project = Path(self.tmp.name)
        self.nodes = self.project / "nodes.csv"
        self.poles = self.project / "poles.csv"

        rows = [
            {
                "site_id": "access",
                "device_profile": "mesh_node",
                "kind": "cell",
                "lat": -25.42,
                "lon": -49.26,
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
                "lat": -25.43,
                "lon": -49.33,
                "x": "",
                "y": "",
                "mount_height_m": 7.0,
                "connected": False,
                "can_route": False,
                "rank": "inf",
            },
        ]

        rows = NodesCompiler.validate_rows(rows)

        with self.nodes.open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=NodesCompiler.COLUMNS,
            )
            writer.writeheader()
            writer.writerows(rows)

        self.write_poles([
            ["pole01", "mesh_node", -25.42, -49.29, 7.0],
            ["pole02", "wisun_node", -25.42, -49.30, 7.0],
        ])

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
                    "can_route": False,
                    "interfaces": ["mesh_leaf"],
                },
                "wisun_node": {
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

        self.session = ScenarioSession(self.project)

        # Isola a validacao deterministica da dependencia
        # externa do Planning SDK. A integracao real com
        # o SDK oficial foi testada separadamente.
        patcher = patch.object(
            self.session,
            "_validate_generated_toml",
            return_value=self.spec,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_poles(self, rows):
        with self.poles.open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "pole_id",
                "device_profile",
                "lat",
                "lon",
                "mount_height_m",
            ])
            writer.writerows(rows)

    def assert_invalid(self):
        result = self.session.replace(self.spec)
        self.assertFalse(result.valid)
        self.assertFalse(result.complete)
        self.assertTrue(result.errors)
        return result

    def test_MS01_valid_mesh(self):
        result = self.session.replace(self.spec)
        self.assertTrue(result.valid, result.errors)
        self.assertTrue(result.complete, result.missing)

    def test_MS02_auxiliary_technology(self):
        result = self.session.replace(self.spec)
        self.assertTrue(result.valid, result.errors)
        self.assertNotIn(
            "wisun", self.session.builder.spec["metrics"]
        )

    def test_MS03_missing_required_metric(self):
        self.spec["metrics"] = {
            "wisun": {"spec": "default"},
        }
        result = self.assert_invalid()
        self.assertIn(
            "metrics.mesh", " ".join(result.errors)
        )

    def test_MS04_missing_poles(self):
        self.poles.unlink()
        self.assert_invalid()

    def test_MS05_empty_poles(self):
        self.write_poles([])
        self.assert_invalid()

    def test_MS06_node_collision(self):
        self.write_poles([
            ["access", "mesh_node", -25.42, -49.29, 7.0],
        ])
        self.assert_invalid()

    def test_MS07_unknown_profile(self):
        self.write_poles([
            ["pole01", "unknown", -25.42, -49.29, 7.0],
        ])
        self.assert_invalid()

    def test_MS08_invalid_mesh_parameter(self):
        self.spec["mesh"]["max_repeaters"] = 100
        self.assert_invalid()

    def test_MS09_confirmation(self):
        result = self.session.replace(self.spec)
        self.assertTrue(result.complete, result.errors)
        self.session.confirm()
        self.assertTrue(self.session.confirmed)

    def test_MS10_invalid_confirmation(self):
        self.poles.unlink()
        self.assert_invalid()

        with self.assertRaises((ValueError, RuntimeError)):
            self.session.confirm()

        self.assertFalse(self.session.confirmed)

    def test_MS11_update_invalidates_confirmation(self):
        self.session.replace(self.spec)
        self.session.confirm()
        self.assertTrue(self.session.confirmed)

        self.session.update({
            "mesh": {"max_repeaters": 6},
        })

        self.assertFalse(self.session.confirmed)

    def test_MS12_preserve_original_files(self):
        def snapshot():
            return {
                path.name: hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
                for path in (self.nodes, self.poles)
            }

        before = snapshot()

        self.session.replace(self.spec)
        self.session.confirm()
        self.session.generate_toml()

        self.assertEqual(before, snapshot())
        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )


    def confirm_mesh(self):
        result = self.session.replace(self.spec)
        self.assertTrue(result.complete, result.errors)
        self.session.confirm()
        self.assertTrue(self.session.confirmed)

    def change_poles(self):
        self.write_poles([
            ["pole01", "mesh_node", -25.42, -49.29, 9.0],
            ["pole02", "wisun_node", -25.42, -49.30, 7.0],
        ])

    def change_nodes(self):
        with self.nodes.open(
            encoding="utf-8", newline=""
        ) as handle:
            rows = list(csv.DictReader(handle))

        rows[0]["mount_height_m"] = "9.0"
        rows = NodesCompiler.validate_rows(rows)

        with self.nodes.open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=NodesCompiler.COLUMNS,
            )
            writer.writeheader()
            writer.writerows(rows)

    def test_MS13_unchanged_confirmation(self):
        self.confirm_mesh()

        before = dict(self.session._mesh_confirmation)

        self.session.generate_toml()

        self.assertTrue(self.session.confirmed)
        self.assertEqual(
            before, self.session._mesh_confirmation
        )

    def test_MS14_changed_nodes(self):
        self.confirm_mesh()
        self.change_nodes()

        self.assertFalse(self.session.confirmed)
        self.assertFalse(self.session.builder.confirmed)

    def test_MS15_changed_poles(self):
        self.confirm_mesh()
        self.change_poles()

        self.assertFalse(self.session.confirmed)
        self.assertFalse(self.session.builder.confirmed)

    def test_MS16_changed_specification(self):
        self.confirm_mesh()

        self.session.builder.spec["mesh"]["max_repeaters"] = 6

        self.assertFalse(self.session.confirmed)

    def test_MS17_deleted_poles(self):
        self.confirm_mesh()
        self.poles.unlink()

        self.assertFalse(self.session.confirmed)

    def test_MS18_deleted_nodes(self):
        self.confirm_mesh()
        self.nodes.unlink()

        self.assertFalse(self.session.confirmed)

    def test_MS19_block_generation(self):
        self.confirm_mesh()
        self.change_poles()

        with self.assertRaises(RuntimeError):
            self.session.generate_toml()

        self.assertFalse(self.session.confirmed)

    def test_MS20_block_save(self):
        self.confirm_mesh()
        self.change_poles()

        with self.assertRaises(RuntimeError):
            self.session.save()

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )

    def test_MS21_block_finalize(self):
        self.confirm_mesh()
        self.change_poles()

        with self.assertRaises(RuntimeError):
            self.session.finalize()

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )

    def test_MS22_reconfirmation(self):
        self.confirm_mesh()

        before = dict(self.session._mesh_confirmation)

        self.change_poles()

        self.assertFalse(self.session.confirmed)

        self.session.confirm()

        self.assertTrue(self.session.confirmed)

        after = self.session._mesh_confirmation

        self.assertNotEqual(
            before["poles.csv"], after["poles.csv"]
        )
        self.assertEqual(
            before["nodes.csv"], after["nodes.csv"]
        )
        self.assertEqual(
            before["scenario.toml"], after["scenario.toml"]
        )

        self.session.generate_toml()

    def test_MS23_change_during_confirmation(self):
        result = self.session.replace(self.spec)
        self.assertTrue(result.complete, result.errors)

        original_validate = self.session.validate

        def changed_validate():
            result = original_validate()
            self.change_poles()
            return result

        with patch.object(
            self.session,
            "validate",
            side_effect=changed_validate,
        ):
            with self.assertRaises(RuntimeError):
                self.session.confirm()

        self.assertFalse(self.session.confirmed)
        self.assertFalse(self.session.builder.confirmed)
        self.assertIsNone(
            self.session._mesh_confirmation
        )

    def test_MS24_symlink_poles(self):
        self.confirm_mesh()

        destination = self.project / "poles_original.csv"
        self.poles.rename(destination)
        self.poles.symlink_to(destination)

        self.assertFalse(self.session.confirmed)


    def test_MS25_mesh_requires_mesh_section(self):
        from copy import deepcopy
        from cisei_scenario_sdk.project_planner import save_project_planner

        save_project_planner(self.project, "mesh")

        spec = deepcopy(self.spec)
        del spec["mesh"]

        result = self.session.replace(spec)

        self.assertFalse(result.complete)

        self.assertIn(
            "mesh.max_repeaters",
            result.missing,
        )

        self.assertNotIn(
            "mesh",
            self.session.builder.spec,
        )

    def test_MS26_mesh_requires_explicit_parameters(self):
        from copy import deepcopy
        from cisei_scenario_sdk.project_planner import save_project_planner

        save_project_planner(self.project, "mesh")

        spec = deepcopy(self.spec)
        del spec["mesh"]["network"]["corridor_m"]

        result = self.session.replace(spec)

        self.assertFalse(result.complete)

        self.assertIn(
            "mesh.network.corridor_m",
            result.missing,
        )

    def test_MS27_explicit_mesh_complete(self):
        from cisei_scenario_sdk.project_planner import save_project_planner

        save_project_planner(self.project, "mesh")

        result = self.session.replace(self.spec)

        self.assertTrue(result.valid, result.errors)
        self.assertTrue(result.complete, result.missing)

        self.session.confirm()

        self.assertTrue(self.session.confirmed)

    def test_MS28_cell_rejects_mesh(self):
        from cisei_scenario_sdk.project_planner import save_project_planner

        save_project_planner(self.project, "cell")

        result = self.session.replace(self.spec)

        self.assertFalse(result.valid)

        self.assertTrue(
            any(
                "incompatible" in error
                for error in result.errors
            )
        )

    def test_MS29_graph_rejects_mesh(self):
        from cisei_scenario_sdk.project_planner import save_project_planner

        save_project_planner(self.project, "graph")

        result = self.session.replace(self.spec)

        self.assertFalse(result.valid)

        self.assertTrue(
            any(
                "incompatible" in error
                for error in result.errors
            )
        )

    def test_MS30_unspecified_planner_preserves_mesh(self):

        result = self.session.replace(self.spec)

        self.assertTrue(result.valid, result.errors)
        self.assertTrue(result.complete, result.missing)

        self.session.confirm()

        self.assertTrue(self.session.confirmed)

    def test_MS31_pending_poles_invalidates_confirmation(self):

        result = self.session.replace(self.spec)

        self.assertTrue(result.complete, result.errors)

        self.session.confirm()

        self.assertTrue(self.session.confirmed)

        (self.project / ".poles_transaction").mkdir()

        self.assertFalse(self.session.confirmed)
        self.assertFalse(self.session.builder.confirmed)

        with self.assertRaises(RuntimeError):
            self.session.generate_toml()



if __name__ == "__main__":
    unittest.main()
