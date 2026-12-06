"""Testes funcionais do adaptador generico."""

import csv
import hashlib
import math
import tempfile
import unittest

from pathlib import Path

from cisei_scenario_sdk.nodes_compiler import (
    NodesCompiler,
    NodesValidationError,
)


CONFIG = """
[compiler]
adapter = "generic"
output = "nodes.csv"

[[sources]]
file = "medidores.csv"
encoding = "utf-8-sig"
delimiter = ";"
decimal_separator = ","

[sources.columns]
site_id = "IDENTIFICADOR"
lat = "LATITUDE"
lon = "LONGITUDE"

[sources.constants]
device_profile = "lorawan_meter"
kind = "leaf"
mount_height_m = 7.0
connected = false
can_route = false
rank = inf
"""


SOURCE = (
    "IDENTIFICADOR;LATITUDE;LONGITUDE\n"
    "MED_001;-28,7000;-49,5000\n"
    "MED_002;-28,7100;-49,5100\n"
)


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


class GenericCompilerTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)
        self.data = self.project / "data"
        self.data.mkdir()

        self.source = self.data / "medidores.csv"
        self.config = self.project / "nodes_config.toml"
        self.output = self.project / "nodes.csv"

        self.source.write_text(
            SOURCE,
            encoding="utf-8",
        )

        self.config.write_text(
            CONFIG,
            encoding="utf-8",
        )

    def compile(self):

        compiler = NodesCompiler(self.project)

        result = compiler.prepare_output()

        self.assertTrue(self.output.is_file())

        return compiler, result

    def rows(self):

        with self.output.open(
            encoding="utf-8-sig",
            newline="",
        ) as stream:

            return list(csv.DictReader(stream))

    def test_NG01_compile_noncanonical_source(self):

        compiler, _ = self.compile()

        rows = self.rows()

        self.assertEqual(len(rows), 2)

        self.assertEqual(
            {row["site_id"] for row in rows},
            {"MED_001", "MED_002"},
        )

        for row in rows:

            self.assertEqual(
                row["device_profile"],
                "lorawan_meter",
            )

            self.assertEqual(row["kind"], "leaf")

            self.assertEqual(
                float(row["mount_height_m"]),
                7.0,
            )

            self.assertEqual(
                row["connected"].lower(),
                "false",
            )

            self.assertEqual(
                row["can_route"].lower(),
                "false",
            )

        self.assertEqual(
            compiler.last_report.strategy,
            "generic_adapter",
        )

        self.assertEqual(
            compiler.last_report.rows_written,
            2,
        )

        compiler.read_csv(self.output)

    def test_NG02_decimal_separator(self):

        self.compile()

        rows = {
            row["site_id"]: row
            for row in self.rows()
        }

        self.assertAlmostEqual(
            float(rows["MED_001"]["lat"]),
            -28.7,
        )

        self.assertAlmostEqual(
            float(rows["MED_001"]["lon"]),
            -49.5,
        )

    def test_NG03_preserve_infinite_rank(self):

        self.compile()

        for row in self.rows():

            self.assertEqual(
                float(row["rank"]),
                math.inf,
            )

    def test_NG04_missing_source_column(self):

        self.config.write_text(
            CONFIG.replace(
                'lat = "LATITUDE"',
                'lat = "COLUNA_INEXISTENTE"',
            ),
            encoding="utf-8",
        )

        compiler = NodesCompiler(self.project)

        with self.assertRaises(NodesValidationError):

            compiler.prepare_output()

        self.assertFalse(self.output.exists())

    def test_NG05_missing_required_parameter(self):

        self.config.write_text(
            CONFIG.replace(
                "mount_height_m = 7.0",
                "",
            ),
            encoding="utf-8",
        )

        compiler = NodesCompiler(self.project)

        with self.assertRaises(NodesValidationError):

            compiler.prepare_output()

        self.assertFalse(self.output.exists())

    def test_NG06_reject_duplicate_identifiers(self):

        self.source.write_text(
            SOURCE.replace(
                "MED_002",
                "MED_001",
            ),
            encoding="utf-8",
        )

        compiler = NodesCompiler(self.project)

        with self.assertRaises(NodesValidationError):

            compiler.prepare_output()

        self.assertFalse(self.output.exists())

    def test_NG07_preserve_original_files(self):

        before_source = sha256(self.source)
        before_config = sha256(self.config)

        self.compile()

        self.assertEqual(
            sha256(self.source),
            before_source,
        )

        self.assertEqual(
            sha256(self.config),
            before_config,
        )

    def test_NG08_reuse_existing_nodes(self):

        compiler, _ = self.compile()

        before = sha256(self.output)

        self.source.write_text(
            SOURCE.replace(
                "MED_001",
                "MED_999",
            ),
            encoding="utf-8",
        )

        compiler.prepare_output()

        self.assertEqual(
            sha256(self.output),
            before,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
