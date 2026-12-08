import unittest
from copy import deepcopy

from cisei_scenario_sdk.scenario_builder import ScenarioBuilder


class TechnologyNormalizationTests(unittest.TestCase):

    def setUp(self):
        self.builder = ScenarioBuilder()

    def test_TN01_lte(self):
        result = self.builder.update({
            "interfaces": {"CLIENT": {"tech": "LTE"}}
        })
        self.assertEqual(
            result["interfaces"]["CLIENT"]["tech"], "lte"
        )

    def test_TN02_lorawan(self):
        result = self.builder.update({
            "interfaces": {"GW": {"tech": "LoRaWAN"}}
        })
        self.assertEqual(
            result["interfaces"]["GW"]["tech"], "lorawan"
        )

    def test_TN03_wisun(self):
        result = self.builder.update({
            "interfaces": {"RADIO": {"tech": "WiSUN"}}
        })
        self.assertEqual(
            result["interfaces"]["RADIO"]["tech"], "wisun"
        )

    def test_TN04_metric_key(self):
        result = self.builder.update({
            "metrics": {"LTE": {"spec": "lte_tower_node"}}
        })
        self.assertEqual(list(result["metrics"]), ["lte"])

    def test_TN05_whitespace(self):
        result = self.builder.update({
            "interfaces": {"CLIENT": {"tech": " LTE "}},
            "metrics": {" LTE ": {"spec": "lte_tower_node"}},
        })
        self.assertEqual(
            result["interfaces"]["CLIENT"]["tech"], "lte"
        )
        self.assertIn("lte", result["metrics"])

    def test_TN06_identical_duplicates(self):
        result = self.builder.update({
            "metrics": {
                "LTE": {"spec": "lte_tower_node"},
                "lte": {"spec": "lte_tower_node"},
            }
        })
        self.assertEqual(len(result["metrics"]), 1)

    def test_TN07_conflicting_duplicates(self):
        with self.assertRaisesRegex(
            ValueError, "Conflicting metric definitions"
        ):
            self.builder.update({
                "metrics": {
                    "LTE": {"spec": "metric_a"},
                    "lte": {"spec": "metric_b"},
                }
            })

    def test_TN08_atomic_update(self):
        self.builder.update({
            "metrics": {"lte": {"spec": "original"}}
        })
        self.builder.confirmed = True
        before = self.builder.to_dict()

        with self.assertRaises(ValueError):
            self.builder.update({
                "scenario": {"working_crs": "EPSG:31982"},
                "metrics": {
                    "LTE": {"spec": "metric_a"},
                    "lte": {"spec": "metric_b"},
                },
            })

        self.assertEqual(self.builder.to_dict(), before)
        self.assertTrue(self.builder.confirmed)

    def test_TN09_replace(self):
        result = self.builder.replace({
            "interfaces": {"CLIENT": {"tech": "LTE"}},
            "metrics": {"LTE": {"spec": "lte_tower_node"}},
        })
        self.assertEqual(
            result["interfaces"]["CLIENT"]["tech"], "lte"
        )
        self.assertEqual(list(result["metrics"]), ["lte"])

    def test_TN10_atomic_replace(self):
        self.builder.update({
            "scenario": {"working_crs": "EPSG:31982"}
        })
        self.builder.confirmed = True
        before = self.builder.to_dict()

        with self.assertRaises(ValueError):
            self.builder.replace({
                "metrics": {
                    "LTE": {"spec": "metric_a"},
                    "lte": {"spec": "metric_b"},
                }
            })

        self.assertEqual(self.builder.to_dict(), before)
        self.assertTrue(self.builder.confirmed)

    def test_TN11_sequential_update(self):
        self.builder.update({
            "metrics": {"LTE": {"spec": "original"}}
        })
        result = self.builder.update({
            "metrics": {"lte": {"spec": "replacement"}}
        })
        self.assertEqual(
            result["metrics"],
            {"lte": {"spec": "replacement"}},
        )

    def test_TN12_embedded_interfaces(self):
        result = self.builder.update({
            "sites": [{
                "site_id": "SITE_A",
                "interfaces": [
                    {"tech": "LTE"},
                    {"tech": "LoRaWAN"},
                ],
            }]
        })
        entries = result["sites"][0]["interfaces"]
        self.assertEqual(
            [entry["tech"] for entry in entries],
            ["lte", "lorawan"],
        )

    def test_TN13_connectivity(self):
        result = self.builder.update({
            "net": {
                "connectivity": [
                    {"kind": "rf", "tech": "LTE"}
                ]
            }
        })
        self.assertEqual(
            result["net"]["connectivity"][0]["tech"], "lte"
        )

    def test_TN14_preserve_identifiers(self):
        result = self.builder.update({
            "antennas": {"ANTENNA_A": {"kind": "omni"}},
            "interfaces": {
                "LTE_CLIENT": {
                    "tech": "LTE",
                    "antenna_id": "ANTENNA_A",
                }
            },
            "devices": {
                "DEVICE_A": {"interfaces": ["LTE_CLIENT"]}
            },
            "metrics": {"LTE": {"spec": "CustomMetric_A"}},
        })
        self.assertIn("ANTENNA_A", result["antennas"])
        self.assertIn("LTE_CLIENT", result["interfaces"])
        self.assertIn("DEVICE_A", result["devices"])
        self.assertEqual(
            result["interfaces"]["LTE_CLIENT"]["antenna_id"],
            "ANTENNA_A",
        )
        self.assertEqual(
            result["devices"]["DEVICE_A"]["interfaces"],
            ["LTE_CLIENT"],
        )
        self.assertEqual(
            result["metrics"]["lte"]["spec"],
            "CustomMetric_A",
        )

    def test_TN15_preserve_input(self):
        data = {
            "interfaces": {"CLIENT": {"tech": "LTE"}},
            "metrics": {"LTE": {"spec": "lte_tower_node"}},
        }
        before = deepcopy(data)
        self.builder.update(data)
        self.assertEqual(data, before)

    def test_TN16_no_invented_aliases(self):
        result = self.builder.update({
            "interfaces": {"CLIENT": {"tech": "Wi-SUN"}}
        })
        self.assertEqual(
            result["interfaces"]["CLIENT"]["tech"], "wi-sun"
        )

    def test_TN17_legacy_duplicates(self):
        self.builder.spec["metrics"] = {
            "LTE": {"spec": "lte_tower_node"},
            "lte": {"spec": "lte_tower_node"},
        }
        result = self.builder.update({
            "scenario": {"working_crs": "EPSG:31982"}
        })
        self.assertEqual(list(result["metrics"]), ["lte"])

    def test_TN18_invalidate_confirmation(self):
        self.builder.confirmed = True
        self.builder.update({
            "metrics": {"LTE": {"spec": "lte_tower_node"}}
        })
        self.assertFalse(self.builder.confirmed)


if __name__ == "__main__":
    unittest.main()
