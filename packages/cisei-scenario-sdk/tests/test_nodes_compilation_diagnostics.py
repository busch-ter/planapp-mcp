"""Regression tests for safe nodes compilation diagnostics."""

import copy
import json
import unittest

from cisei_scenario_sdk.nodes_compiler import (
    NodesCompiler,
    NodesValidationError,
)

from cisei_scenario_sdk.nodes_source_generic import (
    GenericSourceError,
    merge_generic_sources,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
)

import test_nodes_agent_integration as integration


class TestNodesCompilationDiagnostics(unittest.TestCase):

    @staticmethod
    def row(site_id):

        return {
            "site_id": site_id,
            "device_profile": "lorawan_meter",
            "kind": "leaf",
            "lat": "-28.712345",
            "lon": "-49.512345",
            "x": "",
            "y": "",
            "mount_height_m": "7.0",
            "connected": "FALSE",
            "can_route": "FALSE",
            "rank": "inf",
        }

    @staticmethod
    def diagnostic_agent():

        return ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

    def assert_safe(self, value):

        payload = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
        )

        self.assertNotIn("PRIVATE_", payload)
        self.assertNotIn("-28.712345", payload)
        self.assertNotIn("-49.512345", payload)

    def integration_fixture(self):

        candidates = [
            cls
            for cls in vars(integration).values()
            if isinstance(cls, type)
            and issubclass(cls, unittest.TestCase)
            and cls.__module__ == integration.__name__
            and all(
                callable(getattr(cls, name, None))
                for name in (
                    "agent",
                    "proposal",
                    "question",
                )
            )
        ]

        self.assertEqual(len(candidates), 1)

        fixture = candidates[0]()

        self.addCleanup(fixture.doCleanups)

        fixture.setUp()

        self.addCleanup(fixture.tearDown)

        return fixture

    def mapping_sources(self, action):

        matches = []

        def visit(value):

            if isinstance(value, dict):

                if (
                    isinstance(
                        value.get("compiler"),
                        dict,
                    )
                    and isinstance(
                        value.get("sources"),
                        list,
                    )
                ):
                    matches.append(value["sources"])
                    return

                for child in value.values():
                    visit(child)

            elif isinstance(value, list):

                for child in value:
                    visit(child)

        visit(action)

        self.assertEqual(len(matches), 1)

        return matches[0]

    # --------------------------------------------------
    # NDG01: todos os campos obrigatorios ausentes
    # --------------------------------------------------

    def test_NDG01_missing_required_fields(self):

        rows = [
            self.row(f"PRIVATE_ID_{i}")
            for i in range(4)
        ]

        for row in rows:
            row["mount_height_m"] = ""

        for row in rows[:2]:
            row["device_profile"] = ""

        with self.assertRaises(
            NodesValidationError
        ) as captured:

            NodesCompiler.validate_rows(rows)

        diagnostic = captured.exception.diagnostic

        self.assertEqual(
            diagnostic["code"],
            "missing_required_fields",
        )

        self.assertEqual(
            diagnostic["missing_field_counts"],
            {
                "device_profile": 2,
                "mount_height_m": 4,
            },
        )

        self.assertEqual(
            diagnostic["affected_rows"],
            4,
        )

        self.assertEqual(
            diagnostic["total_rows"],
            4,
        )

        self.assert_safe(diagnostic)

    # --------------------------------------------------
    # NDG02: inventario vazio e rank infinito
    # --------------------------------------------------

    def test_NDG02_empty_inventory_and_rank(self):

        with self.assertRaises(
            NodesValidationError
        ) as captured:

            NodesCompiler.validate_rows([])

        self.assertEqual(
            captured.exception.diagnostic["code"],
            "empty_inventory",
        )

        rows = NodesCompiler.validate_rows([
            self.row("0001"),
        ])

        self.assertEqual(rows[0]["rank"], "inf")

        self.assertEqual(
            rows[0]["site_id"],
            "0001",
        )

        self.assertEqual(
            tuple(rows[0]),
            (
                "site_id",
                "device_profile",
                "kind",
                "lat",
                "lon",
                "x",
                "y",
                "mount_height_m",
                "connected",
                "can_route",
                "rank",
            ),
        )

    # --------------------------------------------------
    # NDG03: conflito entre fontes
    # --------------------------------------------------

    def test_NDG03_conflicting_sources(self):

        sources = [
            (
                "PRIVATE_A.csv",
                [{
                    "site_id": "PRIVATE_ID",
                    "mount_height_m": 7.0,
                }],
            ),
            (
                "PRIVATE_B.csv",
                [{
                    "site_id": "PRIVATE_ID",
                    "mount_height_m": 8.0,
                }],
            ),
        ]

        with self.assertRaises(
            GenericSourceError
        ) as captured:

            merge_generic_sources(sources)

        diagnostic = captured.exception.diagnostic

        self.assertEqual(
            diagnostic["code"],
            "conflicting_field_values",
        )

        self.assertEqual(
            diagnostic["field"],
            "mount_height_m",
        )

        self.assert_safe(diagnostic)

    # --------------------------------------------------
    # NDG04: inventarios incompativeis
    # --------------------------------------------------

    def test_NDG04_incompatible_inventories(self):

        sources = [
            (
                "PRIVATE_A.csv",
                [
                    {"site_id": "PRIVATE_001"},
                    {"site_id": "PRIVATE_002"},
                ],
            ),
            (
                "PRIVATE_B.csv",
                [
                    {"site_id": "PRIVATE_001"},
                    {"site_id": "PRIVATE_003"},
                ],
            ),
        ]

        with self.assertRaises(
            GenericSourceError
        ) as captured:

            merge_generic_sources(sources)

        diagnostic = captured.exception.diagnostic

        self.assertEqual(
            diagnostic["code"],
            "incompatible_inventories",
        )

        self.assertEqual(
            diagnostic["missing_id_count"],
            1,
        )

        self.assertEqual(
            diagnostic["extra_id_count"],
            1,
        )

        self.assert_safe(diagnostic)

    # --------------------------------------------------
    # NDG05: sanitizacao e excecoes encapsuladas
    # --------------------------------------------------

    def test_NDG05_sanitization_and_wrapping(self):

        agent = self.diagnostic_agent()

        cause = GenericSourceError(
            "PRIVATE_ORIGINAL",
            diagnostic={
                "code": "missing_source_columns",
                "stage": "source_reading",
                "affected_fields": [
                    "mount_height_m",
                    "PRIVATE_COLUMN",
                ],
                "missing_column_count": 1,
                "filename": "PRIVATE_FILE.csv",
                "site_id": "PRIVATE_ID",
                "coordinates": [
                    -28.712345,
                    -49.512345,
                ],
                "total_rows": True,
                "source_count": -1,
            },
        )

        try:

            raise NodesValidationError(
                "PRIVATE_WRAPPER"
            ) from cause

        except NodesValidationError as error:

            result = agent._nodes_mapping_diagnostic(
                error,
                stage="experimental_compilation",
            )

        self.assertIsInstance(result, dict)

        self.assertEqual(
            result["compiler_diagnostic"],
            {
                "code": "missing_source_columns",
                "stage": "source_reading",
                "affected_fields": [
                    "mount_height_m",
                ],
                "missing_column_count": 1,
            },
        )

        self.assert_safe(result)

    # --------------------------------------------------
    # NDG06: contrato legado e codigo desconhecido
    # --------------------------------------------------

    def test_NDG06_legacy_contract(self):

        agent = self.diagnostic_agent()

        errors = [
            NodesValidationError(
                "PRIVATE_LEGACY"
            ),
            NodesValidationError(
                "PRIVATE_UNKNOWN",
                diagnostic={
                    "code": "PRIVATE_CODE",
                    "stage": "canonical_validation",
                },
            ),
        ]

        for error in errors:

            with self.subTest(error=type(error).__name__):

                result = agent._nodes_mapping_diagnostic(
                    error,
                    stage="experimental_compilation",
                )

                self.assertIsInstance(result, dict)

                self.assertEqual(
                    set(result),
                    {
                        "stage",
                        "error_type",
                        "detail",
                    },
                )

                self.assert_safe(result)

    # --------------------------------------------------
    # NDG07: autocorrecao de campo obrigatorio ausente
    # --------------------------------------------------

    def test_NDG07_agent_corrects_missing_field(self):

        fixture = self.integration_fixture()

        original = fixture.source.read_bytes()

        correct = fixture.proposal()

        incorrect = copy.deepcopy(correct)

        sources = self.mapping_sources(incorrect)

        self.assertIn(
            "mount_height_m",
            sources[0]["constants"],
        )

        del sources[0]["constants"]["mount_height_m"]

        fixture_result = fixture.agent([
            incorrect,
            correct,
            fixture.question(),
        ])

        self.assertIsInstance(fixture_result, tuple)

        agents = [
            item
            for item in fixture_result
            if isinstance(item, ScenarioAgentOpenAI)
        ]

        self.assertEqual(
            len(agents),
            1,
            "A fixture deve retornar exatamente um agente.",
        )

        agent = agents[0]

        agent.chat(
            "Todos os equipamentos possuem altura "
            "de instalacao de 7 metros. "
            "Proponha e valide o mapeamento."
        )

        calls = agent.client.responses.calls

        self.assertEqual(len(calls), 2)

        retry = json.dumps(
            calls[1]["input"],
            ensure_ascii=False,
        )

        self.assertIn(
            "compiler_diagnostic",
            retry,
        )

        self.assertIn(
            "missing_required_fields",
            retry,
        )

        self.assertIn(
            "mount_height_m",
            retry,
        )

        self.assertIn(
            "experimental_compilation",
            retry,
        )

        project = fixture.source.parent.parent

        self.assertFalse(
            (project / "nodes.csv").exists()
        )

        self.assertFalse(
            (project / "nodes_config.toml").exists()
        )

        agent.chat(
            "Confirmo o mapeamento do nodes.csv"
        )

        self.assertTrue(
            (project / "nodes.csv").is_file()
        )

        self.assertTrue(
            (project / "nodes_config.toml").is_file()
        )

        self.assertEqual(
            fixture.source.read_bytes(),
            original,
        )

        self.assertFalse(
            (project / "scenario.toml").exists()
        )

    # --------------------------------------------------
    # NDG08: autocorrecao de coluna inexistente
    # --------------------------------------------------

    def test_NDG08_agent_corrects_source_column(self):

        fixture = self.integration_fixture()

        original = fixture.source.read_bytes()

        correct = fixture.proposal()

        incorrect = copy.deepcopy(correct)

        sources = self.mapping_sources(incorrect)

        sources[0]["columns"]["lat"] = (
            "COLUNA_INEXISTENTE"
        )

        fixture_result = fixture.agent([
            incorrect,
            correct,
            fixture.question(),
        ])

        self.assertIsInstance(fixture_result, tuple)

        agents = [
            item
            for item in fixture_result
            if isinstance(item, ScenarioAgentOpenAI)
        ]

        self.assertEqual(
            len(agents),
            1,
            "A fixture deve retornar exatamente um agente.",
        )

        agent = agents[0]

        agent.chat(
            "Investigue e valide o mapeamento "
            "das coordenadas dos equipamentos."
        )

        calls = agent.client.responses.calls

        self.assertEqual(len(calls), 2)

        retry = json.dumps(
            calls[1]["input"],
            ensure_ascii=False,
        )

        self.assertIn(
            "compiler_diagnostic",
            retry,
        )

        self.assertIn(
            "missing_source_columns",
            retry,
        )

        self.assertIn(
            "affected_fields",
            retry,
        )

        project = fixture.source.parent.parent

        self.assertFalse(
            (project / "nodes.csv").exists()
        )

        self.assertFalse(
            (project / "nodes_config.toml").exists()
        )

        agent.chat(
            "Confirmo o mapeamento do nodes.csv"
        )

        self.assertTrue(
            (project / "nodes.csv").is_file()
        )

        self.assertEqual(
            fixture.source.read_bytes(),
            original,
        )

        self.assertFalse(
            (project / "scenario.toml").exists()
        )


if __name__ == "__main__":
    unittest.main()
