"""Recoverable mesh scenario publication tests."""

import csv
import json
import shutil
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk import scenario_transaction as tx

from cisei_scenario_sdk.nodes_transaction import (
    _digest,
    _locked,
)

from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from cisei_scenario_sdk.nodes_coordinates import resolve_coordinates


SCENARIO = """
[scenario]
working_crs = "EPSG:31982"

[antennas.mesh_omni]
kind = "omni"
height_m = 7.0
gain_dbi = 3.0

[interfaces.mesh_radio]
tech = "mesh"
freq_mhz = 900.0
tx_power_dbm = 30.0
antenna_id = "mesh_omni"
can_relay = true

[devices.mesh_node]
connected = false
can_route = true
interfaces = ["mesh_radio"]

[metrics.mesh]
spec = "default"

[instances]
source = "nodes.csv"
format = "csv"
profile_column = "device_profile"
"""

MESH = """
[mesh]
max_repeaters = 5
max_candidates = 5
segment_threshold = 2.0
search_heuristic = "sector_band"
search_midpoint = true

[mesh.poles]
source = "poles.csv"
format = "csv"
profile_column = "device_profile"

[mesh.network]
parent_candidates = 3
corridor_m = 1500.0
final_degree = 3
"""

POLES = (
    "pole_id,device_profile,lat,lon,mount_height_m\n"
    "P001,mesh_node,-25.41,-49.21,7.0\n"
    "P002,mesh_node,-25.42,-49.22,10.0\n"
)


class TestMeshTransaction(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)

        self.project = self.root / "project"
        self.project.mkdir()

        self.data = self.project / "data"
        self.data.mkdir()

        self.original = self.data / "original.csv"
        self.original.write_text(POLES, encoding="utf-8")

        self.nodes = self.project / "nodes.csv"
        self.poles = self.project / "poles.csv"
        self.scenario = self.project / "scenario.toml"

        self.journal = self.project / tx.TRANSACTION

        self.write_nodes()

        self.staging = Path(
            tempfile.mkdtemp(
                prefix=".scenario_staging.",
                dir=self.project,
            )
        )

        shutil.copy2(
            self.nodes,
            self.staging / "nodes.csv",
        )

        self.staged_poles = self.staging / "poles.csv"

        self.staged_poles.write_text(
            POLES,
            encoding="utf-8",
        )

        self.staged_scenario = self.staging / "scenario.toml"

        self.staged_scenario.write_text(
            SCENARIO + MESH,
            encoding="utf-8",
        )

    def write_nodes(self):
        rows = NodesCompiler.validate_rows([
            {
                "site_id": "N001",
                "device_profile": "mesh_node",
                "kind": "cell",
                "lat": "-25.4",
                "lon": "-49.2",
                "x": "",
                "y": "",
                "mount_height_m": "7",
                "connected": "True",
                "can_route": "True",
                "rank": "0.0",
            },
        ])

        rows = resolve_coordinates(
            rows,
            "EPSG:31982",
        )

        with self.nodes.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=NodesCompiler.COLUMNS,
                lineterminator="\n",
            )

            writer.writeheader()
            writer.writerows(rows)

    def identities(self, files):
        before = {
            name: (
                _digest(self.project / name)
                if (self.project / name).exists()
                else None
            )
            for name in files
        }

        after = {
            name: _digest(self.staging / name)
            for name in files
        }

        return before, after

    def commit(
        self,
        *,
        files=tx.MESH_FILES,
        overwrite=False,
        before=None,
        after=None,
    ):
        if before is None or after is None:
            before, after = self.identities(files)

        with _locked(self.project):
            return tx.commit_locked(
                self.project,
                self.staging,
                expected_before=before,
                expected_after=after,
                overwrite=overwrite,
            )

    def interrupt(self, filename):
        original_publish = tx._publish

        def publish(source, destination, before, after):
            if destination.name == filename:
                raise OSError("Simulated interruption")

            return original_publish(
                source,
                destination,
                before,
                after,
            )

        with patch.object(
            tx,
            "_publish",
            side_effect=publish,
        ):
            with self.assertRaises(OSError):
                self.commit()

        self.assertTrue(self.journal.is_dir())

    def test_MT01_publish_mesh(self):
        original = self.original.read_bytes()

        manifest = self.commit()

        self.assertEqual(manifest["version"], 2)
        self.assertEqual(
            set(manifest["after"]),
            set(tx.MESH_FILES),
        )

        self.assertTrue(self.nodes.is_file())
        self.assertTrue(self.poles.is_file())
        self.assertTrue(self.scenario.is_file())

        self.assertEqual(
            self.poles.read_text(),
            POLES,
        )

        self.assertEqual(
            self.original.read_bytes(),
            original,
        )

        self.assertFalse(self.journal.exists())

    def test_MT02_conventional_version_one(self):
        self.staged_scenario.write_text(
            SCENARIO.replace('"mesh"', '"wisun"'),
            encoding="utf-8",
        )

        self.staged_poles.unlink()

        manifest = self.commit(files=tx.FILES)

        self.assertEqual(manifest["version"], 1)
        self.assertFalse(self.poles.exists())
        self.assertFalse(self.journal.exists())

    def test_MT03_recover_before_poles(self):
        self.interrupt("poles.csv")

        self.assertFalse(self.poles.exists())
        self.assertFalse(self.scenario.exists())

        self.assertTrue(
            tx.recover_scenario_transaction(self.project)
        )

        self.assertTrue(self.poles.is_file())
        self.assertTrue(self.scenario.is_file())
        self.assertFalse(self.journal.exists())

    def test_MT04_recover_before_scenario(self):
        self.interrupt("scenario.toml")

        self.assertTrue(self.poles.is_file())
        self.assertFalse(self.scenario.exists())

        self.assertTrue(
            tx.recover_scenario_transaction(self.project)
        )

        self.assertTrue(self.scenario.is_file())
        self.assertFalse(self.journal.exists())

    def test_MT05_recovery_idempotent(self):
        self.interrupt("scenario.toml")

        self.assertTrue(
            tx.recover_scenario_transaction(self.project)
        )

        self.assertFalse(
            tx.recover_scenario_transaction(self.project)
        )

    def test_MT06_preserve_existing_poles(self):
        self.poles.write_text(POLES, encoding="utf-8")

        before = _digest(self.poles)
        inode = self.poles.stat().st_ino

        self.commit()

        self.assertEqual(_digest(self.poles), before)
        self.assertEqual(self.poles.stat().st_ino, inode)

    def test_MT07_reject_replacement(self):
        self.poles.write_text(
            POLES.replace("P001", "OTHER"),
            encoding="utf-8",
        )

        before = self.poles.read_bytes()

        with self.assertRaises(tx.ScenarioTransactionError):
            self.commit(overwrite=True)

        self.assertEqual(self.poles.read_bytes(), before)
        self.assertFalse(self.scenario.exists())
        self.assertFalse(self.journal.exists())

    def test_MT08_reject_missing_poles(self):
        self.staged_poles.unlink()

        with self.assertRaises(RuntimeError):
            self.commit()

        self.assertFalse(self.journal.exists())
        self.assertFalse(self.scenario.exists())

    def test_MT09_reject_node_collision(self):
        self.staged_poles.write_text(
            POLES.replace("P001", "N001"),
            encoding="utf-8",
        )

        with self.assertRaises(ValueError):
            self.commit()

        self.assertFalse(self.journal.exists())

    def test_MT10_reject_unknown_profile(self):
        self.staged_poles.write_text(
            POLES.replace("mesh_node", "unknown"),
            encoding="utf-8",
        )

        with self.assertRaises(ValueError):
            self.commit()

        self.assertFalse(self.journal.exists())

    def test_MT11_reject_invalid_mesh_parameters(self):
        self.staged_scenario.write_text(
            SCENARIO + MESH.replace(
                "max_repeaters = 5",
                "max_repeaters = 100",
            ),
            encoding="utf-8",
        )

        with self.assertRaises(tx.ScenarioTransactionError):
            self.commit()

        self.assertFalse(self.journal.exists())

    def test_MT12_reject_invalid_poles_reference(self):
        self.staged_scenario.write_text(
            SCENARIO + MESH.replace(
                'source = "poles.csv"',
                'source = "../poles.csv"',
            ),
            encoding="utf-8",
        )

        with self.assertRaises(tx.ScenarioTransactionError):
            self.commit()

        self.assertFalse(self.journal.exists())

    def test_MT13_reject_external_destination_change(self):
        before, after = self.identities(tx.MESH_FILES)

        self.poles.write_text(
            "external content\n",
            encoding="utf-8",
        )

        with self.assertRaises(tx.ScenarioTransactionError):
            self.commit(before=before, after=after)

        self.assertEqual(
            self.poles.read_text(),
            "external content\n",
        )

        self.assertFalse(self.journal.exists())

    def test_MT14_reject_staged_change(self):
        before, after = self.identities(tx.MESH_FILES)

        self.staged_poles.write_text(
            POLES.replace("P001", "P003"),
            encoding="utf-8",
        )

        with self.assertRaises(tx.ScenarioTransactionError):
            self.commit(before=before, after=after)

        self.assertFalse(self.journal.exists())

    def test_MT15_reject_corrupted_recovery_file(self):
        self.interrupt("scenario.toml")

        (self.journal / "poles.csv").write_text(
            "corrupted\n",
            encoding="utf-8",
        )

        with self.assertRaises(tx.ScenarioTransactionError):
            tx.recover_scenario_transaction(self.project)

        self.assertTrue(self.journal.is_dir())
        self.assertFalse(self.scenario.exists())

    def test_MT16_reject_changed_recovery_destination(self):
        self.interrupt("scenario.toml")

        self.poles.write_text(
            "external modification\n",
            encoding="utf-8",
        )

        with self.assertRaises(tx.ScenarioTransactionError):
            tx.recover_scenario_transaction(self.project)

        self.assertTrue(self.journal.is_dir())
        self.assertFalse(self.scenario.exists())

        self.assertEqual(
            self.poles.read_text(),
            "external modification\n",
        )

    def test_MT17_reject_manifest_version_mismatch(self):
        self.interrupt("scenario.toml")

        path = self.journal / "manifest.json"

        manifest = json.loads(path.read_text())
        manifest["version"] = 1

        path.write_text(json.dumps(manifest))

        with self.assertRaises(tx.ScenarioTransactionError):
            tx.recover_scenario_transaction(self.project)

        self.assertTrue(self.journal.is_dir())

    def test_MT18_reject_manifest_missing_poles(self):
        self.interrupt("scenario.toml")

        path = self.journal / "manifest.json"

        manifest = json.loads(path.read_text())
        del manifest["after"]["poles.csv"]

        path.write_text(json.dumps(manifest))

        with self.assertRaises(tx.ScenarioTransactionError):
            tx.recover_scenario_transaction(self.project)

        self.assertTrue(self.journal.is_dir())

    def test_MT19_reject_poles_symlink(self):
        self.poles.symlink_to(self.original)

        original = self.original.read_bytes()

        with self.assertRaises(RuntimeError):
            self.commit()

        self.assertTrue(self.poles.is_symlink())

        self.assertEqual(
            self.original.read_bytes(),
            original,
        )

        self.assertFalse(self.journal.exists())

    def test_MT20_publication_order(self):
        published = []
        original_publish = tx._publish

        def publish(source, destination, before, after):
            published.append(destination.name)

            return original_publish(
                source,
                destination,
                before,
                after,
            )

        with patch.object(
            tx,
            "_publish",
            side_effect=publish,
        ):
            self.commit()

        self.assertEqual(
            published,
            [
                "nodes.csv",
                "poles.csv",
                "scenario.toml",
            ],
        )


if __name__ == "__main__":
    unittest.main()
