import json
import unittest

from unittest.mock import patch

import test_poles_inventory_approval as fixtures

from cisei_scenario_sdk import (
    poles_inventory_publication as publication,
)

from cisei_scenario_sdk.poles_inventory_approval import (
    PolesApprovalError,
)

from cisei_scenario_sdk.poles_inventory_publication import (
    PolesPublicationError,
    publish_approved_poles,
    recover_poles_transaction,
)


class TestPolesInventoryPublication(unittest.TestCase):

    def setUp(self):

        fixture = fixtures.TestPolesInventoryApproval()
        fixture.setUp()

        self.addCleanup(fixture.doCleanups)

        self.fixture = fixture
        self.project = fixture.project
        self.nodes = fixture.nodes
        self.source = fixture.source
        self.poles = fixture.poles

        self.provenance = (
            self.project / "poles_inventory.json"
        )

        self.journal = (
            self.project / publication.TRANSACTION
        )

    def approved(self):

        return self.fixture.approve(
            self.fixture.prepare()
        )

    def publish(self, approved=None):

        if approved is None:
            approved = self.approved()

        return publish_approved_poles(
            self.project,
            approved,
        )

    def recover(self):

        return recover_poles_transaction(
            self.project
        )

    def interrupt(self, filename):

        original = publication._publish_file

        def interrupted(source, destination, expected):

            if destination.name == filename:
                raise RuntimeError(
                    "Simulated interruption"
                )

            return original(
                source,
                destination,
                expected,
            )

        with patch.object(
            publication,
            "_publish_file",
            side_effect=interrupted,
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "Simulated interruption",
            ):
                self.publish()

        self.assertTrue(
            self.journal.is_dir()
        )

    def test_PU01_successful_publication(self):

        approved = self.approved()

        result = self.publish(approved)

        self.assertTrue(result["published"])
        self.assertEqual(result["row_count"], 2)

        self.assertEqual(
            self.poles.read_bytes(),
            approved.preview.csv_content,
        )

        self.assertFalse(
            self.journal.exists()
        )

    def test_PU02_provenance_integrity(self):

        approved = self.approved()

        self.publish(approved)

        provenance = json.loads(
            self.provenance.read_text()
        )

        self.assertEqual(
            provenance["inventory_sha256"],
            approved.preview.inventory_sha256,
        )

        self.assertEqual(
            provenance["mapping_sha256"],
            approved.preview.mapping_sha256,
        )

        self.assertEqual(
            provenance["nodes_sha256"],
            approved.preview.nodes_sha256,
        )

        self.assertEqual(
            provenance["source_sha256"],
            dict(approved.preview.source_sha256),
        )

        self.assertEqual(
            provenance["mapping"],
            json.loads(
                approved.preview.mapping_json
            ),
        )

    def test_PU03_preserve_originals(self):

        paths = (
            self.nodes,
            self.source,
            self.project / ".cisei_project.json",
        )

        before = {
            path: (
                path.read_bytes(),
                path.stat().st_ino,
            )
            for path in paths
        }

        self.publish()

        after = {
            path: (
                path.read_bytes(),
                path.stat().st_ino,
            )
            for path in paths
        }

        self.assertEqual(before, after)

    def test_PU04_reject_unapproved_proposal(self):

        proposal = self.fixture.prepare()

        with self.assertRaises(
            PolesPublicationError
        ):
            self.publish(proposal)

        self.assertFalse(self.poles.exists())
        self.assertFalse(self.provenance.exists())

    def test_PU05_source_changed_after_approval(self):

        approved = self.approved()

        self.source.write_text(
            self.source.read_text().replace(
                ",7\n",
                ",12\n",
            )
        )

        with self.assertRaises(
            PolesApprovalError
        ):
            self.publish(approved)

        self.assertFalse(self.poles.exists())
        self.assertFalse(self.journal.exists())

    def test_PU06_nodes_changed_after_approval(self):

        approved = self.approved()

        self.nodes.write_text(
            self.nodes.read_text().replace(
                "access01",
                "access02",
            )
        )

        with self.assertRaises(
            PolesApprovalError
        ):
            self.publish(approved)

        self.assertFalse(self.poles.exists())

    def test_PU07_no_overwrite(self):

        approved = self.approved()

        self.poles.write_bytes(
            b"existing inventory\n"
        )

        with self.assertRaises(
            PolesApprovalError
        ):
            self.publish(approved)

        self.assertEqual(
            self.poles.read_bytes(),
            b"existing inventory\n",
        )

    def test_PU08_existing_provenance_protected(self):

        approved = self.approved()

        self.provenance.write_bytes(
            b"existing provenance\n"
        )

        with self.assertRaises(
            PolesApprovalError
        ):
            self.publish(approved)

        self.assertEqual(
            self.provenance.read_bytes(),
            b"existing provenance\n",
        )

        self.assertFalse(self.poles.exists())

    def test_PU09_recover_before_publication(self):

        self.interrupt(
            "poles_inventory.json"
        )

        self.assertFalse(self.poles.exists())
        self.assertFalse(self.provenance.exists())

        result = self.recover()

        self.assertTrue(result["published"])
        self.assertTrue(self.poles.is_file())
        self.assertTrue(self.provenance.is_file())
        self.assertFalse(self.journal.exists())

    def test_PU10_recover_after_provenance(self):

        self.interrupt("poles.csv")

        self.assertTrue(self.provenance.is_file())
        self.assertFalse(self.poles.exists())

        before = (
            self.provenance.read_bytes(),
            self.provenance.stat().st_ino,
        )

        result = self.recover()

        self.assertTrue(result["published"])

        after = (
            self.provenance.read_bytes(),
            self.provenance.stat().st_ino,
        )

        self.assertEqual(before, after)
        self.assertFalse(self.journal.exists())

    def test_PU11_recovery_idempotent(self):

        self.interrupt("poles.csv")

        self.recover()

        before = self.poles.read_bytes()

        self.assertIsNone(self.recover())

        self.assertEqual(
            self.poles.read_bytes(),
            before,
        )

    def test_PU12_corrupted_staging(self):

        self.interrupt("poles.csv")

        staged = self.journal / "poles.csv"

        staged.write_bytes(
            b"corrupted staging\n"
        )

        with self.assertRaises(
            PolesPublicationError
        ):
            self.recover()

        self.assertTrue(self.journal.exists())
        self.assertFalse(self.poles.exists())

    def test_PU13_external_destination_change(self):

        self.interrupt("poles.csv")

        self.poles.write_bytes(
            b"external inventory\n"
        )

        with self.assertRaises(
            PolesPublicationError
        ):
            self.recover()

        self.assertEqual(
            self.poles.read_bytes(),
            b"external inventory\n",
        )

        self.assertTrue(self.journal.exists())

    def test_PU14_source_changed_before_recovery(self):

        self.interrupt("poles.csv")

        self.source.write_text(
            self.source.read_text().replace(
                ",7\n",
                ",15\n",
            )
        )

        with self.assertRaises(
            PolesPublicationError
        ):
            self.recover()

        self.assertTrue(self.journal.exists())
        self.assertFalse(self.poles.exists())

    def test_PU15_nodes_changed_before_recovery(self):

        self.interrupt("poles.csv")

        self.nodes.write_text(
            self.nodes.read_text().replace(
                "access01",
                "access02",
            )
        )

        with self.assertRaises(
            PolesPublicationError
        ):
            self.recover()

        self.assertTrue(self.journal.exists())
        self.assertFalse(self.poles.exists())

    def test_PU16_publication_order(self):

        original = publication._publish_file

        order = []

        def capture(source, destination, expected):

            order.append(destination.name)

            return original(
                source,
                destination,
                expected,
            )

        with patch.object(
            publication,
            "_publish_file",
            side_effect=capture,
        ):
            self.publish()

        self.assertEqual(
            order,
            [
                "poles_inventory.json",
                "poles.csv",
            ],
        )

    def test_PU17_pending_transaction_blocks_publication(self):

        approved = self.approved()

        self.interrupt(
            "poles_inventory.json"
        )

        with self.assertRaises(
            PolesPublicationError
        ):
            self.publish(approved)

        self.assertTrue(self.journal.exists())

    def test_PU18_no_residual_temporary_files(self):

        self.publish()

        residual = [
            path.name
            for path in self.project.iterdir()
            if path.name.startswith(".poles_")
        ]

        self.assertEqual(residual, [])

    def test_PU19_recover_after_both_files_published(self):

        original = publication._publish_file

        def interrupted(source, destination, expected):

            original(
                source,
                destination,
                expected,
            )

            if destination.name == "poles.csv":
                raise RuntimeError(
                    "Simulated interruption"
                )

        with patch.object(
            publication,
            "_publish_file",
            side_effect=interrupted,
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "Simulated interruption",
            ):
                self.publish()

        self.assertTrue(self.poles.is_file())
        self.assertTrue(self.provenance.is_file())
        self.assertTrue(self.journal.is_dir())

        before = {
            path: (
                path.read_bytes(),
                path.stat().st_ino,
            )
            for path in (
                self.poles,
                self.provenance,
            )
        }

        result = self.recover()

        self.assertTrue(result["published"])

        after = {
            path: (
                path.read_bytes(),
                path.stat().st_ino,
            )
            for path in before
        }

        self.assertEqual(before, after)
        self.assertFalse(self.journal.exists())

    def test_PU20_reject_symlink_destination(self):

        approved = self.approved()

        self.poles.symlink_to(self.source)

        before = self.source.read_bytes()

        with self.assertRaises(
            PolesApprovalError
        ):
            self.publish(approved)

        self.assertTrue(self.poles.is_symlink())

        self.assertEqual(
            self.source.read_bytes(),
            before,
        )


if __name__ == "__main__":
    unittest.main()
