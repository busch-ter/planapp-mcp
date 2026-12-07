import json
import unittest

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)


class MixedActionsTests(unittest.TestCase):

    def setUp(self):
        self.agent = ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

    def investigation(self):
        return {
            "action": "inspect_nodes_source",
            "tool": "list_sources",
            "arguments": {},
        }

    def question(self):
        return {
            "action": "ask_user",
            "question": "Pergunta prematura",
            "fields": [],
        }

    def proposal(self):
        return {
            "action": "propose_nodes_mapping",
            "mapping": {"premature": True},
        }

    def decode(self, *objects):
        return self.agent._decode_nodes_response(
            "\n".join(
                json.dumps(obj)
                for obj in objects
            )
        )

    def assert_investigation_only(self, result):
        self.assertEqual(
            set(result),
            {"action", "calls"},
        )
        self.assertEqual(
            result["action"],
            "inspect_nodes_sources",
        )
        self.assertEqual(
            result["calls"],
            [
                {
                    "tool": "list_sources",
                    "arguments": {},
                }
            ],
        )

    def test_MA01_investigation_then_question(self):
        self.assert_investigation_only(
            self.decode(
                self.investigation(),
                self.question(),
            )
        )

    def test_MA02_question_then_investigation(self):
        self.assert_investigation_only(
            self.decode(
                self.question(),
                self.investigation(),
            )
        )

    def test_MA03_investigation_then_proposal(self):
        self.assert_investigation_only(
            self.decode(
                self.investigation(),
                self.proposal(),
            )
        )

    def test_MA04_proposal_then_investigation(self):
        self.assert_investigation_only(
            self.decode(
                self.proposal(),
                self.investigation(),
            )
        )

    def test_MA05_deduplicate_mixed_investigations(self):
        self.assert_investigation_only(
            self.decode(
                self.investigation(),
                self.question(),
                self.investigation(),
            )
        )

    def test_MA06_multiple_questions_rejected(self):
        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                self.investigation(),
                self.question(),
                self.question(),
            )

    def test_MA07_question_and_proposal_rejected(self):
        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                self.investigation(),
                self.question(),
                self.proposal(),
            )

    def test_MA08_multiple_proposals_rejected(self):
        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                self.investigation(),
                self.proposal(),
                self.proposal(),
            )

    def test_MA09_forbidden_action_rejected(self):
        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                self.investigation(),
                {"action": "finalize"},
            )

    def test_MA10_invalid_tool_rejected(self):
        invalid = self.investigation()
        invalid["tool"] = "delete_source"

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                self.investigation(),
                self.question(),
                invalid,
            )

    def test_MA11_invalid_arguments_rejected(self):
        invalid = self.investigation()
        invalid["arguments"] = []

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                self.question(),
                invalid,
            )

    def test_MA12_malformed_suffix_rejected(self):
        output = (
            json.dumps(self.investigation())
            + json.dumps(self.question())
            + "{invalid"
        )

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.agent._decode_nodes_response(
                output
            )

    def test_MA13_terminal_only_preserved(self):
        question = self.question()

        self.assertEqual(
            self.decode(question),
            question,
        )

    def test_MA14_batch_with_question(self):
        batch = {
            "action": "inspect_nodes_sources",
            "calls": [
                {
                    "tool": "list_sources",
                    "arguments": {},
                }
            ],
        }

        self.assert_investigation_only(
            self.decode(
                batch,
                self.question(),
            )
        )

    def test_MA15_total_budget_before_dedup(self):
        limit = self.agent.MAX_NODES_TOOL_CALLS

        batch = {
            "action": "inspect_nodes_sources",
            "calls": [
                {
                    "tool": "list_sources",
                    "arguments": {},
                }
                for _ in range(limit)
            ],
        }

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):
            self.decode(
                batch,
                self.investigation(),
                self.question(),
            )


if __name__ == "__main__":
    unittest.main()
