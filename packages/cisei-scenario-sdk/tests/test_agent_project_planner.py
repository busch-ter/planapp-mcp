import tempfile
import unittest

from pathlib import Path
from unittest.mock import Mock, patch

from cisei_scenario_sdk.project_planner import (
    METADATA_FILE,
    ProjectPlannerError,
    load_project_planner,
    save_project_planner,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    create_scenario_agent_openai,
)


class TestAgentProjectPlanner(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.project = Path(self.tmp.name)
        self.metadata = self.project / METADATA_FILE
        self.scenario = self.project / "scenario.toml"

        self.client = Mock()

        self.prepare = patch.object(
            ScenarioAgentOpenAI,
            "_prepare_nodes_and_activate_scenario",
            autospec=True,
        )

        self.prepare_mock = self.prepare.start()
        self.addCleanup(self.prepare.stop)

    def create_agent(self, **kwargs):
        return ScenarioAgentOpenAI(
            self.project,
            client=self.client,
            **kwargs,
        )

    def write_mesh(self):
        self.scenario.write_text(
            '[scenario]\n'
            'working_crs = "EPSG:31982"\n'
            '[mesh]\n'
            'max_repeaters = 5\n',
            encoding="utf-8",
        )

    def write_conventional(self):
        self.scenario.write_text(
            '[scenario]\n'
            'working_crs = "EPSG:31982"\n',
            encoding="utf-8",
        )

    def test_AP01_unspecified_planner(self):
        agent = self.create_agent()

        self.assertIsNone(agent.preferred_planner)
        self.assertFalse(self.metadata.exists())

    def test_AP02_explicit_mesh(self):
        agent = self.create_agent(
            preferred_planner="mesh",
        )

        self.assertEqual(
            agent.preferred_planner,
            "mesh",
        )

        self.assertEqual(
            load_project_planner(self.project),
            "mesh",
        )

    def test_AP03_explicit_cell(self):
        agent = self.create_agent(
            preferred_planner="cell",
        )

        self.assertEqual(agent.preferred_planner, "cell")
        self.assertEqual(
            load_project_planner(self.project),
            "cell",
        )

    def test_AP04_explicit_graph(self):
        agent = self.create_agent(
            preferred_planner="graph",
        )

        self.assertEqual(agent.preferred_planner, "graph")
        self.assertEqual(
            load_project_planner(self.project),
            "graph",
        )

    def test_AP05_reopen_unfinished_mesh(self):
        save_project_planner(self.project, "mesh")

        agent = self.create_agent()

        self.assertEqual(agent.preferred_planner, "mesh")
        self.assertFalse(self.scenario.exists())

    def test_AP06_legacy_mesh(self):
        self.write_mesh()

        agent = self.create_agent()

        self.assertEqual(agent.preferred_planner, "mesh")
        self.assertFalse(self.metadata.exists())

    def test_AP07_legacy_conventional(self):
        self.write_conventional()

        agent = self.create_agent()

        self.assertIsNone(agent.preferred_planner)
        self.assertFalse(self.metadata.exists())

    def test_AP08_planner_conflict(self):
        save_project_planner(self.project, "mesh")

        before = self.metadata.read_bytes()

        with self.assertRaises(ProjectPlannerError):
            self.create_agent(
                preferred_planner="cell",
            )

        self.assertEqual(
            self.metadata.read_bytes(),
            before,
        )

        self.prepare_mock.assert_not_called()

    def test_AP09_published_scenario_conflict(self):
        self.write_conventional()

        with self.assertRaises(ProjectPlannerError):
            self.create_agent(
                preferred_planner="mesh",
            )

        self.assertFalse(self.metadata.exists())
        self.prepare_mock.assert_not_called()

    def test_AP10_invalid_planner(self):
        with self.assertRaises(ProjectPlannerError):
            self.create_agent(
                preferred_planner="lorawan",
            )

        self.assertFalse(self.metadata.exists())
        self.prepare_mock.assert_not_called()

    def test_AP11_independent_technology(self):
        agent = self.create_agent(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        self.assertEqual(
            agent.preferred_planner,
            "mesh",
        )

        self.assertEqual(
            agent.preferred_technology,
            "wisun",
        )

    def test_AP12_no_automatic_technology(self):
        agent = self.create_agent(
            preferred_planner="mesh",
        )

        self.assertIsNone(agent.preferred_technology)

    def test_AP13_planner_available_before_preparation(self):

        def verify(agent):
            self.assertEqual(
                agent.preferred_planner,
                "mesh",
            )

            self.assertEqual(
                load_project_planner(self.project),
                "mesh",
            )

        self.prepare_mock.side_effect = verify

        self.create_agent(
            preferred_planner="mesh",
        )

        self.prepare_mock.assert_called_once()

    def test_AP14_factory_propagation(self):
        with patch(
            "cisei_scenario_sdk.scenario_agent_openai.OpenAI",
            return_value=self.client,
        ):
            agent = create_scenario_agent_openai(
                self.project,
                preferred_planner="mesh",
                preferred_technology="wisun",
            )

        self.assertEqual(agent.preferred_planner, "mesh")
        self.assertEqual(agent.preferred_technology, "wisun")

        self.assertEqual(
            load_project_planner(self.project),
            "mesh",
        )

    def test_AP15_preserve_original_artifacts(self):
        self.write_mesh()

        nodes = self.project / "nodes.csv"
        poles = self.project / "poles.csv"

        nodes.write_bytes(b"original nodes\n")
        poles.write_bytes(b"original poles\n")

        paths = (nodes, poles, self.scenario)

        before = {
            path: path.read_bytes()
            for path in paths
        }

        self.create_agent(
            preferred_planner="mesh",
        )

        after = {
            path: path.read_bytes()
            for path in paths
        }

        self.assertEqual(before, after)

    def test_AP16_no_llm_calls(self):
        self.create_agent(
            preferred_planner="mesh",
        )

        self.assertEqual(self.client.mock_calls, [])


if __name__ == "__main__":
    unittest.main()
