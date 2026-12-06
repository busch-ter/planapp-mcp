"""Regressao da descoberta de fontes e dos checkpoints Jupyter."""

import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock, patch

from cisei_scenario_sdk.nodes_compiler import NodesCompiler

from cisei_scenario_sdk.nodes_source_copel import (
    CopelSourceError,
    CopelInputRequiredError,
    CopelOperationalError,
    CopelConfigurationError,
    CopelDataError,
    detect_sources,
    SOURCES,
)

from cisei_scenario_sdk.nodes_agent_tools import NodesAgentTools

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)


class SourceDiscoveryTests(unittest.TestCase):

    def setUp(self):

        self.temporary = tempfile.TemporaryDirectory()

        self.addCleanup(self.temporary.cleanup)

        self.project = Path(self.temporary.name)

        self.data = self.project / "data"

        self.data.mkdir()

    def write_source(self, relative, content):

        path = self.data / relative

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        path.write_text(
            content,
            encoding="cp1252",
        )

        return path

    def copel_sources(self):

        result = {}

        for category, (columns, _) in SOURCES.items():

            header = ";".join(sorted(columns)) + "\n"

            result[category] = self.write_source(
                f"{category}.CSV",
                header,
            )

        return result

    def test_SD01_compiler_ignores_checkpoints(self):

        original = self.write_source(
            "inventario.csv",
            "COD;LAT;LON\n",
        )

        checkpoint = self.write_source(
            ".ipynb_checkpoints/inventario-checkpoint.csv",
            "COD;LAT;LON\n",
        )

        nested = self.write_source(
            "subdir/.ipynb_checkpoints/backup.csv",
            "COD;LAT;LON\n",
        )

        compiler = NodesCompiler(self.project)

        self.assertEqual(
            compiler.inspect_sources(),
            [original],
        )

        self.assertTrue(checkpoint.is_file())
        self.assertTrue(nested.is_file())

    def test_SD02_copel_ignores_checkpoints(self):

        originals = self.copel_sources()

        checkpoint = self.write_source(
            ".ipynb_checkpoints/automation-checkpoint.CSV",
            originals["automation"].read_text(
                encoding="cp1252"
            ),
        )

        before = checkpoint.read_bytes()

        self.assertEqual(
            detect_sources(self.data),
            originals,
        )

        self.assertEqual(
            checkpoint.read_bytes(),
            before,
        )

    def test_SD03_real_duplicates_still_rejected(self):

        originals = self.copel_sources()

        self.write_source(
            "automation_duplicate.CSV",
            originals["automation"].read_text(
                encoding="cp1252"
            ),
        )

        with self.assertRaises(CopelSourceError):

            detect_sources(self.data)

    def test_SD04_nested_legitimate_source_preserved(self):

        original = self.write_source(
            "subdir/inventario.csv",
            "COD;LAT;LON\n",
        )

        compiler = NodesCompiler(self.project)

        self.assertEqual(
            compiler.inspect_sources(),
            [original],
        )

    def test_SD05_agent_ignores_checkpoints(self):

        self.write_source(
            "inventario.csv",
            "COD;LAT;LON\n",
        )

        self.write_source(
            ".ipynb_checkpoints/inventario-checkpoint.csv",
            "COD;LAT;LON\n",
        )

        self.write_source(
            "subdir/.ipynb_checkpoints/backup.csv",
            "COD;LAT;LON\n",
        )

        tools = object.__new__(NodesAgentTools)

        tools._data_root = lambda: self.data

        result = tools.list_sources()

        self.assertIn(
            "inventario.csv",
            str(result),
        )

        self.assertNotIn(
            ".ipynb_checkpoints",
            str(result),
        )

        self.assertNotIn(
            "inventario-checkpoint.csv",
            str(result),
        )

        self.assertNotIn(
            "backup.csv",
            str(result),
        )

    def make_agent(self):

        agent = object.__new__(ScenarioAgentOpenAI)

        agent.scenario_agent = None

        project_patch = patch.object(
            ScenarioAgentOpenAI,
            "project_path",
            new_callable=PropertyMock,
            return_value=self.project,
        )

        project_patch.start()

        self.addCleanup(project_patch.stop)

        agent.nodes_compiler = SimpleNamespace(
            data_path=self.data,
            prepare_output=Mock(
                side_effect=CopelInputRequiredError(
                    "Fontes ambiguas."
                )
            ),
        )

        return agent

    def test_SD06_copel_error_enters_nodes(self):

        agent = self.make_agent()

        result = agent._prepare_nodes_and_activate_scenario()

        self.assertFalse(result)

        self.assertEqual(
            agent.phase,
            agent.PHASE_NODES,
        )

        self.assertIn(
            "CopelInputRequiredError",
            agent.nodes_preparation_error,
        )

        self.assertFalse(
            (self.project / "nodes.csv").exists()
        )

    def test_SD07_existing_nodes_remains_protected(self):

        nodes = self.project / "nodes.csv"

        nodes.write_bytes(b"original\n")

        agent = self.make_agent()

        with self.assertRaises(CopelSourceError):

            agent._prepare_nodes_and_activate_scenario()

        self.assertEqual(
            nodes.read_bytes(),
            b"original\n",
        )

    def test_SD08_unexpected_error_remains_blocking(self):

        agent = self.make_agent()

        agent.nodes_compiler.prepare_output.side_effect = (
            RuntimeError("Falha operacional.")
        )

        with self.assertRaises(RuntimeError):

            agent._prepare_nodes_and_activate_scenario()


if __name__ == "__main__":

    unittest.main()
