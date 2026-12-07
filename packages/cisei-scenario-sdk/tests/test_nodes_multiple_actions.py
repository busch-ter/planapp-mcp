import json
import unittest

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)


class TestNodesMultipleActions(unittest.TestCase):

    def setUp(self):

        self.agent = object.__new__(
            ScenarioAgentOpenAI
        )

    def action(self, filename="instalacoes.csv"):

        return {
            "action": "inspect_nodes_source",
            "tool": "inspect_source",
            "arguments": {"filename": filename},
        }

    def decode(self, output):

        return self.agent._decode_nodes_response(output)

    def reject(self, output):

        with self.assertRaises(ScenarioAgentOpenAIError):
            self.decode(output)

    def test_nm01_original_failure(self):

        output = (
            json.dumps(self.action())
            + json.dumps(self.action("localizacao.csv"))
        )

        result = self.decode(output)

        self.assertEqual(
            result["action"],
            "inspect_nodes_sources",
        )

        self.assertEqual(
            [
                call["arguments"]["filename"]
                for call in result["calls"]
            ],
            ["instalacoes.csv", "localizacao.csv"],
        )

    def test_nm02_explicit_batch(self):

        result = self.decode(json.dumps({
            "action": "inspect_nodes_sources",
            "calls": [
                {"tool": "list_sources", "arguments": {}},
                {
                    "tool": "inspect_source",
                    "arguments": {
                        "filename": "localizacao.csv",
                    },
                },
            ],
        }))

        self.assertEqual(len(result["calls"]), 2)

    def test_nm03_single_investigation(self):

        result = self.decode(json.dumps(self.action()))

        self.assertEqual(len(result["calls"]), 1)

    def test_nm04_single_question(self):

        action = {
            "action": "ask_user",
            "question": "Qual o perfil?",
            "fields": ["device_profile"],
        }

        self.assertEqual(
            self.decode(json.dumps(action)),
            action,
        )

    def test_nm05_mixed_actions_deferred(self):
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

    def test_nm06_multiple_proposals_rejected(self):

        action = {
            "action": "propose_nodes_mapping",
            "mapping": {},
        }

        self.reject(json.dumps(action) * 2)

    def test_nm07_unknown_tool_rejected(self):

        action = self.action()
        action["tool"] = "execute_python"

        self.reject(
            json.dumps(self.action())
            + json.dumps(action)
        )

    def test_nm08_excessive_calls_rejected(self):

        self.reject(
            json.dumps(self.action())
            * (self.agent.MAX_NODES_TOOL_CALLS + 1)
        )

    def test_nm09_malformed_suffix_rejected(self):

        self.reject(
            json.dumps(self.action()) + '{"action":'
        )

    def test_nm10_invalid_arguments_rejected(self):

        action = self.action()
        action["arguments"] = ["arquivo.csv"]

        self.reject(json.dumps(action))

    def test_nm11_empty_batch_rejected(self):

        self.reject(json.dumps({
            "action": "inspect_nodes_sources",
            "calls": [],
        }))

    def test_nm12_non_object_rejected(self):

        self.reject(json.dumps(self.action()) + "[]")

    def test_nm13_exact_limit_accepted(self):

        result = self.decode(
            "".join(
                json.dumps(self.action(f"fonte_{i}.csv"))
                for i in range(
                    self.agent.MAX_NODES_TOOL_CALLS
                )
            )
        )

        self.assertEqual(
            len(result["calls"]),
            self.agent.MAX_NODES_TOOL_CALLS,
        )

    def test_nm14_invalid_action_type_rejected(self):

        self.reject(json.dumps({
            "action": ["inspect_nodes_source"],
        }))

    def test_nm15_forbidden_action_rejected(self):

        self.reject(json.dumps({
            "action": "finalize",
        }))

    def test_nm16_whitespace_between_objects(self):

        result = self.decode(
            json.dumps(self.action())
            + "\n\n  "
            + json.dumps(self.action("localizacao.csv"))
        )

        self.assertEqual(len(result["calls"]), 2)


if __name__ == "__main__":
    unittest.main()
