"""Testes das ferramentas de investigacao do agente."""

import hashlib
import tempfile
import unittest

from pathlib import Path

from cisei_scenario_sdk.nodes_agent_tools import (
    NodesAgentTools,
    NodesAgentToolsError,
)


class NodesAgentToolsTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)

        self.data = self.project / "data"
        self.data.mkdir()

        self.location = (
            self.data / "localizacao.csv"
        )

        self.equipment = (
            self.data / "equipamentos.csv"
        )

        self.location.write_text(
            "COD;LAT;LON;MUNICIPIO\n"
            "001;-28.7;-49.5;Criciúma\n"
            "002;-28.8;-49.6;Içara\n"
            "003;-28.9;-49.7;Criciúma\n",
            encoding="cp1252",
        )

        self.equipment.write_text(
            "ID;PERFIL;ALTURA\n"
            "003;lorawan_meter;7.0\n"
            "001;lorawan_meter;8.0\n"
            "002;lorawan_meter;9.0\n",
            encoding="utf-8",
        )

        self.tools = NodesAgentTools(
            self.project
        )

    def test_NA01_list_sources(self):

        (self.data / "documento.pdf").write_bytes(
            b"arquivo de teste"
        )

        result = self.tools.list_sources()

        sources = {
            item["file"]: item
            for item in result["sources"]
        }

        self.assertEqual(
            result["count"],
            3,
        )

        self.assertFalse(
            result["truncated"]
        )

        self.assertTrue(
            sources["localizacao.csv"]["supported"]
        )

        self.assertFalse(
            sources["documento.pdf"]["supported"]
        )

    def test_NA02_inspect_source(self):

        result = self.tools.inspect_source(
            "localizacao.csv"
        )

        self.assertEqual(
            result["encoding"],
            "cp1252",
        )

        self.assertEqual(
            result["delimiter"],
            ";",
        )

        self.assertEqual(
            result["columns"],
            ["COD", "LAT", "LON", "MUNICIPIO"],
        )

        self.assertEqual(
            result["row_count"],
            3,
        )

        self.assertTrue(
            result["scan_complete"]
        )

    def test_NA03_sample_selected_columns(self):

        result = self.tools.sample_rows(
            "localizacao.csv",
            columns=["COD", "MUNICIPIO"],
            limit=2,
        )

        self.assertEqual(
            len(result["samples"]),
            2,
        )

        self.assertEqual(
            result["samples"][0]["values"],
            {
                "COD": "001",
                "MUNICIPIO": "Criciúma",
            },
        )

        self.assertTrue(
            result["truncated"]
        )

        with self.assertRaises(
            NodesAgentToolsError
        ):

            self.tools.sample_rows(
                "localizacao.csv",
                limit=100,
            )

    def test_NA04_candidate_key(self):

        result = self.tools.profile_column(
            "localizacao.csv",
            "COD",
        )

        self.assertEqual(
            result["row_count"],
            3,
        )

        self.assertEqual(
            result["distinct_count"],
            3,
        )

        self.assertEqual(
            result["missing_count"],
            0,
        )

        self.assertEqual(
            result["duplicate_rows"],
            0,
        )

        self.assertTrue(
            result["is_candidate_key"]
        )

    def test_NA05_missing_and_duplicate_values(self):

        self.equipment.write_text(
            "ID;PERFIL;ALTURA\n"
            "001;lorawan_meter;7.0\n"
            "001;lorawan_meter;8.0\n"
            ";lorawan_meter;9.0\n",
            encoding="utf-8",
        )

        result = self.tools.profile_column(
            "equipamentos.csv",
            "ID",
            delimiter=";",
        )

        self.assertEqual(
            result["missing_count"],
            1,
        )

        self.assertEqual(
            result["duplicate_rows"],
            1,
        )

        self.assertEqual(
            result["distinct_count"],
            1,
        )

        self.assertFalse(
            result["is_candidate_key"]
        )

    def test_NA06_one_to_one_relationship(self):

        result = self.tools.inspect_relationship(
            "localizacao.csv",
            "COD",
            "equipamentos.csv",
            "ID",
        )

        self.assertEqual(
            result["cardinality"],
            "one_to_one",
        )

        self.assertEqual(
            result["shared_keys"],
            3,
        )

        self.assertEqual(
            result["left_coverage"],
            1.0,
        )

        self.assertEqual(
            result["right_coverage"],
            1.0,
        )

        self.assertTrue(
            result["strict_join_compatible"]
        )

    def test_NA07_many_to_one_relationship(self):

        self.location.write_text(
            "COD;LAT;LON\n"
            "001;-28.7;-49.5\n"
            "001;-28.8;-49.6\n"
            "002;-28.9;-49.7\n",
            encoding="utf-8",
        )

        result = self.tools.inspect_relationship(
            "localizacao.csv",
            "COD",
            "equipamentos.csv",
            "ID",
        )

        self.assertEqual(
            result["cardinality"],
            "many_to_one",
        )

        self.assertEqual(
            result["left_duplicate_rows"],
            1,
        )

        self.assertFalse(
            result["strict_join_compatible"]
        )

    def test_NA08_partial_inventory_overlap(self):

        self.equipment.write_text(
            "ID;PERFIL;ALTURA\n"
            "001;lorawan_meter;7.0\n"
            "004;lorawan_meter;8.0\n",
            encoding="utf-8",
        )

        result = self.tools.inspect_relationship(
            "localizacao.csv",
            "COD",
            "equipamentos.csv",
            "ID",
        )

        self.assertEqual(
            result["shared_keys"],
            1,
        )

        self.assertEqual(
            result["left_only_count"],
            2,
        )

        self.assertEqual(
            result["right_only_count"],
            1,
        )

        self.assertAlmostEqual(
            result["left_coverage"],
            1 / 3,
        )

        self.assertAlmostEqual(
            result["right_coverage"],
            1 / 2,
        )

        self.assertFalse(
            result["strict_join_compatible"]
        )

    def test_NA09_path_protection(self):

        external = (
            self.project / "external.csv"
        )

        external.write_text(
            "ID;VALOR\n001;123\n",
            encoding="utf-8",
        )

        link = self.data / "link.csv"

        link.symlink_to(external)

        for filename in (
            "../external.csv",
            str(external),
            "link.csv",
        ):

            with self.subTest(
                filename=filename
            ):

                with self.assertRaises(
                    NodesAgentToolsError
                ):

                    self.tools.inspect_source(
                        filename
                    )

        result = self.tools.list_sources()

        names = {
            item["file"]
            for item in result["sources"]
        }

        self.assertNotIn(
            "link.csv",
            names,
        )

    def test_NA10_preserve_original_files(self):

        def snapshot():

            return {
                path.relative_to(
                    self.project
                ).as_posix():
                hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()

                for path in self.project.rglob("*")
                if path.is_file()
            }

        before = snapshot()

        self.tools.list_sources()

        self.tools.inspect_source(
            "localizacao.csv"
        )

        self.tools.sample_rows(
            "localizacao.csv"
        )

        self.tools.profile_column(
            "localizacao.csv",
            "COD",
        )

        self.tools.inspect_relationship(
            "localizacao.csv",
            "COD",
            "equipamentos.csv",
            "ID",
        )

        self.assertEqual(
            snapshot(),
            before,
        )

        self.assertFalse(
            (self.project / "nodes.csv").exists()
        )

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
