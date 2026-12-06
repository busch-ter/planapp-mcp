"""Regression tests for coordinate persistence and provenance."""

import csv
import hashlib
import stat
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cisei_scenario_sdk.nodes_coordinates import (
    NodesCoordinatesError,
    persist_coordinates,
    resolve_coordinates,
)

from cisei_scenario_sdk.notebook_app.provenance import (
    register_coordinate_resolution,
)


CRS = "EPSG:31982"

HEADER = (
    "site_id,device_profile,kind,lat,lon,x,y,"
    "mount_height_m,connected,can_route,rank"
)

CONTENT = (
    HEADER + "\n"
    "0001,lorawan_meter,leaf,-28.7000,-49.5000,,,"
    "7.00,FALSE,FALSE,inf\n"
    "0002,lorawan_meter,leaf,-28.7200,-49.5200,,,"
    "8.00,FALSE,FALSE,inf\n"
    "0003,lorawan_meter,leaf,-28.7400,-49.5400,,,"
    "4.00,FALSE,FALSE,inf\n"
    "0004,lorawan_meter,leaf,-28.7600,-49.5600,,,"
    "5.00,FALSE,FALSE,inf\n"
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path):
    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        reader = csv.DictReader(handle)
        return list(reader)


class CoordinatePersistenceTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.path = self.root / "nodes.csv"

        self.path.write_text(
            CONTENT,
            encoding="utf-8",
        )

        self.original = self.path.read_bytes()
        self.before = digest(self.path)

    def persist(self, **kwargs):
        kwargs.setdefault(
            "expected_sha256",
            digest(self.path),
        )

        return persist_coordinates(
            self.path,
            CRS,
            **kwargs,
        )

    def assert_original(self):
        self.assertEqual(
            self.path.read_bytes(),
            self.original,
        )

    def assert_no_temporary(self):
        self.assertEqual(
            list(
                self.root.glob(
                    ".nodes_coordinates.*.tmp"
                )
            ),
            [],
        )

    def test_CP01_complete_inventory(self):
        result = self.persist()

        self.assertEqual(result["rows_checked"], 4)
        self.assertEqual(result["rows_updated"], 4)

        self.assertEqual(
            result["before_sha256"],
            self.before,
        )

        self.assertEqual(
            result["after_sha256"],
            digest(self.path),
        )

        self.assertNotEqual(
            result["before_sha256"],
            result["after_sha256"],
        )

        self.assertTrue(
            result["coordinates_persisted"]
        )

        rows = read_rows(self.path)

        self.assertEqual(len(rows), 4)

        for row in rows:
            self.assertTrue(row["x"])
            self.assertTrue(row["y"])

        self.assertEqual(
            resolve_coordinates(rows, CRS),
            rows,
        )

        self.assert_no_temporary()

    def test_CP02_preserve_other_fields(self):
        before = read_rows(self.path)

        self.persist()

        after = read_rows(self.path)

        self.assertEqual(len(before), len(after))

        for old, new in zip(before, after):
            self.assertEqual(
                tuple(old),
                tuple(new),
            )

            for field in old:
                if field not in ("x", "y"):
                    self.assertEqual(
                        old[field],
                        new[field],
                    )

        self.assertEqual(
            [row["site_id"] for row in after],
            ["0001", "0002", "0003", "0004"],
        )

        self.assertTrue(
            all(row["rank"] == "inf" for row in after)
        )

    def test_CP03_idempotent_no_rewrite(self):
        self.persist()

        before = self.path.read_bytes()
        metadata = self.path.stat()

        result = self.persist()

        self.assertEqual(result["rows_updated"], 0)

        self.assertEqual(
            result["before_sha256"],
            result["after_sha256"],
        )

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

        self.assertEqual(
            self.path.stat().st_ino,
            metadata.st_ino,
        )

        self.assertEqual(
            self.path.stat().st_mtime_ns,
            metadata.st_mtime_ns,
        )

    def test_CP04_stale_digest_rejected(self):
        with self.assertRaises(NodesCoordinatesError):
            self.persist(
                expected_sha256="0" * 64
            )

        self.assert_original()
        self.assert_no_temporary()

    def test_CP05_partial_coordinates_rejected(self):
        self.path.write_text(
            CONTENT.replace(
                "-49.5600,,,",
                "-49.5600,123,,",
            ),
            encoding="utf-8",
        )

        before = self.path.read_bytes()

        with self.assertRaises(NodesCoordinatesError):
            self.persist()

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

        self.assert_no_temporary()

    def test_CP06_inconsistent_coordinates_rejected(self):
        self.path.write_text(
            CONTENT.replace(
                "-49.5600,,,",
                "-49.5600,123,456,",
            ),
            encoding="utf-8",
        )

        before = self.path.read_bytes()

        with self.assertRaises(NodesCoordinatesError):
            self.persist()

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

        self.assert_no_temporary()

    def test_CP07_invalid_schema_rejected(self):
        self.path.write_text(
            CONTENT.replace(
                "mount_height_m",
                "height",
                1,
            ),
            encoding="utf-8",
        )

        before = self.path.read_bytes()

        with self.assertRaises(NodesCoordinatesError):
            self.persist()

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

    def test_CP08_duplicate_site_rejected(self):
        self.path.write_text(
            CONTENT.replace(
                "0004,",
                "0001,",
                1,
            ),
            encoding="utf-8",
        )

        before = self.path.read_bytes()

        with self.assertRaises(NodesCoordinatesError):
            self.persist()

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

    def test_CP09_symbolic_link_rejected(self):
        external = self.root / "external.csv"

        self.path.rename(external)
        self.path.symlink_to(external)

        with self.assertRaises(NodesCoordinatesError):
            self.persist()

        self.assertTrue(self.path.is_symlink())

        self.assertEqual(
            external.read_bytes(),
            self.original,
        )

    def test_CP10_permissions_preserved(self):
        self.path.chmod(0o640)

        self.persist()

        self.assertEqual(
            stat.S_IMODE(self.path.stat().st_mode),
            0o640,
        )

    def test_CP11_publication_failure_preserves_original(self):
        with patch(
            "os.replace",
            side_effect=OSError(
                "Simulated publication failure"
            ),
        ):
            with self.assertRaises(OSError):
                self.persist()

        self.assert_original()
        self.assert_no_temporary()

    def test_CP12_original_sources_preserved(self):
        data = self.root / "data"
        data.mkdir()

        source = data / "cadastro.csv"
        source.write_bytes(b"original source data")

        config = self.root / "nodes_config.toml"
        config.write_bytes(b"# original configuration\n")

        source_before = source.read_bytes()
        config_before = config.read_bytes()

        self.persist()

        self.assertEqual(
            source.read_bytes(),
            source_before,
        )

        self.assertEqual(
            config.read_bytes(),
            config_before,
        )

    def test_CP13_bom_and_crlf_preserved(self):
        self.path.write_bytes(
            b"\xef\xbb\xbf"
            + CONTENT.replace(
                "\n",
                "\r\n",
            ).encode("utf-8")
        )

        self.persist()

        payload = self.path.read_bytes()

        self.assertTrue(
            payload.startswith(b"\xef\xbb\xbf")
        )

        self.assertIn(b"\r\n", payload)

        self.assertNotIn(
            b"\n",
            payload.replace(b"\r\n", b""),
        )

    def test_CP14_noncanonical_filename_rejected(self):
        alternate = self.root / "nodes_original.csv"

        alternate.write_bytes(self.original)

        with self.assertRaises(NodesCoordinatesError):
            persist_coordinates(
                alternate,
                CRS,
                expected_sha256=digest(alternate),
            )

        self.assertEqual(
            alternate.read_bytes(),
            self.original,
        )

    def test_CP15_preserve_existing_coordinates(self):
        self.persist()

        rows = read_rows(self.path)

        first_x = rows[0]["x"]
        first_y = rows[0]["y"]

        rows[1]["x"] = ""
        rows[1]["y"] = ""

        with self.path.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=list(rows[0]),
            )

            writer.writeheader()
            writer.writerows(rows)

        result = self.persist()

        self.assertEqual(result["rows_updated"], 1)

        after = read_rows(self.path)

        self.assertEqual(after[0]["x"], first_x)
        self.assertEqual(after[0]["y"], first_y)

        self.assertEqual(
            resolve_coordinates(after, CRS),
            after,
        )


class CoordinateProvenanceTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.path = self.root / "nodes.csv"

        self.path.write_text(
            CONTENT,
            encoding="utf-8",
        )

        self.before = digest(self.path)

        self.state = SimpleNamespace(
            nodes_path=self.path,
            inventory_sha256=self.before,
            inventory_provenance={
                "inventory_origin":
                    "ai_assisted_compilation",
                "original_strategy":
                    "ai_approved_mapping",
                "original_selected_sources": [
                    "data/cadastro.csv",
                    "data/localizacao.csv",
                    "data/instalacoes.csv",
                ],
                "original_rows_written": 4,
            },
            preparation_report={
                "inventory_sha256": self.before,
                "report_matches_inventory": True,
                "strategy": "ai_approved_mapping",
                "rows_written": 4,
            },
        )

    def persist(self):
        return persist_coordinates(
            self.path,
            CRS,
            expected_sha256=digest(self.path),
        )

    def register(self):
        return register_coordinate_resolution(
            self.state,
            self.persist(),
        )

    def test_PR01_ai_origin_preserved(self):
        report = self.register()

        self.assertEqual(
            report["inventory_origin"],
            "ai_assisted_compilation",
        )

        self.assertEqual(
            report["original_strategy"],
            "ai_approved_mapping",
        )

        self.assertEqual(
            report["original_rows_written"],
            4,
        )

        self.assertEqual(
            len(report["original_selected_sources"]),
            3,
        )

        self.assertEqual(
            report["strategy"],
            "coordinate_resolution",
        )

        self.assertEqual(
            report["inventory_sha256"],
            digest(self.path),
        )

        self.assertTrue(
            report["report_matches_inventory"]
        )

    def test_PR02_deterministic_origin_preserved(self):
        self.state.inventory_provenance.update(
            inventory_origin="deterministic_compilation",
            original_strategy="copel",
        )

        report = self.register()

        self.assertEqual(
            report["inventory_origin"],
            "deterministic_compilation",
        )

        self.assertEqual(
            report["original_strategy"],
            "copel",
        )

    def test_PR03_unknown_origin_not_invented(self):
        self.state.inventory_provenance = None

        report = self.register()

        self.assertEqual(
            report["inventory_origin"],
            "unknown",
        )

        self.assertIsNone(
            report["original_strategy"]
        )

    def test_PR04_stale_origin_not_reused(self):
        self.state.inventory_sha256 = "0" * 64

        report = self.register()

        self.assertEqual(
            report["inventory_origin"],
            "unknown",
        )

        self.assertEqual(
            report["original_selected_sources"],
            [],
        )

    def test_PR05_invalid_posterior_digest_rejected(self):
        result = self.persist()

        result["after_sha256"] = "0" * 64

        with self.assertRaises(ValueError):
            register_coordinate_resolution(
                self.state,
                result,
            )

        self.assertEqual(
            self.state.inventory_sha256,
            self.before,
        )

    def test_PR06_unpersisted_resolution_rejected(self):
        result = self.persist()

        result["coordinates_persisted"] = False

        with self.assertRaises(ValueError):
            register_coordinate_resolution(
                self.state,
                result,
            )

    def test_PR07_noop_preserves_last_transformation(self):
        first = self.register()

        transformation = dict(
            first["coordinate_resolution"]
        )

        second = self.register()

        self.assertEqual(
            second["strategy"],
            "validated_existing",
        )

        self.assertEqual(
            second["rows_written"],
            0,
        )

        self.assertEqual(
            second["coordinate_resolution"],
            transformation,
        )

    def test_PR08_invalid_counts_rejected(self):
        result = self.persist()

        result["rows_updated"] = 5

        with self.assertRaises(ValueError):
            register_coordinate_resolution(
                self.state,
                result,
            )

    def test_PR09_stale_preparation_report_discarded(self):
        self.state.preparation_report.update(
            inventory_sha256="0" * 64,
            stale_marker="must not survive",
        )

        report = self.register()

        self.assertNotIn(
            "stale_marker",
            report,
        )

        self.assertEqual(
            report["inventory_origin"],
            "ai_assisted_compilation",
        )

    def test_PR10_external_change_after_persistence(self):
        result = self.persist()

        with self.path.open("ab") as handle:
            handle.write(b"\n")

        with self.assertRaises(ValueError):
            register_coordinate_resolution(
                self.state,
                result,
            )

        self.assertEqual(
            self.state.inventory_sha256,
            self.before,
        )


if __name__ == "__main__":
    unittest.main()
