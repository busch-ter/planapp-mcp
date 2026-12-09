"""Regressao dos controles e callbacks do Scenario Builder."""

import ast
import importlib
import inspect
import unittest
from cisei_scenario_sdk.i18n import Translator

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch


app = importlib.import_module(
    "cisei_scenario_sdk.notebook_app.app"
)

workflow = importlib.import_module(
    "cisei_scenario_sdk.notebook_app.workflow"
)


# Localiza a classe existente sem presumir seu nome.
classes = [
    obj
    for obj in vars(app).values()
    if isinstance(obj, type)
    and obj.__module__ == app.__name__
    and hasattr(obj, "_refresh_controls")
    and hasattr(obj, "_validate_current")
]

assert len(classes) == 1

AppClass = classes[0]


class NotebookCallbackTests(unittest.TestCase):

    def setUp(self):

        self.ui = object.__new__(AppClass)
        self.ui.translator = Translator('pt')

        self.agent = SimpleNamespace(
            PHASE_NODES="NODES",
            PHASE_SCENARIO="SCENARIO",
            phase="SCENARIO",
            scenario=Mock(),
        )

        self.agent.scenario.generate_toml.return_value = (
            '[scenario]\nworking_crs = "EPSG:31982"\n'
        )

        self.rows = [
            {
                "site_id": "0001",
                "lat": "-28.70",
                "lon": "-49.50",
                "x": "",
                "y": "",
            },
            {
                "site_id": "0002",
                "lat": "-28.72",
                "lon": "-49.52",
                "x": "",
                "y": "",
            },
        ]

        self.state = SimpleNamespace(
            agent=self.agent,
            nodes_ready=True,
            conversation_session=SimpleNamespace(
                builder=Mock(),
            ),
            validated_rows=self.rows,
            compiler=Mock(),
            nodes_path=Mock(),
            project_root=Mock(),
        )

        self.state.compiler.read_csv.return_value = (
            self.rows
        )

        self.state.conversation_session.builder.generate_toml.return_value = (
            '[scenario]\nworking_crs = "EPSG:31982"\n'
        )

        self.ui.state = self.state

        for name in (
            "init_button",
            "send_button",
            "entry",
            "validate_button",
            "confirm_button",
            "generate_button",
        ):

            setattr(
                self.ui,
                name,
                SimpleNamespace(disabled=False),
            )

        self.ui.phase_indicator = SimpleNamespace(
            value=""
        )

        self.ui.action_output = MagicMock()

        # Componentes inicializados pelo construtor real.
        # Estes testes utilizam object.__new__ e, portanto,
        # precisam representar explicitamente essas dependencias.
        self.ui.template_panel = Mock()
        self.ui.scenario_template_panel = Mock()
        self.ui.nodes_output = MagicMock()
        self.ui.init_output = MagicMock()
        self.ui._previous_nodes_ready = False

        self.status = {
            "phase": "SCENARIO",
            "nodes_ready": True,
            "valid": True,
            "complete": True,
            "confirmed": False,
            "missing": [],
            "errors": [],
            "warnings": [],
        }

    def refresh(self, **changes):

        status = dict(self.status)
        status.update(changes)

        with patch.object(
            app,
            "conversation_state",
            return_value=status,
        ):

            self.ui._refresh_controls()

    def controls(self):

        return tuple(
            not getattr(self.ui, name).disabled
            for name in (
                "init_button",
                "send_button",
                "validate_button",
                "confirm_button",
                "generate_button",
            )
        )

    def validate(self, profiles=None, **changes):

        status = dict(self.status)
        status.update(changes)

        with patch.object(
            workflow,
            "conversation_state",
            return_value=status,
        ), patch.object(
            workflow,
            "validate_profiles",
            return_value={
                "profiles_without_device_definition":
                    profiles or [],
            },
        ), patch.object(
            workflow,
            "validate_project",
            return_value={
                "level1_ok": True,
                "errors": [],
                "warnings": [],
            },
        ):

            return workflow.validate_current(
                self.state
            )

    def test_CB01_before_initialization(self):

        self.state.agent = None

        self.refresh()

        self.assertEqual(
            self.controls(),
            (True, False, False, False, False),
        )

        self.assertTrue(
            self.ui.entry.disabled
        )

    def test_CB02_nodes_phase(self):

        self.agent.phase = "NODES"
        self.state.nodes_ready = False
        self.state.conversation_session = None

        self.refresh()

        self.assertEqual(
            self.controls(),
            (False, True, False, False, False),
        )

        self.assertIn(
            "NODES",
            self.ui.phase_indicator.value,
        )

    def test_CB03_scenario_nodes_pending(self):

        self.state.nodes_ready = False

        self.refresh()

        self.assertEqual(
            self.controls(),
            (False, True, False, False, False),
        )

    def test_CB04_incomplete_scenario(self):

        self.refresh(
            valid=False,
            complete=False,
            missing=["metrics.<at_least_one>"],
        )

        self.assertEqual(
            self.controls(),
            (False, True, True, False, False),
        )

    def test_CB05_complete_scenario(self):

        self.refresh()

        self.assertEqual(
            self.controls(),
            (False, True, True, True, False),
        )

    def test_CB06_confirmed_scenario(self):

        self.refresh(confirmed=True)

        self.assertEqual(
            self.controls(),
            (False, True, True, False, True),
        )

    def test_CB07_confirmation_invalidated(self):

        self.refresh(confirmed=True)

        self.assertFalse(
            self.ui.generate_button.disabled
        )

        self.refresh(confirmed=False)

        self.assertTrue(
            self.ui.generate_button.disabled
        )

        self.assertFalse(
            self.ui.confirm_button.disabled
        )

    def test_CB08_state_query_failure(self):

        with patch.object(
            app,
            "conversation_state",
            side_effect=RuntimeError(
                "Falha simulada"
            ),
        ):

            self.ui._refresh_controls()

        self.assertTrue(
            self.ui.confirm_button.disabled
        )

        self.assertTrue(
            self.ui.generate_button.disabled
        )

    def test_CB09_validation_errors(self):

        self.refresh(
            errors=["Erro de referencia"],
            confirmed=True,
        )

        self.assertTrue(
            self.ui.confirm_button.disabled
        )

        self.assertTrue(
            self.ui.generate_button.disabled
        )

    def test_CB10_local_validation_approved(self):

        report = self.validate()

        self.assertTrue(
            report["validation_ok"]
        )

        self.assertEqual(
            report["validated_nodes"],
            2,
        )

        self.assertFalse(
            report["confirmed"]
        )

        self.assertEqual(
            self.state.compiler.read_csv.call_count,
            2,
        )

        for call in self.state.compiler.read_csv.call_args_list:
            self.assertEqual(
                call.args,
                (self.state.nodes_path,),
            )
            self.assertEqual(call.kwargs, {})

        self.state.conversation_session.builder.generate_toml.assert_called_once_with(
            require_confirmation=False
        )
        self.agent.scenario.generate_toml.assert_not_called()

        self.assertIs(report["level1_ok"], True)
        self.assertEqual(report["engine_validation"], "not_run")
        self.assertFalse(report["planning_authorized"])

    def test_CB11_local_validation_incomplete(self):

        report = self.validate(
            complete=False,
            missing=["metrics.<at_least_one>"],
        )

        self.assertFalse(
            report["validation_ok"]
        )

        self.assertEqual(
            report["missing"],
            ["metrics.<at_least_one>"],
        )

    def test_CB12_missing_device_profiles(self):

        report = self.validate(
            profiles=["lorawan_meter"]
        )

        self.assertFalse(
            report["validation_ok"]
        )

        self.assertEqual(
            report[
                "profiles_without_device_definition"
            ],
            ["lorawan_meter"],
        )

    def test_CB13_nodes_not_ready(self):

        with self.assertRaises(RuntimeError):

            self.validate(nodes_ready=False)

        self.state.compiler.read_csv.assert_not_called()

    def test_CB14_nodes_phase_validation_blocked(self):

        with self.assertRaises(RuntimeError):

            self.validate(phase="NODES")

        self.state.compiler.read_csv.assert_not_called()

    def test_CB15_validation_callback(self):

        report = {
            "validation_ok": True,
            "valid": True,
            "complete": True,
            "confirmed": False,
            "missing": [],
            "errors": [],
            "warnings": [],
            "validated_nodes": 2,
            "level1_ok": True,
            "engine_validation": "not_run",
            "planning_authorized": False,
        }

        with patch.object(
            app,
            "require_scenario_ready",
        ) as require, patch.object(
            app,
            "validate_current",
            return_value=report,
        ) as validate, patch.object(
            app,
            "conversation_state",
            return_value=self.status,
        ), patch.object(
            app,
            "response_text",
            return_value="Cenario valido.",
        ) as render_response, patch.object(
            self.ui,
            "_refresh_controls",
        ) as refresh, patch(
            "builtins.print"
        ) as output:

            self.ui._validate_current(None)

            render_response.assert_called_once()

            rendered_status = render_response.call_args.kwargs["status"]

            self.assertTrue(rendered_status["valid"])
            self.assertTrue(rendered_status["complete"])
            self.assertFalse(rendered_status["confirmed"])
            self.assertEqual(rendered_status["errors"], [])

        require.assert_called_once_with(
            self.state
        )

        validate.assert_called_once_with(
            self.state,
            translator=self.ui.translator,
        )

        refresh.assert_called_once_with()

        rendered = " ".join(
            str(call)
            for call in output.call_args_list
        )

        self.assertIn(
            "CENÁRIO APROVADO",
            rendered,
        )

    def test_CB16_visual_component_order(self):

        import textwrap

        source = textwrap.dedent(
            inspect.getsource(
                AppClass.render
            )
        )

        tree = ast.parse(source)

        positions = {}

        for node in ast.walk(tree):

            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "self"
            ):

                positions.setdefault(
                    node.attr,
                    node.lineno,
                )

        expected = [
            "upload",
            "init_button",
            "entry",
            "send_button",
            "reply_output",
            "history_output",
            "state_output",
            "validate_button",
            "confirm_button",
            "generate_button",
            "existing_button",
        ]

        for name in expected:

            self.assertIn(
                name,
                positions,
            )

        ordered = [
            positions[name]
            for name in expected
        ]

        self.assertEqual(
            ordered,
            sorted(ordered),
        )


if __name__ == "__main__":
    unittest.main()
