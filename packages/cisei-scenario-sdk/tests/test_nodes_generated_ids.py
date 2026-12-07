import csv
import hashlib
import tempfile
import unittest

from dataclasses import replace
from pathlib import Path

import tomlkit

from cisei_scenario_sdk.nodes_source_generic import (
    GenericConfig,
    GenericSourceConfig,
    GenericSourceError,
    read_generic_source,
    read_generic_sources,
)

from cisei_scenario_sdk.nodes_config_loader import (
    load_generic_config,
)


class TestGeneratedSiteIds(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.data = self.root / "data"
        self.data.mkdir()

        self.write_source(
            "torres.csv",
            ["X", "Y", "ALTURA"],
            [
                ["578935", "7130497", "33"],
                ["637354", "7184294", "17"],
                ["464050", "7156557", "62"],
            ],
        )

        self.config = GenericSourceConfig(
            file="torres.csv",
            encoding="utf-8",
            delimiter=";",
            columns={
                "x": "X",
                "y": "Y",
                "mount_height_m": "ALTURA",
            },
            constants={
                "device_profile": "lte_cell",
                "kind": "cell",
                "connected": True,
                "can_route": True,
                "rank": 0.0,
            },
            source_crs="EPSG:31982",
            generated={
                "site_id": {
                    "strategy": "sequence",
                    "prefix": "TORRE_",
                    "start": 1,
                    "width": 4,
                }
            },
        )

    def write_source(self, name, headers, rows):
        path = self.data / name

        with path.open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(headers)
            writer.writerows(rows)

        return path

    def read(self, config=None):
        return read_generic_source(
            self.data,
            config or self.config,
        )

    def rule(self, **changes):
        rule = dict(self.config.generated["site_id"])
        rule.update(changes)

        return replace(
            self.config,
            generated={"site_id": rule},
        )

    def test_GI01_sequence(self):
        rows = self.read()

        self.assertEqual(
            [r["site_id"] for r in rows],
            ["TORRE_0001", "TORRE_0002", "TORRE_0003"],
        )

    def test_GI02_reproducibility(self):
        self.assertEqual(self.read(), self.read())

    def test_GI03_custom_start(self):
        rows = self.read(self.rule(start=10))

        self.assertEqual(
            rows[0]["site_id"],
            "TORRE_0010",
        )

    def test_GI04_custom_prefix_and_width(self):
        rows = self.read(
            self.rule(prefix="AUTO_", width=6)
        )

        self.assertEqual(
            rows[0]["site_id"],
            "AUTO_000001",
        )

    def test_GI05_invalid_prefix(self):
        for prefix in ("", "A B", "../A", "Á"):
            with self.subTest(prefix=prefix):
                with self.assertRaises(GenericSourceError):
                    self.read(self.rule(prefix=prefix))

    def test_GI06_invalid_start(self):
        for start in (-1, True, 1.5, "1"):
            with self.subTest(start=start):
                with self.assertRaises(GenericSourceError):
                    self.read(self.rule(start=start))

    def test_GI07_invalid_width(self):
        for width in (0, 13, True, 2.5, "4"):
            with self.subTest(width=width):
                with self.assertRaises(GenericSourceError):
                    self.read(self.rule(width=width))

    def test_GI08_sequence_overflow(self):
        with self.assertRaises(GenericSourceError) as ctx:
            self.read(self.rule(start=99, width=2))

        self.assertEqual(
            ctx.exception.diagnostic.get("code"),
            "site_id_sequence_overflow",
        )

    def test_GI09_unknown_strategy(self):
        with self.assertRaises(GenericSourceError):
            self.read(self.rule(strategy="random"))

    def test_GI10_missing_rule_parameter(self):
        rule = dict(self.config.generated["site_id"])
        del rule["width"]

        with self.assertRaises(GenericSourceError):
            self.read(
                replace(
                    self.config,
                    generated={"site_id": rule},
                )
            )

    def test_GI11_mapped_identifier_overlap(self):
        with self.assertRaises(GenericSourceError):
            self.read(
                replace(
                    self.config,
                    columns={
                        **self.config.columns,
                        "site_id": "X",
                    },
                )
            )

    def test_GI12_constant_identifier_overlap(self):
        with self.assertRaises(GenericSourceError):
            self.read(
                replace(
                    self.config,
                    constants={
                        **self.config.constants,
                        "site_id": "FIXO",
                    },
                )
            )

    def test_GI13_forbid_other_generated_fields(self):
        with self.assertRaises(GenericSourceError):
            self.read(
                replace(
                    self.config,
                    generated={
                        "rank": self.config.generated["site_id"]
                    },
                )
            )

    def test_GI14_forbid_artificial_join(self):
        config = GenericConfig(
            sources=(self.config,),
            merge_mode="join_by_site_id",
        )

        with self.assertRaises(GenericSourceError):
            read_generic_sources(self.data, config)

    def test_GI15_original_source_preserved(self):
        path = self.data / "torres.csv"

        before = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        self.read()

        after = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        self.assertEqual(before, after)

    def test_GI16_collision_between_sources(self):
        self.write_source(
            "outras.csv",
            ["X", "Y", "ALTURA"],
            [["578935", "7130497", "33"]],
        )

        second = replace(
            self.config,
            file="outras.csv",
        )

        with self.assertRaises(GenericSourceError):
            read_generic_sources(
                self.data,
                GenericConfig(
                    sources=(self.config, second),
                    merge_mode="concat",
                ),
            )

    def test_GI17_preserve_original_ids(self):
        self.write_source(
            "existentes.csv",
            ["ID", "X", "Y", "ALTURA"],
            [["0001", "578935", "7130497", "33"]],
        )

        config = replace(
            self.config,
            file="existentes.csv",
            columns={
                **self.config.columns,
                "site_id": "ID",
            },
            generated={},
        )

        rows = self.read(config)

        self.assertEqual(rows[0]["site_id"], "0001")

    def test_GI18_collision_with_original_id(self):
        self.write_source(
            "existentes.csv",
            ["ID", "X", "Y", "ALTURA"],
            [
                [
                    "TORRE_0001",
                    "578935",
                    "7130497",
                    "33",
                ]
            ],
        )

        second = replace(
            self.config,
            file="existentes.csv",
            columns={
                **self.config.columns,
                "site_id": "ID",
            },
            generated={},
        )

        with self.assertRaises(GenericSourceError):
            read_generic_sources(
                self.data,
                GenericConfig(
                    sources=(self.config, second),
                    merge_mode="concat",
                ),
            )

    def test_GI19_generated_with_value_maps(self):
        self.write_source(
            "categorias.csv",
            ["X", "Y", "ALTURA", "TIPO"],
            [
                ["578935", "7130497", "33", "A"],
                ["637354", "7184294", "17", "B"],
            ],
        )

        constants = dict(self.config.constants)
        del constants["device_profile"]

        config = replace(
            self.config,
            file="categorias.csv",
            constants=constants,
            value_maps={
                "device_profile": {
                    "column": "TIPO",
                    "values": {
                        "A": "lte_cell_a",
                        "B": "lte_cell_b",
                    },
                }
            },
        )

        rows = self.read(config)

        self.assertEqual(
            [r["device_profile"] for r in rows],
            ["lte_cell_a", "lte_cell_b"],
        )

        self.assertEqual(
            [r["site_id"] for r in rows],
            ["TORRE_0001", "TORRE_0002"],
        )

    def test_GI20_toml_loader(self):
        document = {
            "compiler": {
                "adapter": "generic",
                "output": "nodes.csv",
                "merge_mode": "concat",
            },
            "sources": [
                {
                    "file": self.config.file,
                    "encoding": self.config.encoding,
                    "delimiter": self.config.delimiter,
                    "columns": self.config.columns,
                    "constants": self.config.constants,
                    "source_crs": self.config.source_crs,
                    "generated": self.config.generated,
                }
            ],
        }

        path = self.root / "nodes_config.toml"

        path.write_text(
            tomlkit.dumps(document),
            encoding="utf-8",
        )

        loaded = load_generic_config(path)

        self.assertEqual(
            loaded.sources[0].generated,
            self.config.generated,
        )

        rows = read_generic_sources(self.data, loaded)

        self.assertEqual(len(rows), 3)
        self.assertEqual(
            rows[0]["site_id"],
            "TORRE_0001",
        )

        document["compiler"]["merge_mode"] = (
            "join_by_site_id"
        )

        path.write_text(
            tomlkit.dumps(document),
            encoding="utf-8",
        )

        with self.assertRaises(GenericSourceError):
            load_generic_config(path)

    def test_GI21_palmeira_distribution(self):
        self.write_source(
            "subestacoes.csv",
            ["NOME", "X", "Y", "ALTURA"],
            [
                [
                    f"SE_{i:04d}",
                    str(600000 + i),
                    str(7170000 + i),
                    "30",
                ]
                for i in range(1, 47)
            ],
        )

        self.write_source(
            "torres.csv",
            ["X", "Y", "ALTURA"],
            [
                [
                    str(610000 + i),
                    str(7180000 + i),
                    "27",
                ]
                for i in range(1, 13)
            ],
        )

        self.write_source(
            "automacao.csv",
            ["X", "Y"],
            [
                [
                    str(620000 + i),
                    str(7190000 + i),
                ]
                for i in range(1, 976)
            ],
        )

        sub = replace(
            self.config,
            file="subestacoes.csv",
            columns={
                **self.config.columns,
                "site_id": "NOME",
            },
            generated={},
        )

        auto = replace(
            self.rule(prefix="AUTO_"),
            file="automacao.csv",
            columns={
                "x": "X",
                "y": "Y",
            },
            constants={
                "device_profile": "lte_leaf",
                "kind": "leaf",
                "mount_height_m": 7.0,
                "connected": False,
                "can_route": False,
                "rank": "inf",
            },
        )

        rows = read_generic_sources(
            self.data,
            GenericConfig(
                sources=(sub, self.config, auto),
                merge_mode="concat",
            ),
        )

        self.assertEqual(len(rows), 1033)

        self.assertEqual(
            len({r["site_id"] for r in rows}),
            1033,
        )

        self.assertEqual(
            sum(r["kind"] == "cell" for r in rows),
            58,
        )

        self.assertEqual(
            sum(r["kind"] == "leaf" for r in rows),
            975,
        )

        self.assertEqual(
            rows[-1]["site_id"],
            "AUTO_0975",
        )

        self.assertEqual(
            rows[-1]["rank"],
            float("inf"),
        )

        print("\n===== INVENTARIO EXPERIMENTAL =====")
        print("Registros: 1033")
        print("Identificadores unicos: 1033")
        print("Cell: 58")
        print("Leaf: 975")
        print("Ultimo identificador: AUTO_0975")


if __name__ == "__main__":
    unittest.main()
