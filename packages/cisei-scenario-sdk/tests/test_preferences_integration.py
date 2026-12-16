import tempfile
import unittest

from pathlib import Path
from unittest.mock import Mock, patch

from cisei_scenario_sdk.notebook_app.project import create_state

from cisei_scenario_sdk.project_planner import (
    METADATA_FILE,
    ProjectPlannerError,
    load_project_preferences,
    save_project_planner,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)


class TestPreferencesIntegration(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.workspace = Path(self.tmp.name)
        self.project = self.workspace / "projects" / "test_project"
        self.metadata = self.project / METADATA_FILE
        self.code_root = self.workspace

        self.client = Mock()

        prepare = patch.object(
            ScenarioAgentOpenAI,
            "_prepare_nodes_and_activate_scenario",
            autospec=True,
        )

        self.prepare_mock = prepare.start()
        self.addCleanup(prepare.stop)

    def state(self, **kwargs):
        return create_state(
            "test_project",
            self.workspace,
            self.code_root,
            **kwargs,
        )

    def agent(self, **kwargs):
        return ScenarioAgentOpenAI(
            self.project,
            client=self.client,
            **kwargs,
        )

    def test_PI01_state_persists_preferences(self):
        state = self.state(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        self.assertEqual(state.preferred_planner, "mesh")
        self.assertEqual(state.preferred_technology, "wisun")

        self.assertEqual(
            load_project_preferences(self.project),
            {
                "planner": "mesh",
                "preferred_technology": "wisun",
            },
        )

    def test_PI02_state_recovers_preferences(self):
        first = self.state(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        before = self.metadata.stat()
        second = self.state()
        after = self.metadata.stat()

        self.assertIsNot(first, second)
        self.assertEqual(second.preferred_planner, "mesh")
        self.assertEqual(second.preferred_technology, "wisun")
        self.assertEqual(before.st_ino, after.st_ino)
        self.assertEqual(
            before.st_mtime_ns, after.st_mtime_ns
        )

    def test_PI03_state_without_preferences(self):
        state = self.state()

        self.assertIsNone(state.preferred_planner)
        self.assertIsNone(state.preferred_technology)
        self.assertFalse(self.metadata.exists())

    def test_PI04_state_legacy_metadata(self):
        self.project.mkdir(parents=True)
        save_project_planner(self.project, "graph")
        before = self.metadata.read_bytes()

        state = self.state()

        self.assertEqual(state.preferred_planner, "graph")
        self.assertIsNone(state.preferred_technology)
        self.assertEqual(
            self.metadata.read_bytes(), before
        )

    def test_PI05_state_rejects_technology_conflict(self):
        self.state(
            preferred_planner="cell",
            preferred_technology="lte",
        )

        before = self.metadata.read_bytes()

        with self.assertRaises(ProjectPlannerError):
            self.state(preferred_technology="wisun")

        self.assertEqual(
            self.metadata.read_bytes(), before
        )

    def test_PI06_agent_persists_preferences(self):
        self.project.mkdir(parents=True)

        agent = self.agent(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        self.assertEqual(agent.preferred_planner, "mesh")
        self.assertEqual(agent.preferred_technology, "wisun")

        self.assertEqual(
            load_project_preferences(self.project),
            {
                "planner": "mesh",
                "preferred_technology": "wisun",
            },
        )

    def test_PI07_agent_recovers_state_preferences(self):
        self.state(
            preferred_planner="graph",
            preferred_technology="lorawan",
        )

        agent = self.agent()

        self.assertEqual(agent.preferred_planner, "graph")
        self.assertEqual(agent.preferred_technology, "lorawan")

    def test_PI08_state_recovers_agent_preferences(self):
        self.project.mkdir(parents=True)

        self.agent(
            preferred_planner="cell",
            preferred_technology="lte",
        )

        state = self.state()

        self.assertEqual(state.preferred_planner, "cell")
        self.assertEqual(state.preferred_technology, "lte")

    def test_PI09_agent_rejects_technology_conflict(self):
        self.state(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        before = self.metadata.read_bytes()

        with self.assertRaises(ProjectPlannerError):
            self.agent(preferred_technology="lte")

        self.prepare_mock.assert_not_called()

        self.assertEqual(
            self.metadata.read_bytes(), before
        )

    def test_PI10_agent_preferences_before_preparation(self):
        self.project.mkdir(parents=True)

        def verify(agent):
            self.assertEqual(agent.preferred_planner, "mesh")
            self.assertEqual(
                agent.preferred_technology, "wisun"
            )
            self.assertEqual(
                load_project_preferences(self.project),
                {
                    "planner": "mesh",
                    "preferred_technology": "wisun",
                },
            )

        self.prepare_mock.side_effect = verify

        self.agent(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        self.prepare_mock.assert_called_once()

    def test_PI11_no_automatic_technology(self):
        self.state(preferred_planner="mesh")

        agent = self.agent()

        self.assertEqual(agent.preferred_planner, "mesh")
        self.assertIsNone(agent.preferred_technology)

    def test_PI12_no_llm_calls(self):
        self.state(
            preferred_planner="mesh",
            preferred_technology="wisun",
        )

        self.agent()

        self.assertEqual(self.client.mock_calls, [])


if __name__ == "__main__":
    unittest.main()
