import unittest

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)


class NodesRawAuthorizationTests(unittest.TestCase):

    AUTHORIZATION = (
        "Autorizo o envio dos valores originais "
        "das fontes deste projeto para a LLM."
    )

    def new_agent(self, phase=None):
        agent = ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

        agent.phase = (
            agent.PHASE_NODES
            if phase is None
            else phase
        )

        agent.nodes_allow_raw_values = False

        return agent

    def setUp(self):
        self.agent = self.new_agent()

    def authorize(self, message):
        return self.agent._authorize_nodes_raw_values(
            message
        )

    def assert_blocked(self, message):
        self.assertFalse(self.authorize(message))
        self.assertIs(
            self.agent.nodes_allow_raw_values,
            False,
        )

    def test_RA01_explicit_authorization(self):
        self.assertTrue(
            self.authorize(self.AUTHORIZATION)
        )
        self.assertIs(
            self.agent.nodes_allow_raw_values,
            True,
        )

    def test_RA02_case_normalization(self):
        self.assertTrue(
            self.authorize(
                self.AUTHORIZATION.upper()
            )
        )

    def test_RA03_whitespace_normalization(self):
        message = (
            "  "
            + self.AUTHORIZATION.replace(" ", "  ")
            + "\n"
        )

        self.assertTrue(self.authorize(message))

    def test_RA04_without_final_period(self):
        self.assertTrue(
            self.authorize(
                self.AUTHORIZATION.rstrip(".")
            )
        )

    def test_RA05_negative_authorization(self):
        self.assert_blocked(
            "Nao autorizo o envio dos valores originais "
            "das fontes deste projeto para a LLM."
        )

    def test_RA06_ambiguous_authorization(self):
        self.assert_blocked(
            "Pode investigar os arquivos."
        )

    def test_RA07_question_is_not_authorization(self):
        self.assert_blocked(
            self.AUTHORIZATION.rstrip(".") + "?"
        )

    def test_RA08_quoted_authorization(self):
        self.assert_blocked(
            '"' + self.AUTHORIZATION + '"'
        )

    def test_RA09_embedded_authorization(self):
        self.assert_blocked(
            "Exemplo de mensagem: "
            + self.AUTHORIZATION
        )

    def test_RA10_empty_message(self):
        self.assert_blocked("")

    def test_RA11_invalid_message_type(self):
        for message in (
            None,
            True,
            1,
            [],
            {},
        ):
            with self.subTest(message=message):
                self.assert_blocked(message)

    def test_RA12_scenario_phase_blocked(self):
        self.agent.phase = "SCENARIO"

        self.assert_blocked(
            self.AUTHORIZATION
        )

    def test_RA13_unknown_phase_blocked(self):
        self.agent.phase = "UNKNOWN"

        self.assert_blocked(
            self.AUTHORIZATION
        )

    def test_RA14_session_isolation(self):
        another_agent = self.new_agent()

        self.assertTrue(
            self.authorize(self.AUTHORIZATION)
        )

        self.assertIs(
            self.agent.nodes_allow_raw_values,
            True,
        )

        self.assertIs(
            another_agent.nodes_allow_raw_values,
            False,
        )

    def test_RA15_idempotent_authorization(self):
        self.assertTrue(
            self.authorize(self.AUTHORIZATION)
        )

        self.assertTrue(
            self.authorize(self.AUTHORIZATION)
        )

        self.assertIs(
            self.agent.nodes_allow_raw_values,
            True,
        )

    def test_RA16_mapping_confirmation_independent(self):
        self.assert_blocked(
            "Confirmo o mapeamento do nodes.csv"
        )

    def test_RA17_authorization_not_mapping_approval(self):
        pending = {
            "mapping": {"example": True}
        }

        self.agent.pending_nodes_mapping = pending

        self.assertTrue(
            self.authorize(self.AUTHORIZATION)
        )

        # O reconhecedor apenas concede autorizacao.
        # A invalidacao da proposta pertence a _chat_nodes.
        self.assertIs(
            self.agent.pending_nodes_mapping,
            pending,
        )

    def test_RA18_normal_message_preserves_permission(self):
        self.assertTrue(
            self.authorize(self.AUTHORIZATION)
        )

        self.assertFalse(
            self.authorize(
                "Investigue as alturas dos equipamentos."
            )
        )

        self.assertIs(
            self.agent.nodes_allow_raw_values,
            True,
        )


if __name__ == "__main__":
    unittest.main()
