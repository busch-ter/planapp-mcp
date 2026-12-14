import ast
import inspect
import json
import tempfile
import unittest
from cisei_scenario_sdk.i18n import Translator

from pathlib import Path
from unittest.mock import Mock

from cisei_scenario_sdk.notebook_app import scenario_builder_app


class PlannerAccessTests(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.workspace = Path(self.temporary.name)
        self.projects = self.workspace / "projects"
        self.projects.mkdir()

        self.project = self.projects / "test_project"
        self.project.mkdir()

        self.button = Mock()
        self.status = Mock()

        source = inspect.getsource(
            scenario_builder_app.launch
        )

        tree = ast.parse(source)

        launch = tree.body[0]

        names = {
            "planning_target",
            "require_planning_files",
            "update_planning",
            "_validate_planning_files_structure",
            "require_resolved_coordinates",
            "validate_planning_files",
            "open_planning",
        }

        functions = [
            node for node in launch.body
            if isinstance(node, ast.FunctionDef)
            and node.name in names
        ]

        self.assertEqual(
            {node.name for node in functions},
            names,
        )

        module = ast.Module(
            body=functions,
            type_ignores=[],
        )

        import html
        import csv
        import tomllib
        import os
        import uuid
        import time

        from contextlib import nullcontext
        from types import SimpleNamespace

        self.signal = SimpleNamespace(value="")

        self.env = {
            'translator': Translator('pt'),
            "Path": Path,
            "WORKSPACE": self.workspace,
            "PROJECTS_DIR": self.projects,
            "PROJECT_NAME": None,
            "app": None,
            "projects": SimpleNamespace(
                value=self.project.name
            ),
            "mode": SimpleNamespace(
                value="existing"
            ),
            "planning_button": self.button,
            "planning_status": self.status,
            "planning_output": nullcontext(),
            "browser_signal": self.signal,
            "clear_output": Mock(),
            "print": Mock(),
            "html": html,
            "csv": csv,
            "tomllib": tomllib,
            "os": os,
            "json": json,
            "uuid": uuid,
            "time": time,
        }

        exec(
            compile(
                module,
                "<planner-access-tests>",
                "exec",
            ),
            self.env,
        )

    def nodes(self, *, coordinates="resolved"):
        from pyproj import Transformer

        path = self.project / "nodes.csv"

        transformer = Transformer.from_crs(
            "EPSG:4326",
            "EPSG:31982",
            always_xy=True,
        )

        x, y = transformer.transform(-49.50, -28.70)

        x = f"{x:.8f}"
        y = f"{y:.8f}"

        if coordinates == "missing":
            x, y = "", ""
        elif coordinates == "partial":
            y = ""
        elif coordinates == "inconsistent":
            x = str(float(x) + 100)
        elif coordinates != "resolved":
            raise ValueError(coordinates)

        path.write_text(
            "site_id,device_profile,kind,lat,lon,x,y,"
            "mount_height_m,connected,can_route,rank\n"
            f"0001,leaf,leaf,-28.70,-49.50,{x},{y},"
            "7.0,FALSE,FALSE,inf\n",
            encoding="utf-8",
        )

        return path

    def scenario(self):
        path = self.project / "scenario.toml"

        path.write_text(
            '[scenario]\n'
            'working_crs = "EPSG:31982"\n'
            '[instances]\n'
            'source = "nodes.csv"\n'
            'format = "csv"\n'
            'profile_column = "device_profile"\n'
            '[devices.leaf]\n'
            'interfaces = ["radio"]\n'
            '[interfaces.radio]\n'
            'antenna_id = "omni"\n'
            'tech = "lte"\n'
            '[antennas.omni]\n'
            'kind = "omni"\n'
            '[metrics.lte]\n'
            'spec = "lte_tower_node"\n',
            encoding="utf-8",
        )

        return path

    def template(self):
        notebooks = self.workspace / "notebooks"
        notebooks.mkdir(exist_ok=True)

        path = (
            notebooks
            / "CISEI_Planning_and_link_inspection.ipynb"
        )

        path.write_text(
            "{}",
            encoding="utf-8",
        )

        return path

    def refresh(self):
        self.env["update_planning"]()

    def test_PA01_no_project_selected(self):
        self.env["projects"].value = None

        self.refresh()

        self.assertTrue(self.button.disabled)

    def test_PA02_no_files(self):
        self.refresh()

        self.assertTrue(self.button.disabled)

    def test_PA03_only_nodes(self):
        self.nodes()

        self.refresh()

        self.assertTrue(self.button.disabled)

    def test_PA04_only_scenario(self):
        self.scenario()

        self.refresh()

        self.assertTrue(self.button.disabled)

    def test_PA05_both_files_without_agent(self):
        self.nodes()
        self.scenario()

        self.refresh()

        self.assertFalse(self.button.disabled)

        self.assertIsNone(self.env["app"])

    def test_PA06_active_project(self):
        self.nodes()
        self.scenario()

        self.env["app"] = object()
        self.env["PROJECT_NAME"] = self.project.name
        self.env["projects"].value = None

        self.refresh()

        self.assertFalse(self.button.disabled)

    def test_PA07_refresh_after_generation(self):
        self.nodes()

        self.refresh()

        self.assertTrue(self.button.disabled)

        self.scenario()

        self.refresh()

        self.assertFalse(self.button.disabled)

    def test_PA08_file_removed(self):
        self.nodes()
        scenario = self.scenario()

        self.refresh()

        self.assertFalse(self.button.disabled)

        scenario.unlink()

        self.refresh()

        self.assertTrue(self.button.disabled)

    def test_PA09_symbolic_link_rejected(self):
        original = self.nodes()
        self.scenario()

        external = self.workspace / "external.csv"

        original.rename(external)
        original.symlink_to(external)

        self.refresh()

        self.assertTrue(self.button.disabled)

    def test_PA10_invalid_scenario_blocks_opening(self):
        self.nodes()
        scenario = self.scenario()
        self.template()

        scenario.write_text(
            "invalid toml !!!",
            encoding="utf-8",
        )

        self.refresh()

        self.assertFalse(self.button.disabled)

        self.env["open_planning"](None)

        self.assertEqual(self.signal.value, "")

        self.assertFalse(
            (
                self.workspace
                / ".cisei_planning_context.json"
            ).exists()
        )

    def test_PA11_context_and_browser_signal(self):
        nodes = self.nodes()
        scenario = self.scenario()

        self.template()

        original_nodes = nodes.read_bytes()
        original_scenario = scenario.read_bytes()

        self.env["open_planning"](None)

        context = (
            self.workspace
            / ".cisei_planning_context.json"
        )

        data = json.loads(
            context.read_text(encoding="utf-8")
        )

        self.assertEqual(
            data["project"],
            self.project.name,
        )

        self.assertNotIn("language", data)

        self.assertEqual(
            set(data),
            {"project", "created"},
        )

        self.assertIsInstance(
            data["created"],
            (int, float),
        )

        self.assertIn(
            'data-cisei-project="test_project"',
            self.signal.value,
        )

        self.assertIn(
            'data-cisei-open-planner="',
            self.signal.value,
        )

        self.assertEqual(
            nodes.read_bytes(),
            original_nodes,
        )

        self.assertEqual(
            scenario.read_bytes(),
            original_scenario,
        )

    def test_PA12_missing_template_blocks_opening(self):
        self.nodes()
        self.scenario()

        self.env["open_planning"](None)

        self.assertEqual(self.signal.value, "")

        self.assertFalse(
            (
                self.workspace
                / ".cisei_planning_context.json"
            ).exists()
        )


    def assert_coordinate_opening_blocked(
        self, coordinates, expected_error
    ):
        nodes = self.nodes(coordinates=coordinates)
        scenario = self.scenario()
        self.template()

        original_nodes = nodes.read_bytes()
        original_scenario = scenario.read_bytes()

        with self.assertRaisesRegex(
            ValueError,
            expected_error,
        ):
            self.env["validate_planning_files"](
                self.project
            )

        self.env["open_planning"](None)

        self.assertEqual(self.signal.value, "")

        self.assertFalse(
            (
                self.workspace
                / ".cisei_planning_context.json"
            ).exists()
        )

        self.assertEqual(
            nodes.read_bytes(),
            original_nodes,
        )

        self.assertEqual(
            scenario.read_bytes(),
            original_scenario,
        )

    def test_PA13_missing_coordinates_block_opening(self):
        self.assert_coordinate_opening_blocked(
            "missing",
            "sem coordenadas projetadas",
        )

    def test_PA14_partial_coordinates_block_opening(self):
        self.assert_coordinate_opening_blocked(
            "partial",
            "x and y must be supplied together",
        )

    def test_PA15_inconsistent_coordinates_block_opening(self):
        self.assert_coordinate_opening_blocked(
            "inconsistent",
            "inconsistent",
        )

    def test_PA16_resolved_coordinates_approved(self):
        self.nodes()
        self.scenario()

        result = self.env[
            "require_resolved_coordinates"
        ](self.project)

        self.assertEqual(
            result["working_crs"],
            "EPSG:31982",
        )

        self.assertEqual(result["rows_checked"], 1)

        self.assertTrue(
            result["coordinates_persisted"]
        )


if __name__ == "__main__":
    unittest.main()
