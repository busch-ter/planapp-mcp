import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch, Mock

from cisei_scenario_sdk.mesh_inspection import (
    MeshInspectionAdapter,
    show_mesh_link_browser,
)


def make_topology(*site_ids):
    return {
        "sites": [
            {
                "site_id": site_id,
                "interfaces": [
                    {"interface_id": f"{site_id}:d0:i0"}
                ],
            }
            for site_id in site_ids
        ]
    }


class MeshInspectionTests(unittest.TestCase):

    def setUp(self):
        self.expanded = make_topology(
            "terminal", "gateway", "repeater1", "repeater2"
        )

        self.final = make_topology(
            "terminal", "gateway", "repeater1"
        )

        self.scenario = SimpleNamespace(
            mesh_preparation={
                "mesh_network": {
                    "expanded_scenario": self.expanded
                }
            },
            result={
                "mesh_network": {
                    "solution_scenario": self.final
                }
            },
            export_scenario=Mock(
                side_effect=AssertionError(
                    "Original topology must not be used"
                )
            ),
        )

    def test_MI01_candidate_topology(self):
        adapter = MeshInspectionAdapter(
            self.scenario, kind="candidate"
        )
        self.assertEqual(
            adapter.export_scenario(), self.expanded
        )

    def test_MI02_final_topology(self):
        adapter = MeshInspectionAdapter(
            self.scenario, kind="final"
        )
        self.assertEqual(
            adapter.export_scenario(), self.final
        )

    def test_MI03_removed_repeater(self):
        adapter = MeshInspectionAdapter(
            self.scenario, kind="final"
        )

        ids = {
            site["site_id"]
            for site in adapter.export_scenario()["sites"]
        }

        self.assertIn("repeater1", ids)
        self.assertNotIn("repeater2", ids)

    def test_MI04_deepcopy_protection(self):
        for kind, original in (
            ("candidate", self.expanded),
            ("final", self.final),
        ):
            with self.subTest(kind=kind):
                before = deepcopy(original)

                adapter = MeshInspectionAdapter(
                    self.scenario, kind=kind
                )

                exported = adapter.export_scenario()
                exported["sites"][0]["interfaces"].clear()
                exported["sites"].clear()

                self.assertEqual(original, before)

    def test_MI05_invalid_kind(self):
        with self.assertRaises(ValueError):
            MeshInspectionAdapter(
                self.scenario, kind="invalid"
            )

    def test_MI06_missing_candidate_payload(self):
        self.scenario.mesh_preparation = None

        with self.assertRaises(RuntimeError):
            MeshInspectionAdapter(
                self.scenario, kind="candidate"
            ).export_scenario()

    def test_MI07_missing_final_payload(self):
        self.scenario.result = None

        with self.assertRaises(RuntimeError):
            MeshInspectionAdapter(
                self.scenario, kind="final"
            ).export_scenario()

    def test_MI08_missing_mesh_network(self):
        self.scenario.result = {}

        with self.assertRaises(RuntimeError):
            MeshInspectionAdapter(
                self.scenario, kind="final"
            ).export_scenario()

    def test_MI09_missing_topology(self):
        self.scenario.result = {"mesh_network": {}}

        with self.assertRaises(RuntimeError):
            MeshInspectionAdapter(
                self.scenario, kind="final"
            ).export_scenario()

    def test_MI10_empty_topology(self):
        self.scenario.result["mesh_network"][
            "solution_scenario"
        ] = {"sites": []}

        with self.assertRaises(RuntimeError):
            MeshInspectionAdapter(
                self.scenario, kind="final"
            ).export_scenario()

    def test_MI11_invalid_sites(self):
        self.scenario.result["mesh_network"][
            "solution_scenario"
        ] = {"sites": "invalid"}

        with self.assertRaises(RuntimeError):
            MeshInspectionAdapter(
                self.scenario, kind="final"
            ).export_scenario()

    def test_MI12_prepare_link_delegation(self):
        adapter = MeshInspectionAdapter(
            self.scenario, kind="candidate"
        )
        geo = Mock()

        with patch(
            "cisei_planning_sdk.link_browser.prepare_link"
        ) as prepare:
            result = adapter.link(
                geo,
                "terminal:d0:i0",
                "repeater1:d0:i0",
            )

            prepare.assert_called_once_with(
                adapter,
                geo,
                "terminal:d0:i0",
                "repeater1:d0:i0",
            )

            self.assertIs(result, prepare.return_value)

    def test_MI13_official_panel(self):
        geo = Mock()
        edges = [
            {
                "src": "terminal:d0:i0",
                "dst": "repeater1:d0:i0",
            }
        ]

        for kind, expected in (
            ("candidate", self.expanded),
            ("final", self.final),
        ):
            with self.subTest(kind=kind):
                with patch(
                    "cisei_planning_sdk.link_panel."
                    "LinkInspectionPanel"
                ) as panel:

                    result = show_mesh_link_browser(
                        self.scenario,
                        geo,
                        edges,
                        kind=kind,
                    )

                    args = panel.call_args.args
                    adapter = args[0]

                    self.assertEqual(
                        adapter.export_scenario(), expected
                    )
                    self.assertIs(args[1], geo)
                    self.assertIs(args[2], edges)

                    panel.return_value.show.assert_called_once()
                    self.assertIs(result, panel.return_value)

    def test_MI14_invalid_topology_blocks_panel(self):
        self.scenario.result = None

        with patch(
            "cisei_planning_sdk.link_panel."
            "LinkInspectionPanel"
        ) as panel:

            with self.assertRaises(RuntimeError):
                show_mesh_link_browser(
                    self.scenario,
                    Mock(),
                    [],
                    kind="final",
                )

            panel.assert_not_called()


if __name__ == "__main__":
    unittest.main()
