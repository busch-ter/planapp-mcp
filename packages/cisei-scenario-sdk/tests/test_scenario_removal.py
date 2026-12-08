import unittest
from copy import deepcopy

from cisei_scenario_sdk.scenario_builder import ScenarioBuilder


class ScenarioRemovalTests(unittest.TestCase):

    def setUp(self):
        self.builder = ScenarioBuilder()

        self.builder.update({
            "devices": {
                "lte_leaf": {
                    "interfaces": ["lte_client"],
                    "rank": 10.0,
                },
                "lte_cell": {
                    "interfaces": ["lte_sector"],
                    "rank": 0.0,
                },
            },
            "metrics": {
                "lte": {"spec": "lte_tower_node"},
            },
        })

    def test_SR01_remove_attribute(self):
        result = self.builder.update({
            "$remove": [["devices", "lte_leaf", "rank"]]
        })
        self.assertNotIn(
            "rank", result["devices"]["lte_leaf"]
        )

    def test_SR02_preserve_other_attributes(self):
        result = self.builder.update({
            "$remove": [["devices", "lte_leaf", "rank"]]
        })
        self.assertEqual(
            result["devices"]["lte_leaf"]["interfaces"],
            ["lte_client"],
        )
        self.assertEqual(
            result["devices"]["lte_cell"]["rank"], 0.0
        )

    def test_SR03_omission_is_not_removal(self):
        result = self.builder.update({
            "devices": {
                "lte_leaf": {
                    "interfaces": ["new_interface"]
                }
            }
        })
        self.assertEqual(
            result["devices"]["lte_leaf"]["rank"], 10.0
        )

    def test_SR04_remove_entire_profile(self):
        result = self.builder.update({
            "$remove": [["devices", "lte_leaf"]]
        })
        self.assertNotIn("lte_leaf", result["devices"])
        self.assertIn("lte_cell", result["devices"])

    def test_SR05_missing_path(self):
        with self.assertRaises(ValueError):
            self.builder.update({
                "$remove": [["devices", "missing"]]
            })

    def test_SR06_atomic_failure(self):
        self.builder.confirmed = True
        before = deepcopy(self.builder.to_dict())

        with self.assertRaises(ValueError):
            self.builder.update({
                "$remove": [
                    ["devices", "lte_leaf", "rank"],
                    ["devices", "missing"],
                ]
            })

        self.assertEqual(self.builder.to_dict(), before)
        self.assertTrue(self.builder.confirmed)

    def test_SR07_atomic_merge_and_removal(self):
        before = deepcopy(self.builder.to_dict())

        with self.assertRaises(ValueError):
            self.builder.update({
                "devices": {
                    "lte_leaf": {"rank": 20.0}
                },
                "$remove": [["devices", "missing"]],
            })

        self.assertEqual(self.builder.to_dict(), before)

    def test_SR08_duplicate_paths(self):
        with self.assertRaises(ValueError):
            self.builder.update({
                "$remove": [
                    ["devices", "lte_leaf", "rank"],
                    ["devices", "lte_leaf", "rank"],
                ]
            })

    def test_SR09_invalid_instruction(self):
        with self.assertRaises(ValueError):
            self.builder.update({
                "$remove": "devices.lte_leaf.rank"
            })

    def test_SR10_protected_instances(self):
        with self.assertRaises(ValueError):
            self.builder.update({
                "$remove": [["instances", "source"]]
            })

    def test_SR11_canonical_metric_path(self):
        result = self.builder.update({
            "$remove": [["metrics", "LTE"]]
        })
        self.assertNotIn("lte", result["metrics"])

    def test_SR12_instruction_not_persisted(self):
        result = self.builder.update({
            "$remove": [["devices", "lte_leaf", "rank"]]
        })
        self.assertNotIn("$remove", result)
        self.assertNotIn("$remove", self.builder.spec)

    def test_SR13_replace_rejects_removal(self):
        before = deepcopy(self.builder.to_dict())

        with self.assertRaises(ValueError):
            self.builder.replace({
                "$remove": [["devices", "lte_leaf"]]
            })

        self.assertEqual(self.builder.to_dict(), before)

    def test_SR14_confirmation_invalidated(self):
        self.builder.confirmed = True

        self.builder.update({
            "$remove": [["devices", "lte_leaf", "rank"]]
        })

        self.assertFalse(self.builder.confirmed)

    def test_SR15_preserve_input(self):
        data = {
            "$remove": [["devices", "lte_leaf", "rank"]]
        }
        before = deepcopy(data)

        self.builder.update(data)

        self.assertEqual(data, before)


if __name__ == "__main__":
    unittest.main()
