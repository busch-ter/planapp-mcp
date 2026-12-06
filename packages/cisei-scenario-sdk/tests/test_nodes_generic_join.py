"""Testes de consolidacao declarativa de fontes genericas."""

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


JOIN_CONFIG = """
[compiler]
adapter = "generic"
output = "nodes.csv"
merge_mode = "join_by_site_id"

[[sources]]
file = "localizacao.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "COD"
lat = "LAT"
lon = "LON"

[[sources]]
file = "equipamentos.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "ID"
device_profile = "PERFIL"
mount_height_m = "ALTURA"

[sources.constants]
kind = "leaf"
connected = false
can_route = false
rank = inf
"""


LOCATION = (
    "COD;LAT;LON\n"
    "001;-28.7;-49.5\n"
    "002;-28.8;-49.6\n"
)


EQUIPMENT = (
    "ID;PERFIL;ALTURA\n"
    "002;lorawan_meter;8.0\n"
    "001;lorawan_meter;7.0\n"
)


CONCAT_CONFIG = """
[compiler]
adapter = "generic"
output = "nodes.csv"
merge_mode = "concat"

[[sources]]
file = "medidores.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "COD"
lat = "LAT"
lon = "LON"

[sources.constants]
device_profile = "lorawan_meter"
kind = "leaf"
mount_height_m = 7.0
connected = false
can_route = false
rank = inf

[[sources]]
file = "gateways.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "ID"
lat = "LATITUDE"
lon = "LONGITUDE"

[sources.constants]
device_profile = "lorawan_gateway"
kind = "cell"
mount_height_m = 25.0
connected = true
can_route = true
rank = 0.0
"""


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


class GenericJoinTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)

        self.data = self.project / "data"
        self.data.mkdir()

        self.config = (
            self.project / "nodes_config.toml"
        )

        self.output = (
            self.project / "nodes.csv"
        )

        self.location = (
            self.data / "localizacao.csv"
        )

        self.equipment = (
            self.data / "equipamentos.csv"
        )

        self.config.write_text(
            JOIN_CONFIG,
            encoding="utf-8",
        )

        self.location.write_text(
            LOCATION,
            encoding="utf-8",
        )

        self.equipment.write_text(
            EQUIPMENT,
            encoding="utf-8",
        )

    def compile(self):

        compiler = NodesCompiler(self.project)

        compiler.prepare_output()

        self.assertTrue(
            self.output.is_file()
        )

        compiler.read_csv(self.output)

        return compiler

    def rows(self):

        with self.output.open(
            encoding="utf-8-sig",
            newline="",
        ) as stream:

            return {
                row["site_id"]: row
                for row in csv.DictReader(stream)
            }

    def assert_compilation_rejected(self):

        compiler = NodesCompiler(self.project)

        with self.assertRaises(
            NodesValidationError
        ) as context:

            compiler.prepare_output()

        self.assertFalse(
            self.output.exists()
        )

        return str(context.exception)

    def test_NG09_join_complementary_sources(self):

        compiler = self.compile()

        rows = self.rows()

        self.assertEqual(
            set(rows),
            {"001", "002"},
        )

        self.assertEqual(
            compiler.last_report.strategy,
            "generic_join_by_site_id",
        )

        self.assertEqual(
            compiler.last_report.rows_written,
            2,
        )

        self.assertEqual(
            len(
                compiler.last_report.selected_sources
            ),
            2,
        )

        self.assertAlmostEqual(
            float(rows["001"]["lat"]),
            -28.7,
        )

        self.assertAlmostEqual(
            float(rows["002"]["lon"]),
            -49.6,
        )

        self.assertEqual(
            float(rows["001"]["mount_height_m"]),
            7.0,
        )

        self.assertEqual(
            float(rows["002"]["mount_height_m"]),
            8.0,
        )

        for row in rows.values():

            self.assertEqual(
                row["device_profile"],
                "lorawan_meter",
            )

            self.assertEqual(
                row["kind"],
                "leaf",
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
                float(row["rank"]),
                math.inf,
            )

    def test_NG10_reject_conflicting_values(self):

        config = JOIN_CONFIG.replace(
            'mount_height_m = "ALTURA"',
            'mount_height_m = "ALTURA"\n'
            'lat = "LAT_EXTRA"',
        )

        self.config.write_text(
            config,
            encoding="utf-8",
        )

        self.equipment.write_text(
            "ID;PERFIL;ALTURA;LAT_EXTRA\n"
            "001;lorawan_meter;7.0;-29.0\n"
            "002;lorawan_meter;8.0;-28.8\n",
            encoding="utf-8",
        )

        error = self.assert_compilation_rejected()

        self.assertIn(
            "Conflito",
            error,
        )

        self.assertIn(
            "localizacao.csv",
            error,
        )

        self.assertIn(
            "equipamentos.csv",
            error,
        )

    def test_NG11_reject_incompatible_inventories(self):

        self.equipment.write_text(
            "ID;PERFIL;ALTURA\n"
            "001;lorawan_meter;7.0\n"
            "003;lorawan_meter;8.0\n",
            encoding="utf-8",
        )

        error = self.assert_compilation_rejected()

        self.assertIn(
            "Inventarios complementares",
            error,
        )

    def test_NG12_reject_duplicate_source_keys(self):

        self.equipment.write_text(
            "ID;PERFIL;ALTURA\n"
            "001;lorawan_meter;7.0\n"
            "001;lorawan_meter;8.0\n",
            encoding="utf-8",
        )

        error = self.assert_compilation_rejected()

        self.assertIn(
            "site_id duplicado",
            error,
        )

    def test_NG13_concat_distinct_inventories(self):

        self.config.write_text(
            CONCAT_CONFIG,
            encoding="utf-8",
        )

        (self.data / "medidores.csv").write_text(
            "COD;LAT;LON\n"
            "MED_001;-28.7;-49.5\n"
            "MED_002;-28.8;-49.6\n",
            encoding="utf-8",
        )

        (self.data / "gateways.csv").write_text(
            "ID;LATITUDE;LONGITUDE\n"
            "GW_001;-28.75;-49.55\n",
            encoding="utf-8",
        )

        compiler = self.compile()

        rows = self.rows()

        self.assertEqual(
            set(rows),
            {
                "MED_001",
                "MED_002",
                "GW_001",
            },
        )

        self.assertEqual(
            compiler.last_report.strategy,
            "generic_adapter",
        )

        self.assertEqual(
            rows["GW_001"]["kind"],
            "cell",
        )

        self.assertEqual(
            rows["GW_001"]["connected"].lower(),
            "true",
        )

        self.assertEqual(
            rows["GW_001"]["can_route"].lower(),
            "true",
        )

        self.assertEqual(
            float(rows["GW_001"]["rank"]),
            0.0,
        )

        self.assertEqual(
            float(rows["MED_001"]["rank"]),
            math.inf,
        )

    def test_NG14_preserve_original_sources(self):

        protected = (
            self.config,
            self.location,
            self.equipment,
        )

        before = {
            path: sha256(path)
            for path in protected
        }

        self.compile()

        after = {
            path: sha256(path)
            for path in protected
        }

        self.assertEqual(
            before,
            after,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
