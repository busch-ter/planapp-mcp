"""Tests for declarative pole source compilation."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pyproj import Transformer

from cisei_scenario_sdk.poles_compiler import (
    POLES_COLUMNS,
    PolesValidationError,
)

from cisei_scenario_sdk.poles_source_generic import (
    PolesSourceConfig,
    PolesConfig,
    PolesSourceError,
    read_poles_sources,
)


class TestPolesSourceGeneric(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.data = self.root / "data"
        self.data.mkdir()

        self.write(
            "postes.csv",
            "COD,LAT,LON,PERFIL,ALTURA\n"
            "0001,-25.4,-49.2,mesh_node,7\n"
            "0002,-25.5,-49.3,mesh_high_gain,10\n"
        )

        self.source = PolesSourceConfig(
            file="postes.csv",
            encoding="utf-8",
            delimiter=",",
            columns={
                "pole_id": "COD",
                "lat": "LAT",
                "lon": "LON",
                "device_profile": "PERFIL",
                "mount_height_m": "ALTURA",
            },
        )

    def write(self, name, content):
        path = self.data / name
        path.write_text(content, encoding="utf-8")
        return path

    def compile(self, *sources, mode="concat", **kwargs):
        return read_poles_sources(
            self.data,
            PolesConfig(
                sources=tuple(sources),
                merge_mode=mode,
            ),
            **kwargs,
        )

    def test_PS01_direct_mapping(self):
        rows = self.compile(self.source)

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["pole_id"], "0001")
        self.assertEqual(rows[0]["lat"], -25.4)
        self.assertEqual(rows[0]["mount_height_m"], 7.0)
        self.assertEqual(tuple(rows[0]), POLES_COLUMNS)

    def test_PS02_preserve_originals(self):
        path = self.data / "postes.csv"
        before = path.read_bytes()
        config = deepcopy(self.source)

        self.compile(self.source)

        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.source, config)
        self.assertFalse((self.root / "poles.csv").exists())
        self.assertFalse((self.root / "nodes.csv").exists())

    def test_PS03_explicit_constants(self):
        columns = dict(self.source.columns)
        del columns["device_profile"]
        del columns["mount_height_m"]

        source = replace(
            self.source,
            columns=columns,
            constants={
                "device_profile": "mesh_node",
                "mount_height_m": 8.0,
            },
        )

        rows = self.compile(source)

        for row in rows:
            self.assertEqual(
                row["device_profile"], "mesh_node"
            )
            self.assertEqual(
                row["mount_height_m"], 8.0
            )

    def test_PS04_conditional_mapping(self):
        columns = dict(self.source.columns)
        del columns["device_profile"]

        source = replace(
            self.source,
            columns=columns,
            value_maps={
                "device_profile": {
                    "column": "PERFIL",
                    "values": {
                        "mesh_node": "radio_a",
                        "mesh_high_gain": "radio_b",
                    },
                },
            },
        )

        rows = self.compile(source)

        self.assertEqual(
            [r["device_profile"] for r in rows],
            ["radio_a", "radio_b"],
        )

    def test_PS05_unmapped_category(self):
        columns = dict(self.source.columns)
        del columns["device_profile"]

        source = replace(
            self.source,
            columns=columns,
            value_maps={
                "device_profile": {
                    "column": "PERFIL",
                    "values": {
                        "mesh_node": "radio_a",
                    },
                },
            },
        )

        with self.assertRaises(PolesSourceError) as ctx:
            self.compile(source)

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "unmapped_category",
        )

    def test_PS06_generated_identifiers(self):
        columns = dict(self.source.columns)
        del columns["pole_id"]

        source = replace(
            self.source,
            columns=columns,
            generated={
                "pole_id": {
                    "strategy": "sequence",
                    "prefix": "P",
                    "start": 1,
                    "width": 4,
                },
            },
        )

        rows = self.compile(source)

        self.assertEqual(
            [r["pole_id"] for r in rows],
            ["P0001", "P0002"],
        )

    def test_PS07_projected_coordinates(self):
        transformer = Transformer.from_crs(
            "EPSG:4326",
            "EPSG:31982",
            always_xy=True,
        )

        x, y = transformer.transform(-49.2, -25.4)

        self.write(
            "utm.csv",
            f"COD,X,Y\nP001,{x},{y}\n",
        )

        source = PolesSourceConfig(
            file="utm.csv",
            encoding="utf-8",
            delimiter=",",
            columns={
                "pole_id": "COD",
                "x": "X",
                "y": "Y",
            },
            constants={
                "device_profile": "mesh_node",
                "mount_height_m": 7.0,
            },
            source_crs="EPSG:31982",
        )

        row = self.compile(source)[0]

        self.assertAlmostEqual(row["lat"], -25.4, places=7)
        self.assertAlmostEqual(row["lon"], -49.2, places=7)
        self.assertNotIn("x", row)
        self.assertNotIn("y", row)

    def test_PS08_projected_without_crs(self):
        source = replace(
            self.source,
            columns={
                "pole_id": "COD",
                "x": "LAT",
                "y": "LON",
            },
        )

        with self.assertRaises(PolesSourceError):
            self.compile(source)

    def test_PS09_decimal_comma(self):
        self.write(
            "decimal.csv",
            "COD;LAT;LON;PERFIL;ALTURA\n"
            "P001;-25,4;-49,2;mesh_node;7,5\n",
        )

        source = replace(
            self.source,
            file="decimal.csv",
            delimiter=";",
            decimal_separator=",",
        )

        row = self.compile(source)[0]

        self.assertEqual(row["lat"], -25.4)
        self.assertEqual(row["mount_height_m"], 7.5)

    def test_PS10_concat(self):
        self.write(
            "outros.csv",
            "COD,LAT,LON,PERFIL,ALTURA\n"
            "0003,-25.6,-49.4,mesh_node,9\n",
        )

        rows = self.compile(
            self.source,
            replace(self.source, file="outros.csv"),
        )

        self.assertEqual(
            [r["pole_id"] for r in rows],
            ["0001", "0002", "0003"],
        )

    def test_PS11_concat_duplicate(self):
        self.write(
            "outros.csv",
            "COD,LAT,LON,PERFIL,ALTURA\n"
            "0001,-25.6,-49.4,mesh_node,9\n",
        )

        with self.assertRaises(PolesSourceError) as ctx:
            self.compile(
                self.source,
                replace(self.source, file="outros.csv"),
            )

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "duplicate_pole_id",
        )
        self.assertEqual(
            ctx.exception.diagnostic["field"],
            "pole_id",
        )

    def complementary_sources(self):
        self.write(
            "coords.csv",
            "COD,LAT,LON\n"
            "0001,-25.4,-49.2\n"
            "0002,-25.5,-49.3\n",
        )

        self.write(
            "equip.csv",
            "COD,PERFIL,ALTURA\n"
            "0002,mesh_high_gain,10\n"
            "0001,mesh_node,7\n",
        )

        coords = replace(
            self.source,
            file="coords.csv",
            columns={
                "pole_id": "COD",
                "lat": "LAT",
                "lon": "LON",
            },
        )

        equip = replace(
            self.source,
            file="equip.csv",
            columns={
                "pole_id": "COD",
                "device_profile": "PERFIL",
                "mount_height_m": "ALTURA",
            },
        )

        return coords, equip

    def test_PS12_join_complementary_sources(self):
        rows = self.compile(
            *self.complementary_sources(),
            mode="join_by_pole_id",
        )

        self.assertEqual(
            rows,
            self.compile(self.source),
        )

    def test_PS13_join_incompatible_ids(self):
        coords, equip = self.complementary_sources()

        self.write(
            "equip.csv",
            "COD,PERFIL,ALTURA\n"
            "0001,mesh_node,7\n",
        )

        with self.assertRaises(PolesSourceError) as ctx:
            self.compile(
                coords,
                equip,
                mode="join_by_pole_id",
            )

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "incompatible_inventories",
        )

    def test_PS14_join_conflicting_values(self):
        self.write(
            "conflito.csv",
            "COD,LAT,LON,PERFIL,ALTURA\n"
            "0001,-25.9,-49.2,mesh_node,7\n"
            "0002,-25.5,-49.3,mesh_high_gain,10\n",
        )

        with self.assertRaises(PolesSourceError) as ctx:
            self.compile(
                self.source,
                replace(self.source, file="conflito.csv"),
                mode="join_by_pole_id",
            )

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "conflicting_field_values",
        )

    def test_PS15_forbidden_target_fields(self):
        for field in (
            "site_id", "connected", "candidate",
            "rank", "kind", "can_route",
        ):
            with self.subTest(field=field):
                columns = dict(self.source.columns)
                columns[field] = "COD"

                with self.assertRaises(PolesSourceError):
                    self.compile(
                        replace(
                            self.source,
                            columns=columns,
                        )
                    )

    def test_PS16_missing_source_column(self):
        columns = dict(self.source.columns)
        columns["pole_id"] = "INEXISTENTE"

        with self.assertRaises(PolesSourceError) as ctx:
            self.compile(
                replace(self.source, columns=columns)
            )

        self.assertEqual(
            ctx.exception.diagnostic["code"],
            "missing_source_columns",
        )

        self.assertIn(
            "pole_id",
            ctx.exception.diagnostic["affected_fields"],
        )

    def test_PS17_missing_required_output(self):
        columns = dict(self.source.columns)
        del columns["mount_height_m"]

        with self.assertRaises(PolesValidationError):
            self.compile(
                replace(self.source, columns=columns)
            )

    def test_PS18_path_traversal(self):
        for filename in (
            "../postes.csv",
            "/tmp/postes.csv",
        ):
            with self.subTest(filename=filename):
                with self.assertRaises(PolesSourceError):
                    self.compile(
                        replace(self.source, file=filename)
                    )

    def test_PS19_source_symlink(self):
        alias = self.data / "alias.csv"
        alias.symlink_to(self.data / "postes.csv")

        with self.assertRaises(PolesSourceError):
            self.compile(
                replace(self.source, file="alias.csv")
            )

    def test_PS20_duplicate_source(self):
        with self.assertRaises(PolesSourceError):
            self.compile(self.source, self.source)

    def test_PS21_cross_validation(self):
        with self.assertRaises(PolesValidationError):
            self.compile(
                self.source,
                node_ids={"0001"},
            )

        with self.assertRaises(PolesValidationError):
            self.compile(
                self.source,
                device_profiles={"mesh_node"},
            )

    def test_PS22_invalid_merge_mode(self):
        with self.assertRaises(PolesSourceError):
            self.compile(
                self.source,
                mode="join_by_site_id",
            )

    def test_PS23_empty_sources(self):
        with self.assertRaises(PolesSourceError):
            self.compile()

    def test_PS24_missing_source(self):
        with self.assertRaises(PolesSourceError):
            self.compile(
                replace(
                    self.source,
                    file="missing.csv",
                )
            )

    def test_PS25_incomplete_csv_row(self):
        self.write(
            "postes.csv",
            "COD,LAT,LON,PERFIL,ALTURA\n"
            "0001,-25.4,-49.2,mesh_node\n",
        )

        with self.assertRaises(PolesSourceError):
            self.compile(self.source)


if __name__ == "__main__":
    unittest.main()
