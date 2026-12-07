from __future__ import annotations

import csv
import hashlib
import tempfile
import unittest

from pathlib import Path

from cisei_scenario_sdk.nodes_agent_tools import (
    NodesAgentTools,
    NodesAgentToolsError,
)


class TestNodesCategoricalContext(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)

        self.data = self.project / "data"
        self.data.mkdir()

        self.source = self.data / "cadastro.csv"

        self.tools = NodesAgentTools(self.project)

        self.write_csv(
            [
                "COD_ATIVO",
                "TIPO_ATIVO",
                "LATITUDE",
                "LONGITUDE",
            ],
            [
                ["0001", "RELIGADOR", "-28.70", "-49.50"],
                ["0002", "RELIGADOR", "-28.72", "-49.52"],
                ["0003", "MEDIDOR", "-28.74", "-49.54"],
                ["0004", "MEDIDOR", "-28.76", "-49.56"],
                ["GW001", "GATEWAY_LORAWAN", "-28.73", "-49.53"],
            ],
        )

    def write_csv(self, headers, rows):

        with self.source.open(
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as stream:

            writer = csv.writer(
                stream,
                delimiter=";",
            )

            writer.writerow(headers)
            writer.writerows(rows)

    def inspect(self, include_categories=True):

        return self.tools.inspect_source(
            self.source.name,
            encoding="utf-8-sig",
            delimiter=";",
            include_categories=include_categories,
        )

    def categories(self):

        return self.inspect()["categorical_columns"]

    def test_CT01_legacy_contract(self):

        result = self.tools.inspect_source(
            self.source.name,
            encoding="utf-8-sig",
            delimiter=";",
        )

        self.assertEqual(result["row_count"], 5)
        self.assertTrue(result["scan_complete"])

        self.assertNotIn(
            "categorical_columns",
            result,
        )

        self.assertNotIn(
            "categorical_summary",
            result,
        )

        self.assertEqual(
            result,
            self.inspect(False),
        )

    def test_CT02_hd_categories(self):

        categories = self.categories()

        self.assertEqual(
            set(categories),
            {"TIPO_ATIVO"},
        )

        profile = categories["TIPO_ATIVO"]

        self.assertEqual(
            profile["distinct_count"],
            3,
        )

        self.assertTrue(profile["complete"])

        self.assertEqual(
            set(profile["values"]),
            {
                "RELIGADOR",
                "MEDIDOR",
                "GATEWAY_LORAWAN",
            },
        )

    def test_CT03_exact_frequencies(self):

        profile = self.categories()["TIPO_ATIVO"]

        self.assertEqual(
            profile["values"],
            {
                "RELIGADOR": 2,
                "MEDIDOR": 2,
                "GATEWAY_LORAWAN": 1,
            },
        )

        self.assertEqual(
            profile["nonempty_count"],
            5,
        )

        self.assertEqual(
            profile["missing_count"],
            0,
        )

    def test_CT04_unique_identifiers_omitted(self):

        self.write_csv(
            ["IDENTIFICADOR", "TIPO"],
            [
                ["ABC001", "MEDIDOR"],
                ["ABC002", "MEDIDOR"],
                ["ABC003", "GATEWAY"],
            ],
        )

        categories = self.categories()

        self.assertNotIn(
            "IDENTIFICADOR",
            categories,
        )

        self.assertIn("TIPO", categories)

    def test_CT05_numeric_columns_omitted(self):

        self.write_csv(
            ["LAT", "LON", "ALTURA", "TIPO"],
            [
                ["-28.7", "-49.5", "7,0", "A"],
                ["-28.7", "-49.5", "7,0", "A"],
                ["-28.8", "-49.6", "8,0", "B"],
            ],
        )

        self.assertEqual(
            set(self.categories()),
            {"TIPO"},
        )

    def test_CT06_missing_values(self):

        self.write_csv(
            ["ID", "TIPO"],
            [
                ["001", "MEDIDOR"],
                ["002", ""],
                ["003", "MEDIDOR"],
                ["004", "   "],
                ["005", "GATEWAY"],
            ],
        )

        profile = self.categories()["TIPO"]

        self.assertEqual(
            profile["missing_count"],
            2,
        )

        self.assertEqual(
            profile["nonempty_count"],
            3,
        )

        self.assertEqual(
            profile["values"],
            {
                "MEDIDOR": 2,
                "GATEWAY": 1,
            },
        )

    def test_CT07_whitespace_normalization(self):

        self.write_csv(
            ["ID", "TIPO"],
            [
                ["001", " MEDIDOR"],
                ["002", "MEDIDOR "],
                ["003", " MEDIDOR "],
                ["004", "GATEWAY"],
            ],
        )

        profile = self.categories()["TIPO"]

        self.assertEqual(
            profile["values"],
            {
                "MEDIDOR": 3,
                "GATEWAY": 1,
            },
        )

    def test_CT08_cardinality_limit(self):

        limit = self.tools.MAX_PROFILE_VALUES

        rows = [
            [str(i), f"CATEGORIA_{i}"]
            for i in range(limit + 1)
        ]

        rows.append(
            ["9999", "CATEGORIA_0"]
        )

        self.write_csv(
            ["ID", "TIPO"],
            rows,
        )

        self.assertNotIn(
            "TIPO",
            self.categories(),
        )

    def test_CT09_long_values_omitted(self):

        long_value = (
            "A" * (
                self.tools.MAX_CATEGORY_CHARS + 1
            )
        )

        self.write_csv(
            ["ID", "DESCRICAO", "TIPO"],
            [
                ["001", long_value, "A"],
                ["002", long_value, "A"],
                ["003", long_value, "B"],
            ],
        )

        categories = self.categories()

        self.assertNotIn(
            "DESCRICAO",
            categories,
        )

        self.assertIn("TIPO", categories)

    def test_CT10_column_limit(self):

        limit = self.tools.MAX_CATEGORY_COLUMNS

        headers = [
            f"CAT_{i}"
            for i in range(limit + 3)
        ]

        self.write_csv(
            headers,
            [
                ["A"] * len(headers),
                ["A"] * len(headers),
                ["B"] * len(headers),
            ],
        )

        result = self.inspect()

        self.assertEqual(
            len(result["categorical_columns"]),
            limit,
        )

        summary = result["categorical_summary"]

        self.assertTrue(summary["truncated"])

        self.assertEqual(
            summary["eligible_column_count"],
            limit + 3,
        )

        self.assertEqual(
            summary["omitted_column_count"],
            3,
        )

    def test_CT11_empty_columns(self):

        self.write_csv(
            ["ID", "VAZIA", "TIPO"],
            [
                ["001", "", "A"],
                ["002", " ", "A"],
                ["003", "", "B"],
            ],
        )

        categories = self.categories()

        self.assertNotIn(
            "VAZIA",
            categories,
        )

        self.assertIn("TIPO", categories)

    def test_CT12_original_source_unchanged(self):

        before = hashlib.sha256(
            self.source.read_bytes()
        ).hexdigest()

        self.inspect()

        after = hashlib.sha256(
            self.source.read_bytes()
        ).hexdigest()

        self.assertEqual(before, after)

        self.assertEqual(
            sorted(p.name for p in self.data.iterdir()),
            ["cadastro.csv"],
        )

        self.assertFalse(
            (self.project / "nodes.csv").exists()
        )

        self.assertFalse(
            (self.project / "nodes_config.toml").exists()
        )

    def test_CT13_incomplete_scan_rejected(self):

        self.tools.MAX_SCAN_ROWS = 3

        with self.assertRaises(
            NodesAgentToolsError
        ):
            self.inspect()

    def test_CT14_invalid_parameter(self):

        for value in (
            "true",
            1,
            None,
            [],
            {},
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    NodesAgentToolsError
                ):
                    self.inspect(value)

    def test_CT15_malformed_rows_rejected(self):

        for content in (
            "ID;TIPO\n001;A\n002\n",
            "ID;TIPO\n001;A\n002;B;EXTRA\n",
        ):

            with self.subTest(content=content):

                self.source.write_text(
                    content,
                    encoding="utf-8-sig",
                )

                with self.assertRaises(
                    NodesAgentToolsError
                ):
                    self.inspect()


if __name__ == "__main__":
    unittest.main()
