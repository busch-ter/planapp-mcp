import json
import unittest

from unittest.mock import Mock

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)


class NodesBatchRecoveryTests(unittest.TestCase):

    def setUp(self):

        self.agent = object.__new__(
            ScenarioAgentOpenAI
        )

        self.agent._pending_exchange = None

    def call(self, filename, column="ID"):

        return {
            "tool": "profile_column",
            "arguments": {
                "filename": filename,
                "column": column,
            },
        }

    def batch(self, calls):

        return {
            "action": "inspect_nodes_sources",
            "calls": calls,
        }

    def decode(self, *objects):

        return self.agent._decode_nodes_response(
            "".join(
                json.dumps(obj)
                for obj in objects
            )
        )

    def test_NB01_real_duplicated_batch(self):

        calls = [
            self.call(
                "cadastro_equipamentos.csv",
                "COD_ATIVO",
            ),
            self.call(
                "cadastro_equipamentos.csv",
                "TIPO_ATIVO",
            ),
            self.call(
                "instalacoes.csv",
                "ID_EQUIP",
            ),
            self.call(
                "instalacoes.csv",
                "ALTURA_METROS",
            ),
            self.call(
                "localizacao.csv",
                "IDENTIFICADOR",
            ),
            self.call(
                "localizacao.csv",
                "LATITUDE",
            ),
            self.call(
                "localizacao.csv",
                "LONGITUDE",
            ),
        ]

        batch = self.batch(calls)

        result = self.decode(batch, batch)

        self.assertEqual(result["calls"], calls)
        self.assertEqual(len(result["calls"]), 7)

    def test_NB02_distinct_batches(self):

        a = self.call("a.csv")
        b = self.call("b.csv")

        result = self.decode(
            self.batch([a]),
            self.batch([b]),
        )

        self.assertEqual(result["calls"], [a, b])

    def test_NB03_partial_overlap(self):

        a = self.call("a.csv")
        b = self.call("b.csv")
        c = self.call("c.csv")

        result = self.decode(
            self.batch([a, b]),
            self.batch([b, c]),
        )

        self.assertEqual(result["calls"], [a, b, c])

    def test_NB04_duplicate_inside_batch(self):

        a = self.call("a.csv")

        result = self.decode(
            self.batch([a, a, a])
        )

        self.assertEqual(result["calls"], [a])

    def test_NB05_single_and_batch(self):

        a = self.call("a.csv")
        b = self.call("b.csv")

        result = self.decode(
            {
                "action": "inspect_nodes_source",
                **a,
            },
            self.batch([a, b]),
        )

        self.assertEqual(result["calls"], [a, b])

    def test_NB06_mixed_question_deferred(self):
        import json

        from cisei_scenario_sdk.scenario_agent_openai import (
            ScenarioAgentOpenAI,
        )

        agent = ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

        investigation = {
            "action": "inspect_nodes_source",
            "tool": "list_sources",
            "arguments": {},
        }

        question = {
            "action": "ask_user",
            "question": "Pergunta prematura",
            "fields": [],
        }

        result = agent._decode_nodes_response(
            json.dumps(investigation)
            + json.dumps(question)
        )

        self.assertEqual(
            result,
            {
                "action": "inspect_nodes_sources",
                "calls": [
                    {
                        "tool": "list_sources",
                        "arguments": {},
                    }
                ],
            },
        )

        self.assertNotIn("question", result)
        self.assertNotIn("fields", result)

    def test_NB07_invalid_second_batch(self):

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            self.decode(
                self.batch([self.call("a.csv")]),
                self.batch([
                    {
                        "tool": "execute_python",
                        "arguments": {},
                    }
                ]),
            )

    def test_NB08_combined_limit(self):

        limit = self.agent.MAX_NODES_TOOL_CALLS

        a = [
            self.call(f"a{i}.csv")
            for i in range(limit)
        ]

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            self.decode(
                self.batch(a),
                self.batch([self.call("extra.csv")]),
            )

    def test_NB09_recovery_success(self):

        expected = {
            "action": "ask_user",
            "question": "Qual o perfil?",
        }

        self.agent._request_model = Mock(
            side_effect=[
                ScenarioAgentOpenAIError(
                    "Resposta JSON invalida."
                ),
                expected,
            ]
        )

        result = (
            self.agent
            ._request_nodes_model_with_recovery(
                "Investigue as fontes."
            )
        )

        self.assertEqual(result, expected)

        self.assertEqual(
            self.agent._request_model.call_count,
            2,
        )

        retry = (
            self.agent._request_model
            .call_args.args[0]
        )

        self.assertIn(
            "CORRECAO DO PROTOCOLO",
            retry,
        )

    def test_NB10_recovery_limit(self):

        self.agent._request_model = Mock(
            side_effect=ScenarioAgentOpenAIError(
                "Resposta invalida."
            )
        )

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            self.agent._request_nodes_model_with_recovery(
                "Investigue."
            )

        self.assertEqual(
            self.agent._request_model.call_count,
            3,
        )

    def test_NB11_transport_not_retried(self):

        self.agent._request_model = Mock(
            side_effect=ScenarioAgentOpenAIError(
                "OpenAI request failed: timeout"
            )
        )

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            self.agent._request_nodes_model_with_recovery(
                "Investigue."
            )

        self.assertEqual(
            self.agent._request_model.call_count,
            1,
        )

    def test_NB12_increased_budget(self):

        self.assertEqual(
            self.agent.MAX_NODES_TOOL_CALLS,
            24,
        )


if __name__ == "__main__":
    unittest.main()
