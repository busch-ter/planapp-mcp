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


def sample_node(site_id="SITE_001", **changes):
    row = {
        "site_id": site_id,
        "device_profile": "lorawan_meter",
        "kind": "leaf",
        "lat": "-28.7000",
        "lon": "-49.5000",
        "x": "",
        "y": "",
        "mount_height_m": "7.0",
        "connected": "false",
        "can_route": "false",
        "rank": "inf",
    }

    row.update(changes)
    return row


def write_csv(path, rows, columns=None):
    columns = COLUMNS if columns is None else columns

    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=columns,
            extrasaction="ignore",
        )

        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


class NodesCompilerBaselineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)
        self.data = self.project / "data"
        self.data.mkdir()

        self.output = self.project / "nodes.csv"
        self.compiler = NodesCompiler(self.project)

    def test_NC01_reuse_existing_nodes(self):
        write_csv(self.output, [sample_node()])

        before = sha256(self.output)

        self.compiler.prepare_output()

        self.assertTrue(self.output.is_file())
        self.assertEqual(sha256(self.output), before)

    def test_NC02_compile_single_canonical_source(self):
        source = self.data / "source.csv"

        write_csv(
            source,
            [
                sample_node("SITE_001"),
                sample_node("SITE_002"),
            ],
        )

        self.compiler.prepare_output()

        self.assertTrue(self.output.is_file())

        rows = read_csv(self.output)

        self.assertEqual(len(rows), 2)

        self.assertEqual(
            {row["site_id"] for row in rows},
            {"SITE_001", "SITE_002"},
        )

    def test_NC03_compile_complementary_sources(self):
        rows = [
            sample_node("SITE_001"),
            sample_node("SITE_002"),
        ]

        write_csv(
            self.data / "coordinates.csv",
            rows,
            ["site_id", "lat", "lon"],
        )

        write_csv(
            self.data / "equipment.csv",
            rows,
            [
                "site_id",
                "device_profile",
                "kind",
                "mount_height_m",
                "connected",
                "can_route",
                "rank",
            ],
        )

        self.compiler.prepare_output()

        result = read_csv(self.output)

        self.assertEqual(len(result), 2)

        self.assertEqual(
            {row["site_id"] for row in result},
            {"SITE_001", "SITE_002"},
        )

        for row in result:
            self.assertAlmostEqual(
                float(row["lat"]), -28.7
            )
            self.assertAlmostEqual(
                float(row["lon"]), -49.5
            )

    def test_NC05_reject_duplicate_site_ids(self):
        write_csv(
            self.output,
            [
                sample_node("DUPLICATE"),
                sample_node("DUPLICATE"),
            ],
        )

        with self.assertRaises(NodesValidationError):
            self.compiler.read_csv(self.output)

    def test_NC06_reject_invalid_coordinates(self):
        cases = [
            {"lat": "91"},
            {"lat": "-91"},
            {"lon": "181"},
            {"lon": "-181"},
            {"lat": "inf"},
            {"lon": "nan"},
        ]

        for changes in cases:
            with self.subTest(changes=changes):
                write_csv(
                    self.output,
                    [sample_node(**changes)],
                )

                with self.assertRaises(
                    NodesValidationError
                ):
                    self.compiler.read_csv(self.output)

    def test_NC07_reject_missing_required_field(self):
        write_csv(
            self.output,
            [sample_node(device_profile="")],
        )

        with self.assertRaises(NodesValidationError):
            self.compiler.read_csv(self.output)

    def test_NC08_preserve_infinite_rank(self):
        write_csv(
            self.data / "source.csv",
            [sample_node(rank="inf")],
        )

        self.compiler.prepare_output()

        rows = read_csv(self.output)

        self.assertEqual(len(rows), 1)

        rank = float(rows[0]["rank"])

        self.assertTrue(math.isinf(rank))
        self.assertGreater(rank, 0)

    def test_NC09_protect_existing_output(self):
        write_csv(
            self.output,
            [sample_node("ORIGINAL")],
        )

        write_csv(
            self.data / "new_source.csv",
            [sample_node("NEW_SITE")],
        )

        before = sha256(self.output)

        self.compiler.prepare_output()

        self.assertEqual(sha256(self.output), before)

        self.assertEqual(
            read_csv(self.output)[0]["site_id"],
            "ORIGINAL",
        )

    def test_NC10_preserve_original_sources(self):
        source = self.data / "original.csv"

        write_csv(source, [sample_node()])

        before = sha256(source)

        self.compiler.prepare_output()

        self.assertTrue(source.is_file())
        self.assertEqual(sha256(source), before)

    def test_NC11_conflicting_sources(self):
        write_csv(
            self.data / "source_a.csv",
            [sample_node(lat="-28.7")],
        )

        write_csv(
            self.data / "source_b.csv",
            [sample_node(lat="-29.7")],
        )

        with self.assertRaises(NodesValidationError):
            self.compiler.prepare_output()

        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
