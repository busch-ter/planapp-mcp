import builtins
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock, patch

from cisei_scenario_sdk.nodes_source_copel import (
    CopelSourceError,
    CopelInputRequiredError,
    CopelOperationalError,
    CopelConfigurationError,
    CopelDataError,
    detect_sources,
    compile_copel,
    SOURCES,
    _num,
    _read,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)


class CopelErrorTests(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.project = Path(self.temporary.name)
        self.data = self.project / "data"
        self.data.mkdir()

    def config(self, crs="EPSG:31982"):
        return SimpleNamespace(
            source_crs=crs,
            allow_synthetic_site_ids=True,
        )

    def write_source(self, name, content):
        path = self.data / name
        path.write_text(content, encoding="cp1252")
        return path

    def make_agent(self, error):
        agent = ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

        project_patch = patch.object(
            ScenarioAgentOpenAI,
            "project_path",
            new_callable=PropertyMock,
            return_value=self.project,
        )

        project_patch.start()
        self.addCleanup(project_patch.stop)
        agent.scenario_agent = None
        agent.phase = agent.PHASE_NODES

        agent.nodes_compiler = SimpleNamespace(
            data_path=self.data,
            prepare_output=Mock(side_effect=error),
        )

        return agent

    def assert_agent_propagates(self, error):
        agent = self.make_agent(error)

        with self.assertRaises(type(error)) as caught:
            agent._prepare_nodes_and_activate_scenario()

        self.assertIs(caught.exception, error)

        self.assertIsNone(agent.scenario_agent)

        self.assertFalse(
            (self.project / "nodes.csv").exists()
        )

        agent.nodes_compiler.prepare_output.assert_called_once_with(
            overwrite_existing=False
        )

    def test_CE01_exception_hierarchy(self):
        for cls in (
            CopelInputRequiredError,
            CopelOperationalError,
            CopelConfigurationError,
            CopelDataError,
        ):
            with self.subTest(exception=cls.__name__):
                self.assertTrue(
                    issubclass(cls, CopelSourceError)
                )

                self.assertTrue(
                    issubclass(cls, ValueError)
                )

        self.assertFalse(
            issubclass(
                CopelOperationalError,
                CopelInputRequiredError,
            )
        )

    def test_CE02_ambiguous_sources(self):
        required = SOURCES["substations"][0]

        header = ";".join(sorted(required)) + "\n"

        self.write_source("source_a.csv", header)
        self.write_source("source_b.csv", header)

        with self.assertRaises(CopelInputRequiredError):
            detect_sources(self.data)

    def test_CE03_discovery_access_failure(self):
        self.write_source("source.csv", "A;B\n1;2\n")

        with patch.object(
            Path,
            "open",
            side_effect=PermissionError("Acesso negado"),
        ):
            with self.assertRaises(
                CopelOperationalError
            ) as caught:
                detect_sources(self.data)

        self.assertIsInstance(
            caught.exception.__cause__,
            PermissionError,
        )

    def test_CE04_source_read_failure(self):
        source = self.data / "missing.csv"

        with self.assertRaises(
            CopelOperationalError
        ) as caught:
            _read(source, {"A"})

        self.assertIsInstance(
            caught.exception.__cause__,
            FileNotFoundError,
        )

    def test_CE05_invalid_number(self):
        with self.assertRaises(CopelDataError):
            _num("invalid", "coordinate")

    def test_CE06_nonfinite_number(self):
        for value in ("nan", "inf", "-inf"):
            with self.subTest(value=value):
                with self.assertRaises(CopelDataError):
                    _num(value, "coordinate")

    def test_CE07_duplicate_headers(self):
        source = self.write_source(
            "duplicate.csv",
            "A;A\n1;2\n",
        )

        with self.assertRaises(CopelDataError):
            _read(source, {"A"})

    def test_CE08_missing_pyproj(self):
        original_import = builtins.__import__

        def guarded_import(name, *args, **kwargs):
            if name == "pyproj" or name.startswith("pyproj."):
                raise ImportError("pyproj indisponivel")

            return original_import(name, *args, **kwargs)

        with patch(
            "builtins.__import__",
            side_effect=guarded_import,
        ):
            with self.assertRaises(
                CopelOperationalError
            ) as caught:
                compile_copel(
                    self.data,
                    self.config(),
                )

        self.assertIsInstance(
            caught.exception.__cause__,
            ImportError,
        )

    def test_CE09_invalid_crs(self):
        for crs in (
            "INVALID_CRS",
            "EPSG:4326",
        ):
            with self.subTest(crs=crs):
                with self.assertRaises(
                    CopelConfigurationError
                ):
                    compile_copel(
                        self.data,
                        self.config(crs),
                    )

    def test_CE10_agent_propagates_operational_error(self):
        self.assert_agent_propagates(
            CopelOperationalError(
                "Falha operacional."
            )
        )

    def test_CE11_agent_propagates_configuration_error(self):
        self.assert_agent_propagates(
            CopelConfigurationError(
                "Configuracao invalida."
            )
        )

    def test_CE12_agent_propagates_data_error(self):
        self.assert_agent_propagates(
            CopelDataError(
                "Dados invalidos."
            )
        )


if __name__ == "__main__":
    unittest.main()
