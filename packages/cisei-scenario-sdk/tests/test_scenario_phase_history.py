import unittest
from copy import deepcopy

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)


class ScenarioPhaseHistoryTests(unittest.TestCase):

    def setUp(self):
        self.agent = ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

        self.agent.phase = self.agent.PHASE_SCENARIO

        self.agent.messages = [
            {
                "role": "user",
                "content": (
                    "MENSAGEM ATUAL DO USUÁRIO\n"
                    "Utilizar LTE em 450 MHz.\n\n"
                    "CONTEXTO ATUAL DA APLICAÇÃO\n"
                    '{"phase":"NODES","rank":"inf"}'
                ),
            },
            {
                "role": "assistant",
                "content": (
                    '{"action":"propose_nodes_mapping",'
                    '"rank":"inf"}'
                ),
            },
            {
                "role": "user",
                "content": "Confirmo o mapeamento do nodes.csv",
            },
            {
                "role": "user",
                "content": "Potencia de transmissao de 43 dBm.",
            },
            {
                "role": "assistant",
                "content": '{"action":"update_scenario"}',
            },
        ]

        self.agent._nodes_history_boundary = 3

    def test_PH01_nodes_history_unchanged(self):
        self.agent.phase = self.agent.PHASE_NODES

        self.assertEqual(
            self.agent._model_history(),
            self.agent.messages,
        )

    def test_PH02_preserve_user_requirements(self):
        history = self.agent._model_history()

        self.assertEqual(
            history[0]["content"],
            "Utilizar LTE em 450 MHz.",
        )

    def test_PH03_remove_old_application_context(self):
        history = self.agent._model_history()

        self.assertNotIn(
            "CONTEXTO ATUAL DA APLICAÇÃO",
            history[0]["content"],
        )

        self.assertNotIn(
            '"rank":"inf"',
            history[0]["content"],
        )

    def test_PH04_remove_nodes_assistant_actions(self):
        history = self.agent._model_history()

        self.assertFalse(
            any(
                "propose_nodes_mapping" in item["content"]
                for item in history
            )
        )

    def test_PH05_preserve_scenario_messages(self):
        history = self.agent._model_history()

        self.assertEqual(
            history[-2:],
            self.agent.messages[-2:],
        )

    def test_PH06_preserve_original_history(self):
        before = deepcopy(self.agent.messages)

        self.agent._model_history()

        self.assertEqual(self.agent.messages, before)

    def test_PH07_direct_scenario_session(self):
        self.agent._nodes_history_boundary = 0

        self.assertEqual(
            self.agent._model_history(),
            self.agent.messages,
        )

    def test_PH08_empty_history(self):
        self.agent.messages = []
        self.agent._nodes_history_boundary = 0

        self.assertEqual(
            self.agent._model_history(), []
        )

    def test_PH09_preserve_explicit_rank_requirement(self):
        self.agent.messages = [{
            "role": "user",
            "content": "Definir rank 0.0 no perfil da torre.",
        }]

        self.agent._nodes_history_boundary = 1

        self.assertEqual(
            self.agent._model_history(),
            self.agent.messages,
        )

    def test_PH10_semantic_contract(self):
        prompt = self.agent._system_prompt()

        self.assertIn(
            "SEPARAÇÃO SEMÂNTICA ENTRE NODES E SCENARIO",
            prompt,
        )

        self.assertIn(
            "Não converta rank infinito em zero.",
            prompt,
        )


if __name__ == "__main__":
    unittest.main()
