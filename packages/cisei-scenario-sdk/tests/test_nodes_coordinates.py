"""Tests for deterministic inventory coordinate resolution."""

import copy
import math
import unittest

from pyproj import Transformer

from cisei_scenario_sdk.nodes_coordinates import (
    NodesCoordinatesError,
    resolve_coordinates,
)


CRS = "EPSG:31982"

COLUMNS = (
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
)


def record(**changes):
    row = {
        "site_id": "0001",
        "device_profile": "lorawan_meter",
        "kind": "leaf",
        "lat": "-28.70",
        "lon": "-49.50",
        "x": "",
        "y": "",
        "mount_height_m": "7.0",
        "connected": "FALSE",
        "can_route": "FALSE",
        "rank": "inf",
    }

    row.update(changes)
    return row


class NodesCoordinatesTests(unittest.TestCase):

    def test_01_missing_projected_coordinates(self):
        row = record()
        result = resolve_coordinates([row], CRS)[0]

        transformer = Transformer.from_crs(
            "EPSG:4326",
            CRS,
            always_xy=True,
        )

        x, y = transformer.transform(-49.50, -28.70)

        self.assertAlmostEqual(float(result["x"]), x, places=6)
        self.assertAlmostEqual(float(result["y"]), y, places=6)

    def test_02_preserve_original_record(self):
        row = record()
        original = copy.deepcopy(row)

        result = resolve_coordinates([row], CRS)[0]

        self.assertEqual(row, original)
        self.assertIsNot(row, result)

    def test_03_preserve_columns_and_other_fields(self):
        row = record()
        result = resolve_coordinates([row], CRS)[0]

        self.assertEqual(tuple(result), COLUMNS)

        for field in COLUMNS:
            if field not in ("x", "y"):
                self.assertEqual(result[field], row[field])

        self.assertEqual(result["site_id"], "0001")
        self.assertEqual(result["rank"], "inf")

    def test_04_preserve_consistent_projected_coordinates(self):
        row = resolve_coordinates([record()], CRS)[0]

        row["x"] = f'{float(row["x"]):.2f}'
        row["y"] = f'{float(row["y"]):.2f}'

        result = resolve_coordinates([row], CRS)[0]

        self.assertEqual(result, row)

    def test_05_reject_inconsistent_coordinates(self):
        row = resolve_coordinates([record()], CRS)[0]
        row["x"] = str(float(row["x"]) + 100)

        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates([row], CRS)

    def test_06_reject_partial_coordinates(self):
        for changes in (
            {"x": "500000"},
            {"y": "6800000"},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(NodesCoordinatesError):
                    resolve_coordinates([record(**changes)], CRS)

    def test_07_reject_missing_crs(self):
        for crs in ("", " ", None):
            with self.subTest(crs=crs):
                with self.assertRaises(NodesCoordinatesError):
                    resolve_coordinates([record()], crs)

    def test_08_reject_invalid_crs(self):
        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates([record()], "INVALID_CRS")

    def test_09_reject_geographic_crs(self):
        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates([record()], "EPSG:4326")

    def test_10_reject_non_metric_crs(self):
        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates([record()], "EPSG:2263")

    def test_11_reject_invalid_geographic_coordinates(self):
        cases = (
            {"lat": "91"},
            {"lat": "-91"},
            {"lon": "181"},
            {"lon": "-181"},
            {"lat": "nan"},
            {"lon": "inf"},
            {"lat": ""},
            {"lon": None},
            {"lat": True},
        )

        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(NodesCoordinatesError):
                    resolve_coordinates([record(**changes)], CRS)

    def test_12_reject_nonfinite_projected_coordinates(self):
        cases = (
            {"x": "nan", "y": "6800000"},
            {"x": "500000", "y": "inf"},
            {"x": "-inf", "y": "6800000"},
        )

        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(NodesCoordinatesError):
                    resolve_coordinates([record(**changes)], CRS)

    def test_13_reject_invalid_tolerance(self):
        for tolerance in (-1, math.inf, math.nan, True):
            with self.subTest(tolerance=tolerance):
                with self.assertRaises(NodesCoordinatesError):
                    resolve_coordinates(
                        [record()],
                        CRS,
                        tolerance_m=tolerance,
                    )

    def test_14_tolerance_per_axis(self):
        row = resolve_coordinates([record()], CRS)[0]

        row["x"] = str(float(row["x"]) + 0.5)
        row["y"] = str(float(row["y"]) - 0.5)

        result = resolve_coordinates(
            [row],
            CRS,
            tolerance_m=1.0,
        )[0]

        self.assertEqual(result, row)

        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates(
                [row],
                CRS,
                tolerance_m=0.1,
            )

    def test_15_reject_missing_coordinate_column(self):
        row = record()
        del row["x"]

        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates([row], CRS)

    def test_16_hd_energia_inventory(self):
        rows = [
            record(
                site_id="0001",
                lat="-28.70",
                lon="-49.50",
                mount_height_m="7.0",
            ),
            record(
                site_id="0002",
                lat="-28.72",
                lon="-49.52",
                mount_height_m="8.0",
            ),
            record(
                site_id="0003",
                lat="-28.74",
                lon="-49.54",
                mount_height_m="4.0",
            ),
            record(
                site_id="0004",
                lat="-28.76",
                lon="-49.56",
                mount_height_m="5.0",
            ),
        ]

        original = copy.deepcopy(rows)

        result = resolve_coordinates(rows, CRS)

        inverse = Transformer.from_crs(
            CRS,
            "EPSG:4326",
            always_xy=True,
        )

        self.assertEqual(len(result), 4)
        self.assertEqual(rows, original)

        for before, after in zip(rows, result):
            self.assertEqual(tuple(after), COLUMNS)

            for field in COLUMNS:
                if field not in ("x", "y"):
                    self.assertEqual(
                        before[field],
                        after[field],
                    )

            lon, lat = inverse.transform(
                float(after["x"]),
                float(after["y"]),
            )

            self.assertAlmostEqual(
                lat,
                float(before["lat"]),
                places=7,
            )

            self.assertAlmostEqual(
                lon,
                float(before["lon"]),
                places=7,
            )

    def test_17_failure_does_not_mutate_inventory(self):
        rows = [
            record(),
            record(site_id="0002", lat="999"),
        ]

        original = copy.deepcopy(rows)

        with self.assertRaises(NodesCoordinatesError):
            resolve_coordinates(rows, CRS)

        self.assertEqual(rows, original)

    def test_18_idempotent_resolution(self):
        first = resolve_coordinates([record()], CRS)
        second = resolve_coordinates(first, CRS)

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main(verbosity=2)
