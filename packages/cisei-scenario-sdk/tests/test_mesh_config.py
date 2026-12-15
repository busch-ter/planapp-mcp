"""Tests for deterministic mesh configuration and builder integration."""

from copy import deepcopy
import tomllib
import unittest

from cisei_scenario_sdk.mesh_config import validate_mesh_config
from cisei_scenario_sdk.scenario_builder import ScenarioBuilder


def mesh_config():
    return {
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
    }


def scenario_spec(tech="mesh", include_mesh=True):
    spec = {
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
            "radio": {
                "tech": tech,
                "freq_mhz": 900.0,
                "tx_power_dbm": 30.0,
                "antenna_id": "omni",
                "can_relay": True,
            },
        },
        "devices": {
            "node": {
                "interfaces": ["radio"],
                "can_route": True,
            },
        },
        "metrics": {
            tech: {"spec": "default"},
        },
        "instances": {
            "source": "nodes.csv",
            "format": "csv",
            "profile_column": "device_profile",
        },
    }

    if include_mesh:
        spec["mesh"] = mesh_config()

    return spec


class TestMeshConfig(unittest.TestCase):

    def test_MC01_valid_configuration(self):
        self.assertEqual(
            validate_mesh_config({"mesh": mesh_config()}),
            ([], []),
        )

    def test_MC02_conventional_scenario(self):
        self.assertEqual(validate_mesh_config({}), ([], []))

    def test_MC03_empty_mesh(self):
        missing, errors = validate_mesh_config({"mesh": {}})

        self.assertEqual(len(missing), 7)
        self.assertFalse(errors)

    def test_MC04_invalid_mesh_structure(self):
        for value in (None, [], True, "mesh", 1):
            with self.subTest(value=value):
                _, errors = validate_mesh_config({"mesh": value})
                self.assertTrue(errors)

    def test_MC05_integer_limits(self):
        cases = (
            ("max_repeaters", 0, 20),
            ("max_candidates", 1, 50),
        )

        for key, low, high in cases:
            for value in (low, high):
                with self.subTest(key=key, value=value):
                    mesh = mesh_config()
                    mesh[key] = value
                    self.assertEqual(
                        validate_mesh_config({"mesh": mesh}),
                        ([], []),
                    )

            for value in (low - 1, high + 1, True, 2.0, "2"):
                with self.subTest(key=key, value=value):
                    mesh = mesh_config()
                    mesh[key] = value
                    _, errors = validate_mesh_config({"mesh": mesh})
                    self.assertTrue(errors)

    def test_MC06_segment_threshold(self):
        for value in (1, 1.0, 2.5, 100):
            with self.subTest(value=value):
                mesh = mesh_config()
                mesh["segment_threshold"] = value
                self.assertEqual(
                    validate_mesh_config({"mesh": mesh}),
                    ([], []),
                )

        for value in (
            0.99, -1, True, "2",
            float("inf"), float("-inf"), float("nan"),
            10 ** 400,
        ):
            with self.subTest(value=value):
                mesh = mesh_config()
                mesh["segment_threshold"] = value
                _, errors = validate_mesh_config({"mesh": mesh})
                self.assertTrue(errors)

    def test_MC07_search_heuristic(self):
        for value in ("sector_band", "dual_cone"):
            mesh = mesh_config()
            mesh["search_heuristic"] = value
            self.assertEqual(
                validate_mesh_config({"mesh": mesh}),
                ([], []),
            )

        for value in ("unknown", True, [], {}):
            mesh = mesh_config()
            mesh["search_heuristic"] = value
            _, errors = validate_mesh_config({"mesh": mesh})
            self.assertTrue(errors)

    def test_MC08_search_midpoint(self):
        for value in (True, False):
            mesh = mesh_config()
            mesh["search_midpoint"] = value
            self.assertEqual(
                validate_mesh_config({"mesh": mesh}),
                ([], []),
            )

        for value in (0, 1, "true", "false", []):
            mesh = mesh_config()
            mesh["search_midpoint"] = value
            _, errors = validate_mesh_config({"mesh": mesh})
            self.assertTrue(errors)

    def test_MC09_network_integer_limits(self):
        cases = (
            ("parent_candidates", 1, 20),
            ("final_degree", 1, 50),
        )

        for key, low, high in cases:
            for value in (low, high):
                mesh = mesh_config()
                mesh["network"][key] = value
                self.assertEqual(
                    validate_mesh_config({"mesh": mesh}),
                    ([], []),
                )

            for value in (low - 1, high + 1, False, 3.0, "3"):
                mesh = mesh_config()
                mesh["network"][key] = value
                _, errors = validate_mesh_config({"mesh": mesh})
                self.assertTrue(errors)

    def test_MC10_corridor_limits(self):
        for value in (0, 0.0, 1500.0):
            mesh = mesh_config()
            mesh["network"]["corridor_m"] = value
            self.assertEqual(
                validate_mesh_config({"mesh": mesh}),
                ([], []),
            )

        for value in (
            -0.1, True, "1500",
            float("inf"), float("-inf"), float("nan"),
        ):
            mesh = mesh_config()
            mesh["network"]["corridor_m"] = value
            _, errors = validate_mesh_config({"mesh": mesh})
            self.assertTrue(errors)

    def test_MC11_poles_configuration(self):
        cases = (
            ("source", "../poles.csv"),
            ("source", "/tmp/poles.csv"),
            ("source", "nodes.csv"),
            ("format", "json"),
            ("profile_column", "profile"),
        )

        for key, value in cases:
            with self.subTest(key=key, value=value):
                mesh = mesh_config()
                mesh["poles"][key] = value
                _, errors = validate_mesh_config({"mesh": mesh})
                self.assertTrue(errors)

    def test_MC12_unknown_fields(self):
        for section in ("mesh", "poles", "network"):
            mesh = mesh_config()
            target = mesh if section == "mesh" else mesh[section]
            target["unknown_parameter"] = 1

            _, errors = validate_mesh_config({"mesh": mesh})
            self.assertTrue(errors)

    def test_MC13_missing_nested_fields(self):
        mesh = mesh_config()

        del mesh["network"]["final_degree"]
        del mesh["poles"]["profile_column"]

        missing, errors = validate_mesh_config({"mesh": mesh})

        self.assertIn("mesh.network.final_degree", missing)
        self.assertIn("mesh.poles.profile_column", missing)
        self.assertFalse(errors)

    def test_MC14_validation_does_not_mutate_spec(self):
        spec = {"mesh": mesh_config()}
        original = deepcopy(spec)

        validate_mesh_config(spec)

        self.assertEqual(spec, original)

    def test_MC15_invalid_nested_structures(self):
        for section in ("poles", "network"):
            for value in ([], True, 1, "invalid"):
                mesh = mesh_config()
                mesh[section] = value

                _, errors = validate_mesh_config({"mesh": mesh})
                self.assertTrue(errors)


class TestMeshScenarioBuilder(unittest.TestCase):

    def test_MB01_complete_mesh(self):
        builder = ScenarioBuilder()
        builder.replace(scenario_spec())

        self.assertTrue(builder.validate().complete)

    def test_MB02_confirmation_required(self):
        builder = ScenarioBuilder()
        builder.replace(scenario_spec())

        with self.assertRaises(RuntimeError):
            builder.generate_toml()

        self.assertTrue(builder.confirm().complete)
        self.assertTrue(builder.generate_toml())

    def test_MB03_toml_roundtrip(self):
        spec = scenario_spec()
        builder = ScenarioBuilder()
        builder.replace(spec)
        builder.confirm()

        content = builder.generate_toml()

        self.assertIn("[mesh]\n", content)
        self.assertIn("[mesh.poles]\n", content)
        self.assertIn("[mesh.network]\n", content)

        self.assertEqual(tomllib.loads(content), spec)

    def test_MB04_invalid_mesh_blocks_confirmation(self):
        spec = scenario_spec()
        spec["mesh"]["max_repeaters"] = 21

        builder = ScenarioBuilder()
        builder.replace(spec)

        self.assertFalse(builder.confirm().complete)
        self.assertFalse(builder.confirmed)

        with self.assertRaises(ValueError):
            builder.generate_toml()

    def test_MB05_missing_mesh_parameter(self):
        spec = scenario_spec()
        del spec["mesh"]["network"]["final_degree"]

        builder = ScenarioBuilder()
        builder.replace(spec)

        result = builder.validate()

        self.assertTrue(result.valid)
        self.assertFalse(result.complete)
        self.assertIn("mesh.network.final_degree", result.missing)

    def test_MB06_update_invalidates_confirmation(self):
        builder = ScenarioBuilder()
        builder.replace(scenario_spec())
        builder.confirm()

        builder.update({
            "mesh": {
                "network": {
                    "final_degree": 5,
                },
            },
        })

        self.assertFalse(builder.confirmed)
        self.assertTrue(builder.validate().complete)

        self.assertEqual(
            builder.to_dict()["mesh"]["network"]["final_degree"],
            5,
        )

        self.assertEqual(
            builder.to_dict()["mesh"]["network"]["parent_candidates"],
            3,
        )

    def test_MB07_remove_and_restore_parameter(self):
        builder = ScenarioBuilder()
        builder.replace(scenario_spec())
        builder.confirm()

        builder.update({
            "$remove": [
                ["mesh", "network", "final_degree"],
            ],
        })

        self.assertFalse(builder.confirmed)
        self.assertIn(
            "mesh.network.final_degree",
            builder.missing_fields(),
        )

        builder.update({
            "mesh": {
                "network": {
                    "final_degree": 3,
                },
            },
        })

        self.assertTrue(builder.validate().complete)

    def test_MB08_conventional_scenarios(self):
        for tech in ("lte", "lorawan", "wisun", "fhss"):
            with self.subTest(tech=tech):
                spec = scenario_spec(
                    tech=tech,
                    include_mesh=False,
                )

                builder = ScenarioBuilder()
                builder.replace(spec)

                self.assertTrue(builder.confirm().complete)

                content = builder.generate_toml()

                self.assertNotIn("[mesh", content)
                self.assertEqual(tomllib.loads(content), spec)

    def test_MB09_replace_removes_previous_mesh(self):
        builder = ScenarioBuilder()
        builder.replace(scenario_spec())
        builder.confirm()

        conventional = scenario_spec(
            tech="lte",
            include_mesh=False,
        )

        builder.replace(conventional)

        self.assertNotIn("mesh", builder.to_dict())
        self.assertFalse(builder.confirmed)
        self.assertTrue(builder.validate().complete)

    def test_MB10_validation_preserves_spec(self):
        builder = ScenarioBuilder()
        builder.replace(scenario_spec())

        original = builder.to_dict()

        builder.validate()
        builder.confirm()
        builder.generate_toml()

        self.assertEqual(builder.to_dict(), original)


if __name__ == "__main__":
    unittest.main()
