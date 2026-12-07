"""Integration tests for real scenario validation and serialization."""

import copy
import inspect
import tempfile
import tomllib
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from cisei_scenario_sdk.scenario_builder import ScenarioBuilder
from cisei_scenario_sdk.scenario_session import ScenarioSession
from cisei_scenario_sdk.scenario_conversation import ScenarioConversation
from cisei_scenario_sdk.scenario_agent import ScenarioAgent
from cisei_scenario_sdk.notebook_app import workflow


INVENTORY = (
    "site_id,device_profile,kind,lat,lon,x,y,"
    "mount_height_m,connected,can_route,rank\n"
    "0001,lorawan_meter,leaf,-28.70,-49.50,,,"
    "7.0,FALSE,FALSE,inf\n"
    "0002,lorawan_meter,leaf,-28.72,-49.52,,,"
    "8.0,FALSE,FALSE,inf\n"
    "0003,lorawan_meter,leaf,-28.74,-49.54,,,"
    "4.0,FALSE,FALSE,inf\n"
    "0004,lorawan_meter,leaf,-28.76,-49.56,,,"
    "5.0,FALSE,FALSE,inf\n"
)


SPEC = {
    "scenario": {
        "working_crs": "EPSG:31982",
    },
    "antennas": {
        "lorawan_omni": {
            "kind": "omni",
            "gain_dbi": 2.0,
            "azimuth_deg": 0.0,
            "downtilt_deg": 0.0,
        },
    },
    "interfaces": {
        "lorawan_client": {
            "tech": "lorawan",
            "freq_mhz": 915.0,
            "tx_power_dbm": 14.0,
            "antenna_id": "lorawan_omni",
            "can_relay": False,
        },
    },
    "devices": {
        "lorawan_meter": {
            "interfaces": ["lorawan_client"],
            "connected": False,
            "can_route": False,
        },
    },
    "metrics": {
        "lorawan": {
            "spec": (
                'version = 1\n'
                'result = "metric"\n'
                '\n[expressions]\n'
                'path_loss_db = "max(0.0, features.fspl) + '
                'max(0.0, features.delta_diffra)"\n'
                'rx_power_dbm = "tx.pw + tx.ant_gain + '
                'rx.ant_gain - path_loss_db - '
                'params.system_loss_db"\n'
                'margin_db = "rx_power_dbm - '
                'params.required_rx_dbm - params.fade_margin_db"\n'
                'metric = "max(1.0, 2.0 - '
                'margin_db / params.db_per_cost)"\n'
                '\n[parameters]\n'
                'system_loss_db = 3.0\n'
                'required_rx_dbm = -132.0\n'
                'fade_margin_db = 10.0\n'
                'db_per_cost = 10.0\n'
            ),
        },
    },
    "instances": {
        "source": "nodes.csv",
        "format": "csv",
        "profile_column": "device_profile",
    },
}


class RealSessionValidationTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.data.mkdir()

        self.nodes = self.root / "nodes.csv"
        self.scenario_path = self.root / "scenario.toml"

        self.nodes.write_text(
            INVENTORY,
            encoding="utf-8",
        )

        self.compiler = NodesCompiler(self.root)

        self.builder = ScenarioBuilder()

        self.session = ScenarioSession(
            self.root,
            builder=self.builder,
            nodes_compiler=self.compiler,
            nodes_source="nodes.csv",
        )

        self.builder.update(copy.deepcopy(SPEC))

        self.conversation = ScenarioConversation(
            self.root,
            session=self.session,
        )

        self.scenario_agent = ScenarioAgent(
            self.root,
            conversation=self.conversation,
        )

        self.state = SimpleNamespace(
            agent=SimpleNamespace(
                scenario=self.scenario_agent,
            ),
            conversation_session=self.session,
            compiler=self.compiler,
            project_root=self.root,
            nodes_path=self.nodes,
            scenario_path=self.scenario_path,
            nodes_ready=True,
        )

        self.assertIs(
            self.scenario_agent.conversation.session.builder,
            self.builder,
        )

    def real_status(self, state):
        status = dict(self.scenario_agent.status())

        status.update(
            phase="SCENARIO",
            nodes_ready=True,
        )

        return status

    def validate(self):
        # Only the outer UI status adapter is substituted.
        # Serialization, compiler, profile checks and local
        # validation execute their actual implementations.
        with patch.object(
            workflow,
            "conversation_state",
            side_effect=self.real_status,
        ), patch.object(
            workflow,
            "validate_sdk_text",
            side_effect=AssertionError(
                "Remote validation must not run during preview."
            ),
        ) as remote:

            report = workflow.validate_current(self.state)

            remote.assert_not_called()

        return report

    def test_RV01_real_api_signatures(self):
        builder_parameters = inspect.signature(
            self.builder.generate_toml
        ).parameters

        agent_parameters = inspect.signature(
            self.scenario_agent.generate_toml
        ).parameters

        self.assertIn(
            "require_confirmation",
            builder_parameters,
        )

        self.assertNotIn(
            "require_confirmation",
            agent_parameters,
        )

    def test_RV02_preview_without_confirmation(self):
        before = self.nodes.read_bytes()
        spec_before = self.builder.to_dict()

        self.assertFalse(self.scenario_agent.confirmed)

        report = self.validate()

        self.assertTrue(report["validation_ok"], report)
        self.assertTrue(report["level1_ok"], report)
        self.assertFalse(report["confirmed"])
        self.assertEqual(report["validated_nodes"], 4)

        self.assertEqual(
            report["engine_validation"],
            "not_run",
        )

        self.assertFalse(report["planning_authorized"])

        self.assertFalse(self.scenario_agent.confirmed)

        self.assertEqual(
            self.builder.to_dict(),
            spec_before,
        )

        self.assertEqual(
            self.nodes.read_bytes(),
            before,
        )

        self.assertFalse(self.scenario_path.exists())

    def test_RV03_coordinate_preview(self):
        report = self.validate()

        self.assertTrue(report["validation_ok"], report)

        coordinates = report[
            "level1_report"
        ]["coordinate_validation"]

        self.assertEqual(
            coordinates["working_crs"],
            "EPSG:31982",
        )

        self.assertEqual(
            coordinates["rows_checked"],
            4,
        )

        self.assertEqual(
            coordinates["rows_to_resolve"],
            4,
        )

        self.assertTrue(
            coordinates["coordinates_resolvable"]
        )

        self.assertFalse(
            coordinates["coordinates_persisted"]
        )

        rows = self.compiler.read_csv(self.nodes)

        self.assertTrue(
            all(
                row["x"] == "" and row["y"] == ""
                for row in rows
            )
        )

        self.assertTrue(
            all(row["rank"] == "inf" for row in rows)
        )

    def test_RV04_final_generation_requires_confirmation(self):
        with self.assertRaises(
            (RuntimeError, ValueError)
        ):
            self.scenario_agent.generate_toml()

        self.assertFalse(self.scenario_path.exists())

    def test_RV05_existing_scenario_preserved(self):
        original = b"# Existing scenario must remain unchanged\n"

        self.scenario_path.write_bytes(original)

        before = self.nodes.read_bytes()

        report = self.validate()

        self.assertTrue(report["validation_ok"], report)

        self.assertEqual(
            self.scenario_path.read_bytes(),
            original,
        )

        self.assertEqual(
            self.nodes.read_bytes(),
            before,
        )

    def test_RV06_real_preview_serialization(self):
        text = self.builder.generate_toml(
            require_confirmation=False,
        )

        parsed = tomllib.loads(text)

        self.assertEqual(
            parsed["scenario"]["working_crs"],
            "EPSG:31982",
        )

        self.assertEqual(
            parsed["instances"],
            SPEC["instances"],
        )

        self.assertEqual(
            parsed["metrics"]["lorawan"]["spec"],
            SPEC["metrics"]["lorawan"]["spec"],
        )

        self.assertFalse(self.scenario_agent.confirmed)
        self.assertFalse(self.scenario_path.exists())


if __name__ == "__main__":
    unittest.main()
