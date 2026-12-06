"""Testes da interface bifasica do ScenarioBuilder."""

import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.notebook_app import (
    agent as ui_agent,
)

from cisei_scenario_sdk.notebook_app.app import (
    ScenarioBuilderApp,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)

from test_nodes_agent_integration import (
    FakeClient,
    FakeDomainProvider,
)


class NotebookUITests(unittest.TestCase):

    def setUp(self):

        self.temporary = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temporary.cleanup
        )

        self.workspace = Path(
            self.temporary.name
        )

        self.client = FakeClient()

        self.provider = FakeDomainProvider()

        self.install_patch = patch(
            "cisei_scenario_sdk.notebook_app.app."
            "install_example_projects"
        )

        self.install_patch.start()

        self.addCleanup(
            self.install_patch.stop
        )

        self.provider_patch = patch.object(
            ui_agent,
            "CISEIPluginDomainContextProvider",
            return_value=self.provider,
        )

        self.provider_patch.start()

        self.addCleanup(
            self.provider_patch.stop
        )

        self.factory_patch = patch.object(
            ui_agent,
            "create_scenario_agent_openai",
            side_effect=self.create_agent,
        )

        self.factory = self.factory_patch.start()

        self.addCleanup(
            self.factory_patch.stop
        )

        self.app = ScenarioBuilderApp(
            "ui_test",
            workspace=self.workspace,
            code_root=self.workspace,
            sdk_base_url="http://invalid.test",
        )

        self.state = self.app.state

        self.source = (
            self.state.data_root
            / "inventario.csv"
        )

        self.source.write_text(
            "COD;LATITUDE;LONGITUDE\n"
            "001;-28.7;-49.5\n"
            "002;-28.8;-49.6\n",
            encoding="utf-8",
        )

    def create_agent(
        self,
        project_path,
        **kwargs,
    ):

        return ScenarioAgentOpenAI(
            project_path,
            client=self.client,
            **kwargs,
        )

    def write_canonical_nodes(self):

        self.state.nodes_path.write_text(
            "site_id,device_profile,kind,"
            "lat,lon,x,y,mount_height_m,"
            "connected,can_route,rank\n"
            "001,lorawan_meter,leaf,"
            "-28.7,-49.5,,,7.0,"
            "False,False,inf\n",
            encoding="utf-8",
        )

    def proposal(self):

        return {
            "action": "propose_nodes_mapping",
            "mapping": {
                "compiler": {
                    "adapter": "generic",
                    "output": "nodes.csv",
                    "merge_mode": "concat",
                },
                "sources": [
                    {
                        "file": "inventario.csv",
                        "encoding": "utf-8",
                        "delimiter": ";",
                        "columns": {
                            "site_id": "COD",
                            "lat": "LATITUDE",
                            "lon": "LONGITUDE",
                        },
                        "constants": {
                            "device_profile": "lorawan_meter",
                            "kind": "leaf",
                            "mount_height_m": 7.0,
                            "connected": False,
                            "can_route": False,
                            "rank": "inf",
                        },
                    }
                ],
            },
            "explanation": (
                "Mapeamento definido para teste."
            ),
        }

    def question(self):

        return {
            "action": "ask_user",
            "question": "Qual a tecnologia?",
            "fields": ["technology"],
        }

    def initialize(self):

        self.app._initialize(None)

        self.assertIsNotNone(
            self.state.agent
        )

        return self.state.agent

    def test_UI01_existing_nodes(self):

        self.write_canonical_nodes()

        agent = self.initialize()

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertTrue(
            self.state.nodes_ready
        )

        self.assertEqual(
            len(self.state.validated_rows),
            1,
        )

        self.assertFalse(
            self.app.send_button.disabled
        )

        self.assertTrue(
            self.app.confirm_button.disabled
        )

        self.assertTrue(
            self.app.generate_button.disabled
        )

        self.assertEqual(
            len(self.client.responses.calls),
            0,
        )

        # nodes.csv pronto nao implica cenario completo.
        self.assertFalse(
            self.app.validate_button.disabled
        )

        self.assertTrue(
            self.app.confirm_button.disabled
        )

        self.assertTrue(
            self.app.generate_button.disabled
        )

    def test_UI02_without_nodes(self):

        agent = self.initialize()

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assertFalse(
            self.state.nodes_ready
        )

        self.assertIsNone(
            self.state.conversation_session
        )

        self.assertFalse(
            self.app.send_button.disabled
        )

        self.assertIn(
            "NODES",
            self.app.phase_indicator.value,
        )

        self.assertFalse(
            self.state.nodes_path.exists()
        )

    def test_UI03_scenario_actions_blocked(self):

        self.initialize()

        self.assertTrue(
            self.app.confirm_button.disabled
        )

        self.assertTrue(
            self.app.generate_button.disabled
        )

        with patch(
            "cisei_scenario_sdk.notebook_app.app.confirm"
        ) as confirm_mock:

            self.app._confirm(None)

            confirm_mock.assert_not_called()

        with patch(
            "cisei_scenario_sdk.notebook_app.app.generate"
        ) as generate_mock:

            self.app._generate(None)

            generate_mock.assert_not_called()

        self.assertFalse(
            self.state.scenario_path.exists()
        )

    def test_UI04_mapping_presentation(self):

        self.client.responses.actions.append(
            self.proposal()
        )

        self.initialize()

        result = ui_agent.chat(
            self.state,
            "Proponha o mapeamento de teste.",
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        text = ui_agent.response_text(result)

        for expected in (
            "inventario.csv",
            "lorawan_meter",
            "row_count",
            "Confirmo o mapeamento do nodes.csv",
        ):

            self.assertIn(expected, text)

        self.assertIn("\n", text)

        self.assertFalse(
            self.state.nodes_path.exists()
        )

        self.assertFalse(
            self.state.nodes_ready
        )

    def test_UI05_transition_to_scenario(self):

        self.client.responses.actions.append(
            self.proposal()
        )

        agent = self.initialize()

        self.app.entry.value = (
            "Proponha o mapeamento de teste."
        )

        self.app._send(None)

        self.assertIsNotNone(
            agent.pending_nodes_mapping
        )

        self.app.entry.value = (
            "Confirmo o mapeamento do nodes.csv"
        )

        self.app._send(None)

        self.assertIs(
            self.state.agent,
            agent,
        )

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertTrue(
            self.state.nodes_ready
        )

        self.assertEqual(
            len(self.state.validated_rows),
            2,
        )

        self.assertIsNotNone(
            self.state.conversation_session
        )

        self.assertTrue(
            self.app.confirm_button.disabled
        )

        self.assertTrue(
            self.app.generate_button.disabled
        )

        self.assertIn(
            "SCENARIO",
            self.app.phase_indicator.value,
        )

        self.assertFalse(
            self.state.scenario_path.exists()
        )

        self.assertEqual(
            len(self.client.responses.calls),
            1,
        )

        # nodes.csv pronto nao implica cenario completo.
        self.assertFalse(
            self.app.validate_button.disabled
        )

        self.assertTrue(
            self.app.confirm_button.disabled
        )

        self.assertTrue(
            self.app.generate_button.disabled
        )

    def test_UI06_preserve_agent_and_history(self):

        self.client.responses.actions.append(
            self.question()
        )

        agent = self.initialize()

        self.app.entry.value = (
            "Analise os arquivos fornecidos."
        )

        self.app._send(None)

        history = list(agent.messages)

        self.assertTrue(history)

        self.app._initialize(None)

        self.assertIs(
            self.state.agent,
            agent,
        )

        self.assertEqual(
            agent.messages,
            history,
        )

        self.factory.assert_called_once()

    def test_UI07_preserve_instances_binding(self):

        self.write_canonical_nodes()

        self.initialize()

        session = (
            self.state.conversation_session
        )

        self.assertEqual(
            session.builder.spec["instances"],
            ui_agent.INSTANCE_BINDING,
        )

        with patch.object(
            session,
            "update",
            wraps=session.update,
        ) as update_mock:

            ui_agent.synchronize_agent_state(
                self.state
            )

            ui_agent.synchronize_agent_state(
                self.state
            )

            update_mock.assert_not_called()

        self.assertIs(
            self.state.conversation_session,
            session,
        )

    def test_UI08_preserve_existing_csv(self):

        self.write_canonical_nodes()

        original = (
            self.state.nodes_path.read_bytes()
        )

        self.app._prepare(None)

        self.initialize()

        self.app._prepare(None)

        self.assertEqual(
            self.state.nodes_path.read_bytes(),
            original,
        )

        self.assertTrue(
            self.state.nodes_ready
        )

        self.assertFalse(
            self.state.scenario_path.exists()
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
