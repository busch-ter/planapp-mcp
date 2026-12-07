"""Regression tests for shared local scenario validation."""

import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cisei_scenario_sdk.notebook_app import workflow


class SharedValidationTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.root = Path(tmp.name)

        self.text = (
            '[scenario]\n'
            'working_crs = "EPSG:31982"\n'
            '[instances]\n'
            'source = "nodes.csv"\n'
            'format = "csv"\n'
            'profile_column = "device_profile"\n'
        )

        self.status = {
            "phase": "SCENARIO",
            "nodes_ready": True,
            "valid": True,
            "complete": True,
            "confirmed": False,
            "errors": [],
            "missing": [],
            "warnings": [],
        }

        self.builder = Mock()
        self.builder.generate_toml.return_value = self.text

        self.scenario_agent = Mock()
        self.scenario_agent.generate_toml.return_value = self.text

        self.state = SimpleNamespace(
            agent=SimpleNamespace(scenario=self.scenario_agent),
            conversation_session=SimpleNamespace(
                builder=self.builder,
                confirm=Mock(),
            ),
            compiler=Mock(),
            project_root=self.root,
            nodes_path=self.root / "nodes.csv",
            scenario_path=self.root / "scenario.toml",
        )

        self.state.nodes_path.write_text(
            "site_id,device_profile,kind,lat,lon,x,y,"
            "mount_height_m,connected,can_route,rank\n"
            "0001,lorawan_meter,leaf,-28.70,-49.50,,,"
            "7.0,FALSE,FALSE,inf\n",
            encoding="utf-8",
        )

        self.state.compiler.read_csv.return_value = [
            {
                "site_id": "0001",
                "device_profile": "lorawan_meter",
                "kind": "leaf",
                "lat": "-28.70",
                "lon": "-49.50",
                "x": "",
                "y": "",
                "mount_height_m": "7.0",
                "connected": "FALSE",
                "can_route": "FALSE",
                "rank": "inf",
            }
        ]

        self.local_report = {
            "level1_ok": True,
            "errors": [],
            "warnings": [],
            "engine_validation": "not_run",
            "planning_authorized": False,
        }

        self.mocks = {}

        for name, options in (
            ("conversation_state", {
                "side_effect": lambda state: dict(self.status)
            }),
            ("validate_profiles", {
                "return_value": {
                    "profiles_without_device_definition": []
                }
            }),
            ("validate_project", {
                "side_effect": lambda *a, **k: dict(
                    self.local_report
                )
            }),
            ("validate_sdk_text", {
                "return_value": {
                    "sdk_ok": True,
                    "cleanup_ok": True,
                }
            }),
            ("chat", {
                "return_value": {"action": "confirm"}
            }),
        ):
            patcher = patch.object(workflow, name, **options)
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def generate(self, **kwargs):
        return workflow.generate(
            self.state,
            base_url="http://unused.invalid",
            workspace=str(self.root),
            **kwargs,
        )

    def reject_local(self):
        self.local_report.update(
            level1_ok=False,
            errors=["Inventario invalido."],
        )

    def assert_no_remote(self):
        self.mocks["validate_sdk_text"].assert_not_called()

    def test_SV01_validate_without_confirmation(self):
        before = dict(self.status)

        report = workflow.validate_current(self.state)

        self.assertTrue(report["validation_ok"])
        self.assertTrue(report["level1_ok"])
        self.assertFalse(report["confirmed"])

        self.builder.generate_toml.assert_called_once_with(
            require_confirmation=False
        )

        self.mocks["validate_project"].assert_called_once_with(
            self.root,
            toml_text=self.text,
        )

        self.assertEqual(self.status, before)
        self.scenario_agent.generate_toml.assert_not_called()
        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()
        self.assertFalse(self.state.scenario_path.exists())

    def test_SV02_level1_rejection_reported(self):
        self.reject_local()

        report = workflow.validate_current(self.state)

        self.assertFalse(report["validation_ok"])
        self.assertFalse(report["level1_ok"])
        self.assertIn("Inventario invalido.", report["errors"])
        self.assert_no_remote()

    def test_SV03_confirmation_blocked(self):
        self.reject_local()

        with self.assertRaisesRegex(
            ValueError, "Confirmação bloqueada"
        ):
            workflow.confirm(self.state)

        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()
        self.assertFalse(self.state.scenario_path.exists())

    def test_SV04_confirmation_after_local_approval(self):
        def confirm_session():
            self.mocks[
                "validate_project"
            ].assert_called_once()

            self.status["confirmed"] = True

        self.state.conversation_session.confirm.side_effect = (
            confirm_session
        )

        result = workflow.confirm(self.state)

        self.assertEqual(result["action"], "confirm")
        self.assertTrue(result["confirmation_succeeded"])
        self.assertTrue(self.status["confirmed"])
        self.state.conversation_session.confirm.assert_called_once_with()
        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()
        self.assertFalse(self.state.scenario_path.exists())

    def test_SV05_generation_blocked_by_level1(self):
        self.status["confirmed"] = True
        self.reject_local()

        with self.assertRaisesRegex(
            ValueError, "Validação local reprovada"
        ):
            self.generate()

        self.assert_no_remote()
        self.assertFalse(self.state.scenario_path.exists())

    def test_SV06_generation_requires_confirmation(self):
        with self.assertRaisesRegex(
            RuntimeError, "confirmed"
        ):
            self.generate()

        self.builder.generate_toml.assert_not_called()
        self.scenario_agent.generate_toml.assert_not_called()
        self.assert_no_remote()

    def test_SV07_inventory_rechecked_at_generation(self):
        report = workflow.validate_current(self.state)
        self.assertTrue(report["validation_ok"])

        reads_before = self.state.compiler.read_csv.call_count

        self.status["confirmed"] = True

        self.state.nodes_path.write_bytes(b"invalid inventory")

        self.state.compiler.read_csv.side_effect = ValueError(
            "Inventario alterado e invalido."
        )

        with self.assertRaisesRegex(
            ValueError, "Inventario alterado"
        ):
            self.generate()

        self.assertEqual(
            self.state.compiler.read_csv.call_count,
            reads_before + 1,
        )

        self.assert_no_remote()
        self.assertFalse(self.state.scenario_path.exists())

    def test_SV08_existing_scenario_preserved(self):
        original = b"# existing scenario\n"

        self.state.scenario_path.write_bytes(original)

        self.status["confirmed"] = True
        self.reject_local()

        with self.assertRaises(ValueError):
            self.generate(overwrite=True)

        self.assertEqual(
            self.state.scenario_path.read_bytes(),
            original,
        )

        self.assert_no_remote()

    def test_SV09_incomplete_scenario_not_serialized(self):
        self.status.update(
            complete=False,
            missing=["metrics.<at_least_one>"],
        )

        report = workflow.validate_current(self.state)

        self.assertFalse(report["validation_ok"])
        self.assertIsNone(report["level1_ok"])

        self.builder.generate_toml.assert_not_called()

        self.mocks["validate_project"].assert_not_called()

        self.assert_no_remote()

    def test_SV10_invalid_serialization_reported(self):
        self.builder.generate_toml.return_value = (
            "invalid TOML ["
        )

        report = workflow.validate_current(self.state)

        self.assertFalse(report["validation_ok"])
        self.assertTrue(report["errors"])
        self.assert_no_remote()

    def test_SV11_missing_profiles_block_confirmation(self):
        self.mocks["validate_profiles"].return_value = {
            "profiles_without_device_definition": [
                "lorawan_meter"
            ]
        }

        with self.assertRaisesRegex(
            ValueError, "lorawan_meter"
        ):
            workflow.confirm(self.state)

        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()

    def test_SV12_validation_preserves_inventory(self):
        before = self.state.nodes_path.read_bytes()

        report = workflow.validate_current(self.state)

        self.assertTrue(report["validation_ok"])

        self.assertEqual(
            self.state.nodes_path.read_bytes(),
            before,
        )

        self.assertFalse(self.state.scenario_path.exists())
        self.assert_no_remote()


    def test_SV13_confirmation_does_not_call_llm(self):
        before = self.state.nodes_path.read_bytes()

        def confirm_session():
            self.status["confirmed"] = True

        self.state.conversation_session.confirm.side_effect = (
            confirm_session
        )

        result = workflow.confirm(self.state)

        self.assertEqual(result["action"], "confirm")
        self.assertTrue(result["confirmation_succeeded"])

        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()

        self.scenario_agent.generate_toml.assert_not_called()

        self.assertEqual(
            self.state.nodes_path.read_bytes(),
            before,
        )

        self.assertFalse(self.state.scenario_path.exists())

    def test_SV14_unconfirmed_session_rejected(self):
        with self.assertRaisesRegex(
            RuntimeError,
            "não confirmou",
        ):
            workflow.confirm(self.state)

        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()
        self.assertFalse(self.state.scenario_path.exists())

    def test_SV15_invalid_scenario_never_confirmed(self):
        self.reject_local()

        with self.assertRaises(ValueError):
            workflow.confirm(self.state)

        self.state.conversation_session.confirm.assert_not_called()
        self.mocks["chat"].assert_not_called()
        self.assert_no_remote()


if __name__ == "__main__":
    unittest.main()
