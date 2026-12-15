import unittest
from unittest.mock import Mock, patch

from cisei_scenario_sdk.notebook_app import planning_app


class MeshInspectionIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.scenario = Mock()
        self.geo = Mock()

        self.candidate_links = [
            {
                "src": "terminal:d0:i0",
                "dst": "repeater:d0:i0",
            }
        ]

        self.solution_links = [
            {
                "src": "repeater:d0:i0",
                "dst": "gateway:d0:i0",
            }
        ]

        self.scenario.get_candidate_links.return_value = (
            self.candidate_links
        )

        self.scenario.get_solution_links.return_value = (
            self.solution_links
        )

    def check_inspection(self, planner, kind):

        active = {"planner": planner}

        with patch.multiple(
            planning_app,
            create=True,
            active=active,
            scenario=self.scenario,
            geo=self.geo,
            candidate_links=None,
            candidate_panel=None,
            solution_links=None,
            solution_panel=None,
            FeaturesNotebook=None,
        ), patch(
            "cisei_features_sdk.notebook.FeaturesNotebook",
            return_value=self.geo,
        ), patch(
            "cisei_scenario_sdk.mesh_inspection."
            "show_mesh_link_browser"
        ) as mesh_browser:

            if kind == "candidate":
                planning_app.inspect_candidates()
                edges = self.candidate_links
                panel = planning_app.candidate_panel
                self.scenario.get_candidate_links.assert_called_once()
            else:
                planning_app.inspect_solution()
                edges = self.solution_links
                panel = planning_app.solution_panel
                self.scenario.get_solution_links.assert_called_once()

            if planner == "mesh":
                mesh_browser.assert_called_once_with(
                    self.scenario,
                    self.geo,
                    edges,
                    kind=kind,
                )

                self.scenario.show_link_browser.assert_not_called()

                self.assertIs(
                    panel,
                    mesh_browser.return_value,
                )
            else:
                self.scenario.show_link_browser.assert_called_once_with(
                    self.geo,
                    edges,
                )

                mesh_browser.assert_not_called()

                self.assertIs(
                    panel,
                    self.scenario.show_link_browser.return_value,
                )

    def test_MII01_mesh_candidates(self):
        self.check_inspection("mesh", "candidate")

    def test_MII02_mesh_solution(self):
        self.check_inspection("mesh", "final")

    def test_MII03_cell_candidates(self):
        self.check_inspection("cell", "candidate")

    def test_MII04_cell_solution(self):
        self.check_inspection("cell", "final")

    def test_MII05_graph_candidates(self):
        self.check_inspection("graph", "candidate")

    def test_MII06_graph_solution(self):
        self.check_inspection("graph", "final")


if __name__ == "__main__":
    unittest.main()
