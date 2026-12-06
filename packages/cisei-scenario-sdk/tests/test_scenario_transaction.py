"""Tests for recoverable scenario publication."""

import hashlib
import shutil
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk import scenario_transaction as tx

from cisei_scenario_sdk.nodes_transaction import _locked

from cisei_scenario_sdk.nodes_coordinates import (
    persist_coordinates,
)


CRS = "EPSG:31982"

INVENTORY = (
    "site_id,device_profile,kind,lat,lon,x,y,"
    "mount_height_m,connected,can_route,rank\n"
    "0001,lorawan_meter,leaf,-28.70,-49.50,,,"
    "7.0,FALSE,FALSE,inf\n"
    "0002,lorawan_meter,leaf,-28.72,-49.52,,,"
    "8.0,FALSE,FALSE,inf\n"
    "0003,lorawan_meter,leaf,-28.74,-49.54,,,"
    "4.0,FALSE,FALSE,inf\n"
    "0004,lorawan_meter,leaf,-28.76,-49.56,,,"
    "5.0,FALSE,FALSE,inf\n"
)

SCENARIO = """
[scenario]
working_crs = "EPSG:31982"

[instances]
source = "nodes.csv"
format = "csv"
profile_column = "device_profile"

[devices.lorawan_meter]
interfaces = ["lorawan_client"]
"""


def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


class ScenarioTransactionTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.nodes = self.root / "nodes.csv"
        self.scenario = self.root / "scenario.toml"

        self.nodes.write_text(
            INVENTORY,
            encoding="utf-8",
        )

        self.original = self.nodes.read_bytes()

        self.data = self.root / "data"
        self.data.mkdir()

        self.source = self.data / "cadastro.csv"
        self.source.write_bytes(b"original source")

        self.config = self.root / "nodes_config.toml"
        self.config.write_bytes(b"# original config\n")

        self.journal = self.root / tx.TRANSACTION

        self.stage = Path(
            tempfile.mkdtemp(
                prefix=".scenario_staging.",
                dir=self.root,
            )
        )

        self.staged_nodes = self.stage / "nodes.csv"
        self.staged_scenario = self.stage / "scenario.toml"

        shutil.copy2(
            self.nodes,
            self.staged_nodes,
        )

        persist_coordinates(
            self.staged_nodes,
            CRS,
            expected_sha256=digest(self.nodes),
        )

        self.staged_scenario.write_text(
            SCENARIO,
            encoding="utf-8",
        )

        self.before = {
            "nodes.csv": digest(self.nodes),
            "scenario.toml": None,
        }

        self.after = {
            "nodes.csv": digest(self.staged_nodes),
            "scenario.toml": digest(self.staged_scenario),
        }

    def commit(self, *, overwrite=False):
        with _locked(self.root):
            return tx.commit_locked(
                self.root,
                self.stage,
                expected_before=self.before,
                expected_after=self.after,
                overwrite=overwrite,
            )

    def recover(self):
        return tx.recover_scenario_transaction(
            self.root
        )

    def assert_published(self):
        self.assertEqual(
            digest(self.nodes),
            self.after["nodes.csv"],
        )

        self.assertEqual(
            digest(self.scenario),
            self.after["scenario.toml"],
        )

        self.assertFalse(self.journal.exists())

        self.assertFalse(self.stage.exists())

    def assert_sources_preserved(self):
        self.assertEqual(
            self.source.read_bytes(),
            b"original source",
        )

        self.assertEqual(
            self.config.read_bytes(),
            b"# original config\n",
        )

    def interrupt_publication(self, filename):
        original_publish = tx._publish

        def interrupted(
            source,
            destination,
            before,
            after,
        ):
            if destination.name == filename:
                raise OSError(
                    "Simulated interruption"
                )

            return original_publish(
                source,
                destination,
                before,
                after,
            )

        with patch.object(
            tx,
            "_publish",
            side_effect=interrupted,
        ):
            with self.assertRaisesRegex(
                OSError,
                "Simulated interruption",
            ):
                self.commit()

        self.assertTrue(self.journal.is_dir())

    def test_ST01_successful_publication(self):
        result = self.commit()

        self.assertTrue(result["approved"])

        self.assertEqual(
            result["before"],
            self.before,
        )

        self.assertEqual(
            result["after"],
            self.after,
        )

        self.assert_published()
        self.assert_sources_preserved()

    def test_ST02_interruption_before_csv(self):
        self.interrupt_publication("nodes.csv")

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.scenario.exists())

        self.assertTrue(self.recover())

        self.assert_published()
        self.assert_sources_preserved()

    def test_ST03_interruption_between_csv_and_toml(self):
        self.interrupt_publication("scenario.toml")

        self.assertEqual(
            digest(self.nodes),
            self.after["nodes.csv"],
        )

        self.assertFalse(self.scenario.exists())

        self.assertTrue(self.journal.exists())

        self.assertTrue(self.recover())

        self.assert_published()
        self.assert_sources_preserved()

    def test_ST04_recovery_is_idempotent(self):
        self.interrupt_publication("scenario.toml")

        self.assertTrue(self.recover())

        nodes_stat = self.nodes.stat()
        scenario_stat = self.scenario.stat()

        self.assertFalse(self.recover())

        self.assertEqual(
            self.nodes.stat().st_mtime_ns,
            nodes_stat.st_mtime_ns,
        )

        self.assertEqual(
            self.scenario.stat().st_mtime_ns,
            scenario_stat.st_mtime_ns,
        )

        self.assert_published()

    def test_ST05_external_inventory_change(self):
        self.nodes.write_bytes(
            self.original + b"\n"
        )

        changed = self.nodes.read_bytes()

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.commit()

        self.assertEqual(
            self.nodes.read_bytes(),
            changed,
        )

        self.assertFalse(self.scenario.exists())
        self.assertFalse(self.journal.exists())

    def test_ST06_staged_inventory_change(self):
        self.staged_nodes.write_bytes(
            self.staged_nodes.read_bytes() + b"\n"
        )

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.commit()

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.scenario.exists())
        self.assertFalse(self.journal.exists())

    def test_ST07_overwrite_requires_authorization(self):
        self.scenario.write_bytes(
            b"# existing scenario\n"
        )

        self.before["scenario.toml"] = digest(
            self.scenario
        )

        with self.assertRaises(FileExistsError):
            self.commit()

        self.assertEqual(
            self.scenario.read_bytes(),
            b"# existing scenario\n",
        )

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.journal.exists())

    def test_ST08_authorized_overwrite(self):
        self.scenario.write_bytes(
            b"# existing scenario\n"
        )

        self.before["scenario.toml"] = digest(
            self.scenario
        )

        self.commit(overwrite=True)

        self.assert_published()
        self.assert_sources_preserved()

    def test_ST09_corrupted_manifest_blocks_recovery(self):
        self.interrupt_publication("scenario.toml")

        manifest = self.journal / "manifest.json"

        manifest.write_bytes(b"{invalid json")

        before = self.nodes.read_bytes()

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.recover()

        self.assertTrue(self.journal.exists())

        self.assertEqual(
            self.nodes.read_bytes(),
            before,
        )

        self.assertFalse(self.scenario.exists())

    def test_ST10_corrupted_staged_file_blocks_recovery(self):
        self.interrupt_publication("nodes.csv")

        staged = self.journal / "scenario.toml"

        staged.write_bytes(
            b"# corrupted staged scenario\n"
        )

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.recover()

        self.assertTrue(self.journal.exists())

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.scenario.exists())

    def test_ST11_external_scenario_blocks_recovery(self):
        self.interrupt_publication("scenario.toml")

        self.scenario.write_bytes(
            b"# external scenario\n"
        )

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.recover()

        self.assertEqual(
            self.scenario.read_bytes(),
            b"# external scenario\n",
        )

        self.assertTrue(self.journal.exists())

    def test_ST12_unresolved_inventory_rejected(self):
        self.staged_nodes.write_bytes(
            self.original
        )

        self.after["nodes.csv"] = digest(
            self.staged_nodes
        )

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.commit()

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.journal.exists())
        self.assertFalse(self.scenario.exists())

    def test_ST13_undefined_profile_rejected(self):
        self.staged_scenario.write_text(
            SCENARIO.replace(
                "[devices.lorawan_meter]",
                "[devices.other_profile]",
            ),
            encoding="utf-8",
        )

        self.after["scenario.toml"] = digest(
            self.staged_scenario
        )

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.commit()

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.journal.exists())

    def test_ST14_pending_mapping_blocks_publication(self):
        pending = self.root / tx.NODES_TRANSACTION
        pending.mkdir()

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.commit()

        self.assertTrue(pending.exists())

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(self.scenario.exists())

    def test_ST15_interruption_after_both_publications(self):
        original_rename = tx.os.rename

        def interrupted(source, destination):
            if Path(source) == self.journal:
                raise OSError(
                    "Simulated journal retirement failure"
                )

            return original_rename(
                source,
                destination,
            )

        with patch.object(
            tx.os,
            "rename",
            side_effect=interrupted,
        ):
            with self.assertRaisesRegex(
                OSError,
                "Simulated journal retirement failure",
            ):
                self.commit()

        self.assertTrue(self.journal.exists())

        self.assertEqual(
            digest(self.nodes),
            self.after["nodes.csv"],
        )

        self.assertEqual(
            digest(self.scenario),
            self.after["scenario.toml"],
        )

        nodes_stat = self.nodes.stat()
        scenario_stat = self.scenario.stat()

        self.assertTrue(self.recover())

        self.assertEqual(
            self.nodes.stat().st_ino,
            nodes_stat.st_ino,
        )

        self.assertEqual(
            self.scenario.stat().st_ino,
            scenario_stat.st_ino,
        )

        self.assert_published()


if __name__ == "__main__":
    unittest.main()
