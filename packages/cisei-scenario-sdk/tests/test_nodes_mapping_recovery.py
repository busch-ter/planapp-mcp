import unittest

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)


class NodesMappingRecoveryTests(unittest.TestCase):

    def setUp(self):

        self.agent = object.__new__(
            ScenarioAgentOpenAI
        )

    def test_NR01_contract_detail(self):

        error = ValueError(
            "Campo compiler.merge_mode invalido"
        )

        diagnostic = (
            self.agent._nodes_mapping_diagnostic(
                error,
                "contract",
            )
        )

        self.assertEqual(
            diagnostic["stage"],
            "contract",
        )

        self.assertIn(
            "compiler.merge_mode",
            diagnostic["detail"],
        )

    def test_NR02_original_cause(self):

        try:

            try:

                raise ValueError(
                    "Campo sources.columns invalido"
                )

            except ValueError as cause:

                raise ScenarioAgentOpenAIError(
                    "Contrato rejeitado"
                ) from cause

        except ScenarioAgentOpenAIError as error:

            diagnostic = (
                self.agent._nodes_mapping_diagnostic(
                    error,
                    "contract",
                )
            )

        self.assertIn(
            "sources.columns",
            diagnostic["detail"],
        )

    def test_NR03_no_raw_record_values(self):

        error = ValueError(
            "Identificador duplicado: SEGREDO_123"
        )

        diagnostic = (
            self.agent._nodes_mapping_diagnostic(
                error,
                "experimental_compilation",
            )
        )

        self.assertNotIn(
            "SEGREDO_123",
            str(diagnostic),
        )

        self.assertIn(
            "duplicados",
            diagnostic["detail"],
        )

    def test_NR04_conflicting_values(self):

        diagnostic = (
            self.agent._nodes_mapping_diagnostic(
                ValueError(
                    "Conflito: valor privado 123456"
                ),
                "experimental_compilation",
            )
        )

        self.assertIn(
            "conflitantes",
            diagnostic["detail"],
        )

        self.assertNotIn(
            "123456",
            str(diagnostic),
        )

    def test_NR05_unknown_error_redacted(self):

        diagnostic = (
            self.agent._nodes_mapping_diagnostic(
                ValueError(
                    "SEGREDO_DESCONHECIDO"
                ),
                "experimental_compilation",
            )
        )

        self.assertNotIn(
            "SEGREDO_DESCONHECIDO",
            str(diagnostic),
        )

    def test_NR06_retry_limit(self):

        self.assertEqual(
            self.agent.MAX_NODES_MAPPING_RETRIES,
            3,
        )

        self.assertEqual(
            self.agent.MAX_NODES_TOOL_CALLS,
            24,
        )

    def test_NR07_contract_detail_bounded(self):

        diagnostic = (
            self.agent._nodes_mapping_diagnostic(
                ValueError("X" * 10000),
                "contract",
            )
        )

        self.assertLessEqual(
            len(diagnostic["detail"]),
            3000,
        )


if __name__ == "__main__":
    unittest.main()
