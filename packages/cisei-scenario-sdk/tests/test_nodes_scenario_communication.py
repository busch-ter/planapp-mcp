"""Regressao da comunicacao natural na fase SCENARIO."""

import unittest

from unittest.mock import Mock

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)

from cisei_scenario_sdk.notebook_app.agent import (
    response_text,
)


class ScenarioCommunicationTests(unittest.TestCase):

    def setUp(self):

        self.agent = object.__new__(
            ScenarioAgentOpenAI
        )

        self.agent.phase = (
            self.agent.PHASE_SCENARIO
        )

        self.agent.scenario_agent = Mock()

        self.agent.pending_question = {
            "question": "Qual a potencia?",
            "fields": ["interfaces.tx_power_dbm"],
        }

        self.agent.explicit_requirements = {}

    def apply(self, action, message="Mensagem de teste"):

        return self.agent._apply_action(
            action,
            message,
        )

    def test_SC01_technical_answer(self):

        answer = (
            "O contextualizador nao documenta "
            "uma metrica nativa para LoRaWAN."
        )

        result = self.apply({
            "action": "answer_user",
            "message": answer,
        })

        self.assertEqual(
            result,
            {
                "action": "answer_user",
                "message": answer,
            },
        )

        self.assertEqual(
            response_text(result),
            answer,
        )

    def test_SC02_answer_does_not_modify_scenario(self):

        before = dict(
            self.agent.pending_question
        )

        self.apply({
            "action": "answer_user",
            "message": "Resposta exclusivamente tecnica.",
        })

        self.assertEqual(
            self.agent.scenario_agent.mock_calls,
            [],
        )

        self.assertEqual(
            self.agent.pending_question,
            before,
        )

        self.assertEqual(
            self.agent.explicit_requirements,
            {},
        )

    def test_SC03_invalid_answers_rejected(self):

        for value in (
            None,
            "",
            "   ",
            123,
            [],
            {},
            "x" * 32769,
        ):

            with self.subTest(value_type=type(value)):

                with self.assertRaises(
                    ScenarioAgentOpenAIError
                ):

                    self.apply({
                        "action": "answer_user",
                        "message": value,
                    })

        self.assertEqual(
            self.agent.scenario_agent.mock_calls,
            [],
        )

    def test_SC04_update_preserves_deterministic_result(self):

        original = {
            "action": "collect_missing_fields",
            "missing": ["metrics.<at_least_one>"],
            "valid": False,
            "complete": False,
        }

        self.agent.scenario_agent.process_update.return_value = (
            original
        )

        updates = {
            "scenario": {
                "working_crs": "EPSG:31982",
            },
        }

        result = self.apply({
            "action": "update_scenario",
            "updates": updates,
            "message": "Recebi o CRS informado.",
        })

        self.agent.scenario_agent.process_update.assert_called_once_with(
            updates
        )

        self.assertEqual(
            result["assistant_message"],
            "Recebi o CRS informado.",
        )

        for key, value in original.items():

            self.assertEqual(
                result[key],
                value,
            )

        self.assertNotIn(
            "assistant_message",
            original,
        )

        self.assertIsNone(
            self.agent.pending_question
        )

    def test_SC05_legacy_update_remains_compatible(self):

        original = {
            "action": "collect_missing_fields",
            "missing": ["metrics.<at_least_one>"],
        }

        self.agent.scenario_agent.process_update.return_value = (
            original
        )

        result = self.apply({
            "action": "update_scenario",
            "updates": {
                "scenario": {
                    "working_crs": "EPSG:31982",
                },
            },
        })

        self.assertEqual(result, original)

    def test_SC06_invalid_update_message_blocks_mutation(self):

        for value in (
            "",
            "   ",
            123,
            [],
            {},
            "x" * 32769,
        ):

            with self.subTest(value_type=type(value)):

                with self.assertRaises(
                    ScenarioAgentOpenAIError
                ):

                    self.apply({
                        "action": "update_scenario",
                        "updates": {
                            "scenario": {
                                "working_crs": "EPSG:31982",
                            },
                        },
                        "message": value,
                    })

        self.agent.scenario_agent.process_update.assert_not_called()

    def test_SC07_natural_missing_fields(self):

        result = response_text(
            {
                "action": "collect_missing_fields",
                "missing": [
                    "antennas.<at_least_one>",
                    "interfaces.<at_least_one>",
                    "metrics.<at_least_one>",
                ],
            },
            status={
                "valid": False,
                "complete": False,
                "nodes_ready": True,
            },
        )

        self.assertIn("antenas", result)
        self.assertIn("frequência", result)
        self.assertIn("potência", result)
        self.assertIn("Métrica", result)

        self.assertNotIn(
            "<at_least_one>",
            result,
        )

    def test_SC08_effective_state_has_priority(self):

        result = response_text(
            {
                "action": "collect_missing_fields",
                "missing": ["metrics.<at_least_one>"],
                "assistant_message": "Requisitos recebidos.",
            },
            status={
                "valid": True,
                "complete": True,
                "confirmed": False,
                "nodes_ready": True,
                "missing": [],
                "errors": [],
            },
        )

        self.assertIn(
            "Requisitos recebidos.",
            result,
        )

        self.assertIn(
            "válido e completo",
            result,
        )

        self.assertNotIn(
            "Ainda precisamos definir",
            result,
        )

        self.assertNotIn(
            "completo e confirmado",
            result,
        )

    def test_SC09_validation_errors_remain_visible(self):

        result = response_text(
            {
                "action": "collect_missing_fields",
                "assistant_message": "Requisitos recebidos.",
            },
            status={
                "valid": False,
                "complete": False,
                "confirmed": False,
                "nodes_ready": True,
                "missing": [],
                "errors": [
                    "Perfil lorawan_meter ausente."
                ],
            },
        )

        self.assertIn(
            "inconsistências na validação",
            result,
        )

        self.assertNotIn(
            "válido e completo",
            result,
        )

    def test_SC10_nodes_not_ready(self):

        result = response_text(
            {
                "action": "update_scenario",
            },
            status={
                "nodes_ready": False,
                "valid": False,
                "complete": False,
            },
        )

        self.assertIn(
            "nodes.csv ainda não está pronto",
            result,
        )

    def test_SC11_existing_questions_preserved(self):

        result = self.apply({
            "action": "ask_user",
            "question": "Qual a potência de transmissão?",
            "fields": [
                "interfaces.tx_power_dbm"
            ],
        })

        self.assertEqual(
            response_text(result),
            "Qual a potência de transmissão?",
        )

        self.assertEqual(
            self.agent.pending_question["fields"],
            ["interfaces.tx_power_dbm"],
        )

    def test_SC12_scenario_prompt_contract(self):

        prompt = self.agent._system_prompt()

        self.assertIn("answer_user", prompt)
        self.assertIn("update_scenario", prompt)
        self.assertIn("ask_user", prompt)
        self.assertIn("confirm", prompt)
        self.assertIn("finalize", prompt)
        self.assertIn("linguagem natural", prompt)

    def test_SC13_nodes_prompt_remains_separate(self):

        self.agent.phase = (
            self.agent.PHASE_NODES
        )

        prompt = self.agent._system_prompt()

        self.assertIn(
            "propose_nodes_mapping",
            prompt,
        )

        self.assertIn(
            "rank=inf",
            prompt,
        )

        self.assertNotIn(
            '"action":"answer_user"',
            prompt,
        )

    def test_SC14_confirmation_guard_preserved(self):

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            self.apply(
                {"action": "confirm"},
                "Qual a frequência de operação?",
            )

        self.agent.scenario_agent.process_confirmation.assert_not_called()

    def test_SC15_finalization_guard_preserved(self):

        self.agent.scenario_agent.conversation_state.return_value = {
            "valid": True,
            "complete": True,
            "confirmed": False,
            "next_action": "confirm",
        }

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            self.apply(
                {"action": "finalize"},
                "Finalize o cenário.",
            )

        self.agent.scenario_agent.process_finalize.assert_not_called()


if __name__ == "__main__":
    unittest.main()
