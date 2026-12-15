"""Tests for deterministic candidate infrastructure validation."""

import csv
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cisei_scenario_sdk.poles_compiler import (
    POLES_COLUMNS,
    FORBIDDEN_COLUMNS,
    PolesCompiler,
    PolesValidationError,
)


def pole(pole_id="P001", **changes):
    record = {
        "pole_id": pole_id,
        "device_profile": "mesh_node",
        "lat": -25.425356577135183,
        "lon": -49.29212222420152,
        "mount_height_m": 7.0,
    }
    record.update(changes)
    return record


class TestPolesCompiler(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "poles.csv"

    def write_csv(self, records, header=POLES_COLUMNS):
        with self.path.open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.DictWriter(
                stream, fieldnames=header
            )
            writer.writeheader()
            writer.writerows(records)

    def test_PC01_valid_records(self):
        records = [pole(), pole("P002")]

        result = PolesCompiler.validate_records(records)

        self.assertEqual(result, records)
        self.assertEqual(len(result), 2)

    def test_PC02_preserve_original_records(self):
        records = [pole(" P001 ", lat="-25.4")]
        original = deepcopy(records)

        result = PolesCompiler.validate_records(records)

        self.assertEqual(records, original)
        self.assertEqual(result[0]["pole_id"], "P001")
        self.assertEqual(result[0]["lat"], -25.4)

    def test_PC03_empty_inventory(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records([])

    def test_PC04_duplicate_ids(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records([
                pole("P001"),
                pole("P001"),
            ])

    def test_PC05_normalized_duplicate_ids(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records([
                pole("P001"),
                pole(" P001 "),
            ])

    def test_PC06_preserve_identifier_semantics(self):
        ids = ["001", "1", "P001", "p001"]

        result = PolesCompiler.validate_records(
            [pole(value) for value in ids]
        )

        self.assertEqual(
            [row["pole_id"] for row in result],
            ids,
        )

    def test_PC07_invalid_identifiers(self):
        for value in (
            "", " ", None, True, 123,
            "P\x00ABC", "P\nABC",
        ):
            with self.subTest(value=value):
                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_records([
                        pole(value)
                    ])

    def test_PC08_collision_with_network_nodes(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records(
                [pole()],
                node_ids=["P001"],
            )

    def test_PC09_normalized_node_collision(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records(
                [pole(" P001 ")],
                node_ids=["P001"],
            )

    def test_PC10_known_device_profiles(self):
        result = PolesCompiler.validate_records(
            [
                pole(),
                pole("P002", device_profile="wisun_node"),
            ],
            device_profiles={"mesh_node", "wisun_node"},
        )

        self.assertEqual(len(result), 2)

    def test_PC11_unknown_device_profile(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records(
                [pole()],
                device_profiles={"other_profile"},
            )

    def test_PC12_invalid_device_profile(self):
        for value in ("", " ", None, 123):
            with self.subTest(value=value):
                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_records([
                        pole(device_profile=value)
                    ])

    def test_PC13_forbidden_columns(self):
        for field in FORBIDDEN_COLUMNS:
            with self.subTest(field=field):
                record = pole()
                record[field] = None

                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_records([record])

    def test_PC14_missing_columns(self):
        for field in POLES_COLUMNS:
            with self.subTest(field=field):
                record = pole()
                del record[field]

                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_records([record])

    def test_PC15_unknown_columns(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records([
                pole(unknown_field="value")
            ])

    def test_PC16_coordinate_limits(self):
        for lat, lon in (
            (-90, -180),
            (90, 180),
            (0, 0),
        ):
            with self.subTest(lat=lat, lon=lon):
                result = PolesCompiler.validate_records([
                    pole(lat=lat, lon=lon)
                ])
                self.assertEqual(len(result), 1)

    def test_PC17_invalid_coordinates(self):
        cases = (
            ("lat", -90.01),
            ("lat", 90.01),
            ("lon", -180.01),
            ("lon", 180.01),
        )

        for field, value in cases:
            with self.subTest(field=field, value=value):
                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_records([
                        pole(**{field: value})
                    ])

    def test_PC18_nonfinite_numbers(self):
        for field in ("lat", "lon", "mount_height_m"):
            for value in (
                float("nan"),
                float("inf"),
                float("-inf"),
                "nan",
                "inf",
            ):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(PolesValidationError):
                        PolesCompiler.validate_records([
                            pole(**{field: value})
                        ])

    def test_PC19_invalid_numeric_values(self):
        for field in ("lat", "lon", "mount_height_m"):
            for value in (True, False, None, "", "invalid"):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(PolesValidationError):
                        PolesCompiler.validate_records([
                            pole(**{field: value})
                        ])

    def test_PC20_height_limits(self):
        for height in (0, 7, 100):
            result = PolesCompiler.validate_records([
                pole(mount_height_m=height)
            ])
            self.assertEqual(
                result[0]["mount_height_m"], height
            )

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_records([
                pole(mount_height_m=-1)
            ])

    def test_PC21_valid_csv(self):
        self.write_csv([pole("0001"), pole("0002")])

        original = self.path.read_bytes()

        result = PolesCompiler.validate_csv(self.path)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["pole_id"], "0001")
        self.assertEqual(self.path.read_bytes(), original)

    def test_PC22_invalid_csv_schema(self):
        self.write_csv(
            [pole()],
            header=tuple(reversed(POLES_COLUMNS)),
        )

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(self.path)

    def test_PC23_duplicate_csv_headers(self):
        self.path.write_text(
            "pole_id,pole_id,lat,lon,mount_height_m\n"
            "P001,P002,-25,-49,7\n",
            encoding="utf-8",
        )

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(self.path)

    def test_PC24_malformed_csv_rows(self):
        header = ",".join(POLES_COLUMNS)

        for row in (
            "P001,mesh_node,-25,-49",
            "P001,mesh_node,-25,-49,7,extra",
        ):
            with self.subTest(row=row):
                self.path.write_text(
                    header + "\n" + row + "\n",
                    encoding="utf-8",
                )

                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_csv(self.path)

    def test_PC25_empty_csv(self):
        self.write_csv([])

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(self.path)

    def test_PC26_missing_csv(self):
        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(self.path)

    def test_PC27_reject_symbolic_link(self):
        self.write_csv([pole()])

        alias = self.root / "alias.csv"
        alias.symlink_to(self.path)

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(alias)

    def test_PC28_csv_cross_validation(self):
        self.write_csv([pole()])

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(
                self.path,
                node_ids=["P001"],
            )

        with self.assertRaises(PolesValidationError):
            PolesCompiler.validate_csv(
                self.path,
                device_profiles={"unknown_profile"},
            )

    def test_PC29_csv_bom_and_crlf(self):
        content = (
            ",".join(POLES_COLUMNS)
            + "\r\n"
            + "P001,mesh_node,-25,-49,7\r\n"
        )

        self.path.write_bytes(
            content.encode("utf-8-sig")
        )

        original = self.path.read_bytes()

        result = PolesCompiler.validate_csv(self.path)

        self.assertEqual(len(result), 1)
        self.assertEqual(self.path.read_bytes(), original)

    def test_PC30_forbidden_csv_columns(self):
        for field in FORBIDDEN_COLUMNS:
            with self.subTest(field=field):
                record = pole()
                record[field] = ""

                self.write_csv(
                    [record],
                    header=POLES_COLUMNS + (field,),
                )

                with self.assertRaises(PolesValidationError):
                    PolesCompiler.validate_csv(self.path)


if __name__ == "__main__":
    unittest.main()
