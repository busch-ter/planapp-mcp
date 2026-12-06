import csv
import tempfile
import unittest

from pathlib import Path

from cisei_scenario_sdk.notebook_app.offline_validation import (
    validate_project,
)


class OfflineCoordinatesTests(unittest.TestCase):

    COLUMNS = [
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
    ]

    def coordinate_errors(
        self,
        x="",
        y="",
        lat="-28.7",
        lon="-49.5",
        height="7.0",
    ):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)

            nodes = project / "nodes.csv"

            with nodes.open(
                "w", encoding="utf-8", newline=""
            ) as handle:
                writer = csv.writer(handle)

                writer.writerow(self.COLUMNS)

                writer.writerow([
                    "0001",
                    "lorawan_meter",
                    "leaf",
                    lat,
                    lon,
                    x,
                    y,
                    height,
                    "FALSE",
                    "FALSE",
                    "inf",
                ])

            original = nodes.read_bytes()

            report = validate_project(
                project,
                toml_text="[scenario]\n"
                          'working_crs = "EPSG:31982"\n',
            )

            self.assertEqual(
                nodes.read_bytes(),
                original,
            )

            self.assertEqual(
                report["engine_validation"],
                "not_run",
            )

            self.assertFalse(
                report["planning_authorized"]
            )

            return [
                error
                for error in report["errors"]
                if error.startswith("nodes.csv linha")
            ]

    def test_OC01_both_empty(self):
        self.assertEqual(
            self.coordinate_errors("", ""),
            [],
        )

    def test_OC02_both_finite(self):
        self.assertEqual(
            self.coordinate_errors("650000", "6820000"),
            [],
        )

    def test_OC03_missing_y(self):
        self.assertTrue(
            self.coordinate_errors("650000", "")
        )

    def test_OC04_missing_x(self):
        self.assertTrue(
            self.coordinate_errors("", "6820000")
        )

    def test_OC05_nan(self):
        self.assertTrue(
            self.coordinate_errors("nan", "6820000")
        )

    def test_OC06_infinity(self):
        self.assertTrue(
            self.coordinate_errors("650000", "inf")
        )

    def test_OC07_invalid_text(self):
        self.assertTrue(
            self.coordinate_errors("abc", "6820000")
        )

    def test_OC08_invalid_latitude(self):
        self.assertTrue(
            self.coordinate_errors(lat="91")
        )

    def test_OC09_invalid_longitude(self):
        self.assertTrue(
            self.coordinate_errors(lon="-181")
        )

    def test_OC10_negative_height(self):
        self.assertTrue(
            self.coordinate_errors(height="-1")
        )

    def test_OC11_whitespace(self):
        self.assertEqual(
            self.coordinate_errors("  ", "  "),
            [],
        )

    def test_OC12_both_nonfinite(self):
        self.assertTrue(
            self.coordinate_errors("nan", "nan")
        )


if __name__ == "__main__":
    unittest.main()
