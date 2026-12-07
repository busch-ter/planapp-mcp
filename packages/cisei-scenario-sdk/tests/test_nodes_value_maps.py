from __future__ import annotations

import copy
import csv
import hashlib
import tempfile
import unittest

from pathlib import Path

import tomlkit

from cisei_scenario_sdk.nodes_compiler import (
    NodesCompiler,
    NodesValidationError,
)

from cisei_scenario_sdk.nodes_config_loader import (
    load_generic_config,
)

from cisei_scenario_sdk.nodes_source_generic import (
    GenericSourceError,
    read_generic_source,
    read_generic_sources,
)


class TestNodesValueMaps(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)
        self.data = self.project / "data"
        self.data.mkdir()

        self.config_path = (
            self.project / "nodes_config.toml"
        )

        self.output = self.project / "nodes.csv"

        self.cadastro = (
            self.data / "cadastro_equipamentos.csv"
        )

        self.cadastro.write_text(
            "COD_ATIVO;TIPO_ATIVO\n"
            "0001;RELIGADOR\n"
            "0002;RELIGADOR\n"
            "0003;MEDIDOR\n"
            "0004;MEDIDOR\n"
            "GW001;GATEWAY_LORAWAN\n",
            encoding="utf-8-sig",
        )

        (self.data / "localizacao.csv").write_text(
            "IDENTIFICADOR;LATITUDE;LONGITUDE\n"
            "0001;-28.7000;-49.5000\n"
            "0002;-28.7200;-49.5200\n"
            "0003;-28.7400;-49.5400\n"
            "0004;-28.7600;-49.5600\n"
            "GW001;-28.7300;-49.5300\n",
            encoding="utf-8-sig",
        )

        (self.data / "instalacoes.csv").write_text(
            "ID_EQUIP;ALTURA_METROS\n"
            "0001;7.0\n"
            "0002;8.0\n"
            "0003;4.0\n"
            "0004;5.0\n"
            "GW001;30.0\n",
            encoding="utf-8-sig",
        )

        def rule(leaf, gateway):
            return {
                "column": "TIPO_ATIVO",
                "values": {
                    "RELIGADOR": leaf,
                    "MEDIDOR": leaf,
                    "GATEWAY_LORAWAN": gateway,
                },
            }

        self.document = {
            "compiler": {
                "adapter": "generic",
                "output": "nodes.csv",
                "merge_mode": "join_by_site_id",
            },
            "sources": [
                {
                    "file": "cadastro_equipamentos.csv",
                    "encoding": "utf-8-sig",
                    "delimiter": ";",
                    "columns": {
                        "site_id": "COD_ATIVO",
                    },
                    "value_maps": {
                        "device_profile": rule(
                            "lorawan_meter",
                            "lorawan_gateway",
                        ),
                        "kind": rule("leaf", "cell"),
                        "connected": rule(False, True),
                        "can_route": rule(False, True),
                        "rank": rule("inf", 0.0),
                    },
                },
                {
                    "file": "localizacao.csv",
                    "encoding": "utf-8-sig",
                    "delimiter": ";",
                    "columns": {
                        "site_id": "IDENTIFICADOR",
                        "lat": "LATITUDE",
                        "lon": "LONGITUDE",
                    },
                },
                {
                    "file": "instalacoes.csv",
                    "encoding": "utf-8-sig",
                    "delimiter": ";",
                    "columns": {
                        "site_id": "ID_EQUIP",
                        "mount_height_m": "ALTURA_METROS",
                    },
                },
            ],
        }

        self.write_config()

    @property
    def source(self):
        return self.document["sources"][0]

    @property
    def maps(self):
        return self.source["value_maps"]

    def write_config(self):
        self.config_path.write_text(
            tomlkit.dumps(self.document),
            encoding="utf-8",
        )

    def load(self):
        self.write_config()
        return load_generic_config(self.config_path)

    def read_source(self):
        config = self.load()
        return read_generic_source(
            self.data,
            config.sources[0],
        )

    def compile(self):
        self.write_config()
        compiler = NodesCompiler(self.project)
        path = compiler.prepare_output()
        return compiler.read_csv(path)

    def source_hashes(self):
        return {
            p.name: hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in self.data.glob("*.csv")
        }

    def replace_category(self, old, new):
        text = self.cadastro.read_text(
            encoding="utf-8-sig"
        )

        self.cadastro.write_text(
            text.replace(old, new),
            encoding="utf-8-sig",
        )

    def test_VM01_load_toml(self):
        config = self.load()

        self.assertEqual(len(config.sources), 3)

        self.assertEqual(
            len(config.sources[0].value_maps),
            5,
        )

        self.assertEqual(
            config.merge_mode,
            "join_by_site_id",
        )

    def test_VM02_heterogeneous_classification(self):
        rows = self.read_source()

        leaves = [
            row for row in rows
            if row["kind"] == "leaf"
        ]

        cells = [
            row for row in rows
            if row["kind"] == "cell"
        ]

        self.assertEqual(len(leaves), 4)
        self.assertEqual(len(cells), 1)

        for row in leaves:
            self.assertEqual(
                row["device_profile"],
                "lorawan_meter",
            )
            self.assertIs(row["connected"], False)
            self.assertIs(row["can_route"], False)

        gateway = cells[0]

        self.assertEqual(gateway["site_id"], "GW001")

        self.assertEqual(
            gateway["device_profile"],
            "lorawan_gateway",
        )

        self.assertIs(gateway["connected"], True)
        self.assertIs(gateway["can_route"], True)

    def test_VM03_join_three_sources(self):
        rows = read_generic_sources(
            self.data,
            self.load(),
        )

        self.assertEqual(len(rows), 5)

        gateway = next(
            row for row in rows
            if row["site_id"] == "GW001"
        )

        self.assertEqual(gateway["lat"], -28.73)
        self.assertEqual(gateway["lon"], -49.53)

        self.assertEqual(
            gateway["mount_height_m"],
            30.0,
        )

    def test_VM04_canonical_columns(self):
        rows = self.compile()

        self.assertEqual(len(rows), 5)

        with self.output.open(
            encoding="utf-8",
            newline="",
        ) as stream:

            reader = csv.DictReader(stream)

            self.assertEqual(
                tuple(reader.fieldnames),
                NodesCompiler.COLUMNS,
            )

        for row in rows:
            self.assertEqual(len(row), 11)
            self.assertEqual(row["x"], "")
            self.assertEqual(row["y"], "")

    def test_VM05_leading_zeros(self):
        rows = self.compile()

        self.assertEqual(
            [row["site_id"] for row in rows],
            [
                "0001",
                "0002",
                "0003",
                "0004",
                "GW001",
            ],
        )

    def test_VM06_infinite_rank(self):
        rows = self.compile()

        for row in rows:

            if row["kind"] == "leaf":
                self.assertEqual(row["rank"], "inf")
                self.assertEqual(
                    row["connected"],
                    "FALSE",
                )
            else:
                self.assertEqual(row["rank"], "0.0")
                self.assertEqual(
                    row["connected"],
                    "TRUE",
                )

    def test_VM07_original_sources_unchanged(self):
        before = self.source_hashes()

        self.compile()

        self.assertEqual(
            before,
            self.source_hashes(),
        )

    def test_VM08_unknown_category(self):
        self.replace_category(
            "GATEWAY_LORAWAN",
            "DESCONHECIDO",
        )

        with self.assertRaises(
            GenericSourceError
        ) as ctx:

            self.read_source()

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "unmapped_category",
        )

    def test_VM09_empty_category(self):
        self.replace_category(
            "GATEWAY_LORAWAN",
            "",
        )

        with self.assertRaises(
            GenericSourceError
        ) as ctx:

            self.read_source()

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "unmapped_category",
        )

    def test_VM10_missing_source_column(self):
        self.maps["kind"]["column"] = (
            "COLUNA_INEXISTENTE"
        )

        with self.assertRaises(
            GenericSourceError
        ) as ctx:

            self.read_source()

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "missing_source_columns",
        )

        self.assertIn(
            "kind",
            ctx.exception.diagnostic[
                "affected_fields"
            ],
        )

    def test_VM11_overlap_constants(self):
        self.source["constants"] = {
            "kind": "leaf",
        }

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM12_overlap_columns(self):
        self.source["columns"]["kind"] = (
            "TIPO_ATIVO"
        )

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM13_unknown_canonical_field(self):
        self.maps["campo_inexistente"] = (
            copy.deepcopy(self.maps["kind"])
        )

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM14_conditional_site_id(self):
        self.maps["site_id"] = (
            copy.deepcopy(self.maps["kind"])
        )

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM15_invalid_boolean(self):
        self.maps["connected"]["values"][
            "MEDIDOR"
        ] = "talvez"

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM16_invalid_kind(self):
        self.maps["kind"]["values"][
            "MEDIDOR"
        ] = "invalid_kind"

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM17_empty_values(self):
        self.maps["kind"]["values"] = {}

        with self.assertRaises(GenericSourceError):
            self.load()

    def test_VM18_invalid_rank(self):
        for value in ("nan", "-inf", "abc", True):

            with self.subTest(value=value):

                self.maps["rank"]["values"][
                    "MEDIDOR"
                ] = value

                with self.assertRaises(
                    GenericSourceError
                ):
                    self.load()

    def test_VM19_legacy_configuration(self):
        del self.source["value_maps"]

        self.source["constants"] = {
            "device_profile": "lorawan_meter",
            "kind": "leaf",
            "connected": False,
            "can_route": False,
            "rank": "inf",
        }

        rows = self.compile()

        self.assertEqual(len(rows), 5)

        self.assertTrue(
            all(
                row["kind"] == "leaf"
                for row in rows
            )
        )

    def test_VM20_invalid_inventory_not_published(self):

        # A regra isolada aceita rank infinito,
        # mas a validacao canonica deve rejeita-lo
        # quando o dispositivo esta conectado.

        self.maps["rank"]["values"][
            "GATEWAY_LORAWAN"
        ] = "inf"

        before = self.source_hashes()

        with self.assertRaises(
            NodesValidationError
        ):
            self.compile()

        self.assertFalse(self.output.exists())

        self.assertEqual(
            before,
            self.source_hashes(),
        )


if __name__ == "__main__":
    unittest.main()
