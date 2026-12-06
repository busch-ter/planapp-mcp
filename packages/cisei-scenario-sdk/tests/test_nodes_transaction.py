"""Regressao da persistencia transacional de nodes.csv."""

import hashlib
import json
import os
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from cisei_scenario_sdk import nodes_transaction as tx


CONFIG = """
[compiler]
adapter = "generic"
output = "nodes.csv"
merge_mode = "concat"

[[sources]]
file = "inventario.csv"
encoding = "utf-8"
delimiter = ";"

[sources.columns]
site_id = "COD"
lat = "LAT"
lon = "LON"

[sources.constants]
device_profile = "lorawan_meter"
kind = "leaf"
mount_height_m = 7.0
connected = false
can_route = false
rank = inf
"""

ORIGINAL = (
    b"COD;LAT;LON\n"
    b"0001;-28.7;-49.5\n"
    b"0002;-28.72;-49.52\n"
)

SNAPSHOT = {
    "inventario.csv": hashlib.sha256(
        ORIGINAL
    ).hexdigest()
}


class NodesTransactionTests(unittest.TestCase):

    def setUp(self):

        self.temporary = tempfile.TemporaryDirectory()

        self.addCleanup(self.temporary.cleanup)

        self.project = Path(self.temporary.name)

        self.data = self.project / "data"

        self.data.mkdir()

        self.source = self.data / "inventario.csv"

        self.source.write_bytes(ORIGINAL)

        self.nodes = self.project / "nodes.csv"

        self.config = self.project / "nodes_config.toml"

        self.transaction = self.project / tx.TRANSACTION

    def commit(self):

        tx.commit_approved_mapping(
            self.project,
            config_text=CONFIG,
            source_snapshot=SNAPSHOT,
        )

    def recover(self):

        return tx.recover_nodes_transaction(
            self.project
        )

    def assert_sources_preserved(self):

        self.assertEqual(
            self.source.read_bytes(),
            ORIGINAL,
        )

    def assert_not_published(self):

        self.assertFalse(self.nodes.exists())
        self.assertFalse(self.config.exists())

    def assert_completed(self):

        self.assertEqual(
            self.config.read_text(encoding="utf-8"),
            CONFIG,
        )

        rows = NodesCompiler(
            self.project
        ).read_csv(self.nodes)

        self.assertEqual(len(rows), 2)

        self.assertEqual(
            [row["site_id"] for row in rows],
            ["0001", "0002"],
        )

        for row in rows:

            self.assertEqual(
                row["device_profile"],
                "lorawan_meter",
            )

            self.assertEqual(row["kind"], "leaf")
            self.assertEqual(row["rank"], "inf")
            self.assertEqual(row["connected"], "FALSE")
            self.assertEqual(row["can_route"], "FALSE")

        self.assertFalse(self.transaction.exists())

        self.assert_sources_preserved()

    def interrupt(self, stage):

        pid = os.fork()

        if pid == 0:

            try:

                if stage == "before_registration":

                    real_rename = os.rename

                    def rename(source, target):

                        if Path(target).name == tx.TRANSACTION:
                            os._exit(77)

                        return real_rename(source, target)

                    with patch(
                        "os.rename",
                        side_effect=rename,
                    ):
                        self.commit()

                elif stage == "after_registration":

                    real_recover = tx._recover_locked

                    def recover(project):

                        project = Path(project).resolve()

                        # Interrompe exclusivamente depois que a
                        # transacao aprovada do projeto principal
                        # estiver efetivamente registrada.
                        if (
                            project == self.project.resolve()
                            and (
                                project / tx.TRANSACTION
                            ).is_dir()
                        ):
                            os._exit(77)

                        # Preserva a preparacao normal do staging.
                        return real_recover(project)

                    with patch.object(
                        tx,
                        "_recover_locked",
                        side_effect=recover,
                    ):
                        self.commit()

                elif stage in (
                    "after_config",
                    "after_both",
                ):

                    real_publish = tx._publish

                    def publish(
                        source,
                        destination,
                        expected,
                    ):

                        real_publish(
                            source,
                            destination,
                            expected,
                        )

                        if (
                            stage == "after_config"
                            and destination.name
                            == "nodes_config.toml"
                        ):
                            os._exit(77)

                        if (
                            stage == "after_both"
                            and destination.name
                            == "nodes.csv"
                        ):
                            os._exit(77)

                    with patch.object(
                        tx,
                        "_publish",
                        side_effect=publish,
                    ):
                        self.commit()

                else:
                    raise ValueError(stage)

            except BaseException:

                import traceback

                traceback.print_exc()

                os._exit(99)

            os._exit(98)

        _, status = os.waitpid(pid, 0)

        self.assertTrue(os.WIFEXITED(status))

        self.assertEqual(
            os.WEXITSTATUS(status),
            77,
        )

    def test_NT01_normal_commit(self):

        self.commit()

        self.assert_completed()

    def test_NT02_interruption_before_registration(self):

        self.interrupt("before_registration")

        self.assert_not_published()

        self.assertFalse(self.recover())

        self.assert_sources_preserved()

        self.commit()

        self.assert_completed()

    def test_NT03_interruption_after_registration(self):

        self.interrupt("after_registration")

        self.assertTrue(self.transaction.is_dir())

        self.assert_not_published()

        self.assertTrue(self.recover())

        self.assert_completed()

    def test_NT04_interruption_after_config(self):

        self.interrupt("after_config")

        self.assertTrue(self.config.is_file())

        self.assertFalse(self.nodes.exists())

        self.assertTrue(self.recover())

        self.assert_completed()

    def test_NT05_interruption_after_both(self):

        self.interrupt("after_both")

        self.assertTrue(self.nodes.is_file())

        self.assertTrue(self.config.is_file())

        self.assertTrue(self.transaction.is_dir())

        self.assertTrue(self.recover())

        self.assert_completed()

    def test_NT06_changed_sources_block_recovery(self):

        self.interrupt("after_registration")

        changed = ORIGINAL + b"0003;-28.8;-49.6\n"

        self.source.write_bytes(changed)

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assertEqual(
            self.source.read_bytes(),
            changed,
        )

        self.assert_not_published()

        self.assertTrue(self.transaction.is_dir())

    def test_NT07_existing_divergent_destination(self):

        self.interrupt("after_registration")

        protected = b"INVENTARIO PROTEGIDO\n"

        self.nodes.write_bytes(protected)

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assertEqual(
            self.nodes.read_bytes(),
            protected,
        )

        self.assertFalse(self.config.exists())

        self.assert_sources_preserved()

    def test_NT08_corrupted_staging(self):

        self.interrupt("after_registration")

        staged = self.transaction / "nodes.csv"

        staged.write_bytes(b"CORROMPIDO\n")

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assert_not_published()

        self.assert_sources_preserved()

    def test_NT09_approval_required(self):

        self.interrupt("after_registration")

        path = self.transaction / "manifest.json"

        manifest = json.loads(
            path.read_text(encoding="utf-8")
        )

        manifest["approved"] = False

        path.write_text(
            json.dumps(manifest),
            encoding="utf-8",
        )

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assert_not_published()

        self.assert_sources_preserved()

    def test_NT10_existing_inventory_protected(self):

        self.commit()

        before = {
            name: (self.project / name).read_bytes()
            for name in tx.FILES
        }

        with self.assertRaises(tx.NodesTransactionError):

            self.commit()

        for name, content in before.items():

            self.assertEqual(
                (self.project / name).read_bytes(),
                content,
            )

        self.assert_completed()

    def test_NT11_compiler_recovers_transaction(self):

        self.interrupt("after_config")

        compiler = NodesCompiler(self.project)

        result = compiler.prepare_output(
            overwrite_existing=False,
        )

        self.assertEqual(result, self.nodes)

        self.assert_completed()

    def test_NT12_recovery_is_idempotent(self):

        self.interrupt("after_registration")

        self.assertTrue(self.recover())

        before = self.nodes.read_bytes()

        for _ in range(3):

            self.assertFalse(self.recover())

            self.assertEqual(
                self.nodes.read_bytes(),
                before,
            )

        self.assert_completed()

    def test_NT13_independent_inodes(self):

        self.interrupt("after_config")

        staged = (
            self.transaction / "nodes_config.toml"
        )

        self.assertNotEqual(
            staged.stat().st_ino,
            self.config.stat().st_ino,
        )

        original = staged.read_bytes()

        self.config.write_bytes(b"ALTERADO\n")

        self.assertEqual(
            staged.read_bytes(),
            original,
        )

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assertEqual(
            self.config.read_bytes(),
            b"ALTERADO\n",
        )

        self.assert_sources_preserved()

    def test_NT14_malformed_manifest(self):

        self.interrupt("after_registration")

        path = self.transaction / "manifest.json"

        for content in (
            '{"version":',
            "null",
            "[]",
            "{}",
            '{"version":1,"version":2}',
        ):

            with self.subTest(content=content):

                path.write_text(
                    content,
                    encoding="utf-8",
                )

                with self.assertRaises(
                    tx.NodesTransactionError
                ):

                    self.recover()

                self.assert_not_published()

                self.assertTrue(
                    self.transaction.is_dir()
                )

                self.assert_sources_preserved()

    def test_NT15_symbolic_manifest(self):

        self.interrupt("after_registration")

        path = self.transaction / "manifest.json"

        path.unlink()

        path.symlink_to(self.source)

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assert_not_published()

        self.assertTrue(path.is_symlink())

        self.assert_sources_preserved()

    def test_NT16_symbolic_destination(self):

        self.interrupt("after_registration")

        self.nodes.symlink_to(self.source)

        with self.assertRaises(tx.NodesTransactionError):

            self.recover()

        self.assertTrue(self.nodes.is_symlink())

        self.assertFalse(self.config.exists())

        self.assert_sources_preserved()

    def test_NT17_publication_failure(self):

        self.interrupt("after_registration")

        with patch(
            "os.link",
            side_effect=OSError("Falha simulada"),
        ):

            with self.assertRaises(OSError):

                self.recover()

        self.assert_not_published()

        self.assertTrue(self.transaction.is_dir())

        self.assert_sources_preserved()

        self.assertTrue(self.recover())

        self.assert_completed()

    def test_NT18_lock_file_preserved(self):

        self.commit()

        lock = self.project / tx.LOCK

        self.assertTrue(lock.is_file())

        self.assertFalse(lock.is_symlink())

        self.assertEqual(lock.stat().st_size, 0)

        inode = lock.stat().st_ino

        for _ in range(3):

            NodesCompiler(
                self.project
            ).prepare_output(
                overwrite_existing=False,
            )

            self.assertEqual(
                lock.stat().st_ino,
                inode,
            )

        self.assert_completed()


if __name__ == "__main__":
    unittest.main()
