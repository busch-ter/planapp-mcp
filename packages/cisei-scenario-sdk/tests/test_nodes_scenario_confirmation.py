"""Regression tests for effective scenario confirmation."""

import ast
import inspect
import unittest
from cisei_scenario_sdk.i18n import Translator

from types import SimpleNamespace
from unittest.mock import Mock, patch

from cisei_scenario_sdk.notebook_app.agent import (
    response_text,
)

from cisei_scenario_sdk.notebook_app import (
    workflow,
    app,
)


class TestScenarioConfirmation(unittest.TestCase):

    def setUp(self):
        self.translator = Translator('pt')

        self.response = {
            "action": "confirm",
        }

        self.ready = {
            "phase": "SCENARIO",
            "nodes_ready": True,
            "valid": True,
            "complete": True,
            "confirmed": True,
        }

        self.state = SimpleNamespace(
            conversation_session=SimpleNamespace(
                confirm=Mock(),
            ),
        )

    def assert_no_success(self, text):

        self.assertNotIn(
            "confirmado com sucesso",
            text,
        )

    # --------------------------------------------------
    # SCF01: confirmacao efetiva
    # --------------------------------------------------

    def test_SCF01_confirmed(self):

        text = response_text(
            self.response,
            status=self.ready,
        )

        self.assertIn(
            "confirmado com sucesso",
            text,
        )

    # --------------------------------------------------
    # SCF02: confirmacao nao efetivada
    # --------------------------------------------------

    def test_SCF02_not_confirmed(self):

        text = response_text(
            self.response,
            status={
                **self.ready,
                "confirmed": False,
            },
        )

        self.assertIn("não confirmado", text)

        self.assert_no_success(text)

    # --------------------------------------------------
    # SCF03: cenario invalido
    # --------------------------------------------------

    def test_SCF03_invalid(self):

        text = response_text(
            self.response,
            status={
                **self.ready,
                "valid": False,
            },
        )

        self.assertIn(
            "validação não foi aprovada",
            text,
        )

        self.assert_no_success(text)

    # --------------------------------------------------
    # SCF04: cenario incompleto
    # --------------------------------------------------

    def test_SCF04_incomplete(self):

        text = response_text(
            self.response,
            status={
                **self.ready,
                "complete": False,
            },
        )

        self.assertIn(
            "parâmetros pendentes",
            text,
        )

        self.assert_no_success(text)

    # --------------------------------------------------
    # SCF05: fase NODES
    # --------------------------------------------------

    def test_SCF05_nodes_not_ready(self):

        text = response_text(
            self.response,
            status={
                **self.ready,
                "nodes_ready": False,
            },
        )

        self.assertIn(
            "nodes.csv ainda não está pronto",
            text,
        )

        self.assert_no_success(text)

    # --------------------------------------------------
    # SCF06: estado indisponivel
    # --------------------------------------------------

    def test_SCF06_missing_status(self):

        for status in (None, {}, False, "invalid"):

            with self.subTest(status=status):

                text = response_text(
                    self.response,
                    status=status,
                )

                self.assert_no_success(text)

        self.assertIn(
            "não foi verificado",
            response_text(self.response),
        )

    # --------------------------------------------------
    # SCF07: outras respostas preservadas
    # --------------------------------------------------

    def test_SCF07_other_responses(self):

        question = {
            "action": "ask_user",
            "question": "Qual a frequência?",
        }

        self.assertEqual(
            response_text(
                question,
                status=self.ready,
            ),
            "Qual a frequência?",
        )

        self.assertEqual(
            response_text(question),
            "Qual a frequência?",
        )

    # --------------------------------------------------
    # SCF08: workflow bloqueado em NODES
    # --------------------------------------------------

    def test_SCF08_workflow_nodes_block(self):

        with patch.object(
            workflow,
            "conversation_state",
            return_value={
                **self.ready,
                "nodes_ready": False,
            },
        ), patch.object(
            workflow,
            "chat",
        ) as chat:

            with self.assertRaisesRegex(
                RuntimeError,
                "nodes.csv",
            ):

                workflow.confirm(self.state, translator=self.translator)

            chat.assert_not_called()

    # --------------------------------------------------
    # SCF09: workflow sem confirmacao efetiva
    # --------------------------------------------------

    def test_SCF09_workflow_not_confirmed(self):

        pending = {
            **self.ready,
            "confirmed": False,
        }

        with patch.object(
            workflow,
            "conversation_state",
            side_effect=[
                pending,
                pending,
            ],
        ), patch.object(
            workflow,
            "validate_current",
            return_value={
                "validation_ok": True,
                "errors": [],
                "missing": [],
            },
        ) as validate, patch.object(
            workflow,
            "chat",
        ) as chat:

            with self.assertRaisesRegex(
                RuntimeError,
                "não confirmou",
            ):
                workflow.confirm(self.state, translator=self.translator)

            validate.assert_called_once_with(self.state, translator=self.translator)

            self.state.conversation_session.confirm.assert_called_once_with()

            chat.assert_not_called()

        self.assertNotIn(
            "confirmation_succeeded",
            self.response,
        )

    # --------------------------------------------------
    # SCF10: workflow confirmado
    # --------------------------------------------------

    def test_SCF10_workflow_confirmed(self):

        with patch.object(
            workflow,
            "conversation_state",
            side_effect=[
                {
                    **self.ready,
                    "confirmed": False,
                },
                self.ready,
            ],
        ), patch.object(
            workflow,
            "validate_current",
            return_value={
                "validation_ok": True,
                "errors": [],
                "missing": [],
            },
        ) as validate, patch.object(
            workflow,
            "chat",
        ) as chat:

            def confirm_session():
                validate.assert_called_once_with(self.state, translator=self.translator)

            self.state.conversation_session.confirm.side_effect = (
                confirm_session
            )

            result = workflow.confirm(self.state, translator=self.translator)

            self.state.conversation_session.confirm.assert_called_once_with()

            chat.assert_not_called()

        self.assertEqual(
            result["action"],
            "confirm",
        )

        self.assertIs(
            result["confirmation_succeeded"],
            True,
        )

        self.assertIn(
            "geração do scenario.toml permanece pendente",
            result["assistant_message"],
        )

    # --------------------------------------------------
    # SCF11: estado efetivo encaminhado pela interface
    # --------------------------------------------------

    def test_SCF11_interface_passes_status(self):

        tree = ast.parse(
            inspect.getsource(app)
        )

        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_response_text"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
        ]

        self.assertGreaterEqual(len(calls), 2)

        wrappers = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node.name == "_response_text"
        ]

        self.assertEqual(len(wrappers), 1)

        forwarded = [
            node for node in ast.walk(wrappers[0])
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "response_text"
        ]

        self.assertEqual(len(forwarded), 1)

        forwarded_keywords = {
            item.arg: ast.unparse(item.value)
            for item in forwarded[0].keywords
        }

        self.assertEqual(
            forwarded_keywords.get("status"),
            "status",
        )

        self.assertEqual(
            forwarded_keywords.get("translator"),
            "self.translator",
        )

        for call in calls:

            with self.subTest(line=call.lineno):

                keywords = {
                    item.arg: item.value
                    for item in call.keywords
                }

                self.assertIn(
                    "status",
                    keywords,
                )

                status = keywords["status"]

                if isinstance(status, ast.Dict):
                    fields = {
                        key.value: value
                        for key, value in zip(
                            status.keys, status.values
                        )
                        if isinstance(key, ast.Constant)
                    }

                    self.assertTrue({
                        "valid",
                        "complete",
                        "confirmed",
                        "errors",
                        "missing",
                        "warnings",
                    }.issubset(fields))

                    inherited = [
                        value
                        for key, value in zip(
                            status.keys, status.values
                        )
                        if key is None
                    ]

                    self.assertEqual(len(inherited), 1)

                    status = inherited[0]

                self.assertIsInstance(
                    status,
                    ast.Call,
                )

                self.assertIsInstance(
                    status.func,
                    ast.Name,
                )

                self.assertEqual(
                    status.func.id,
                    "conversation_state",
                )

                self.assertEqual(
                    len(status.args),
                    1,
                )

                self.assertEqual(
                    ast.unparse(status.args[0]),
                    "self.state",
                )


if __name__ == "__main__":
    unittest.main()
