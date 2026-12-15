import csv
import hashlib
import tempfile
import unittest

from dataclasses import replace
from pathlib import Path

from cisei_scenario_sdk.nodes_compiler import NodesCompiler

from cisei_scenario_sdk.project_planner import (
    save_project_planner,
)

from cisei_scenario_sdk.poles_compiler import (
    POLES_COLUMNS,
    PolesValidationError,
)

from cisei_scenario_sdk.poles_source_generic import (
    PolesConfig,
    PolesSourceConfig,
)

from cisei_scenario_sdk.poles_inventory_approval import (
    POLES_APPROVAL_COMMANDS,
    PolesApprovalError,
    ApprovedPolesInventory,
    is_explicit_poles_confirmation,
    prepare_poles_proposal,
    verify_poles_preview,
    approve_poles_inventory,
)


class TestPolesInventoryApproval(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.project = Path(self.tmp.name)
        self.data = self.project / "data"
        self.data.mkdir()

        self.nodes = self.project / "nodes.csv"
        self.poles = self.project / "poles.csv"
        self.source = self.data / "original_poles.csv"

        save_project_planner(self.project, "mesh")

        rows = [
            {
                "site_id": "access01",
                "device_profile": "mesh_node",
                "kind": "cell",
                "lat": -25.4277,
                "lon": -49.2655,
                "x": "",
                "y": "",
                "mount_height_m": 30,
                "connected": True,
                "can_route": True,
                "rank": 0.0,
            },
            {
                "site_id": "terminal01",
                "device_profile": "mesh_terminal",
                "kind": "leaf",
                "lat": -25.4327,
                "lon": -49.3392,
                "x": "",
                "y": "",
                "mount_height_m": 7,
                "connected": False,
                "can_route": False,
                "rank": "inf",
            },
        ]

        rows = NodesCompiler.validate_rows(rows)

        with self.nodes.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as stream:

            writer = csv.DictWriter(
                stream,
                fieldnames=NodesCompiler.COLUMNS,
            )

            writer.writeheader()
            writer.writerows(rows)

        self.source.write_text(
            "id,latitude,longitude,height\n"
            "pole01,-25.4253,-49.2921,7\n"
            "pole02,-25.4288,-49.3112,9\n",
            encoding="utf-8",
        )

        self.source_config = PolesSourceConfig(
            file="original_poles.csv",
            encoding="utf-8",
            delimiter=",",
            columns={
                "pole_id": "id",
                "lat": "latitude",
                "lon": "longitude",
                "mount_height_m": "height",
            },
            constants={
                "device_profile": "mesh_node",
            },
        )

        self.config = PolesConfig(
            sources=(self.source_config,),
            merge_mode="concat",
        )

        self.confirmation = POLES_APPROVAL_COMMANDS["pt"]

    def prepare(self):
        return prepare_poles_proposal(
            self.project,
            self.config,
        )

    def approve(self, proposal, message=None):
        return approve_poles_inventory(
            self.project,
            proposal,
            self.confirmation if message is None else message,
        )

    def digest(self, path):
        return hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

    def test_PA01_explicit_commands(self):
        for command in POLES_APPROVAL_COMMANDS.values():
            with self.subTest(command=command):
                self.assertTrue(
                    is_explicit_poles_confirmation(command)
                )

    def test_PA02_normalized_confirmation(self):
        self.assertTrue(
            is_explicit_poles_confirmation(
                "  CONFIRMO  O INVENTARIO DE POSTES. "
            )
        )

    def test_PA03_reject_ambiguous_confirmation(self):
        for message in (
            None,
            True,
            "",
            "sim",
            "OK",
            "Pode continuar",
            "Confirmo o inventário gerado",
            "Confirmo o inventário de postes?",
            '"Confirmo o inventário de postes"',
            "Não confirmo o inventário de postes",
            "Confirmo o inventário de postes, mas altere a altura",
        ):
            with self.subTest(message=message):
                self.assertFalse(
                    is_explicit_poles_confirmation(message)
                )

    def test_PA04_prepare_valid_proposal(self):
        proposal = self.prepare()

        self.assertEqual(
            proposal.project_path,
            self.project.resolve(),
        )

        self.assertEqual(
            proposal.preview.row_count,
            2,
        )

        self.assertEqual(
            proposal.preview.profile_counts,
            (("mesh_node", 2),),
        )

    def test_PA05_canonical_csv_schema(self):
        preview = self.prepare().preview

        lines = preview.csv_content.decode().splitlines()

        reader = csv.DictReader(lines)

        self.assertEqual(
            tuple(reader.fieldnames),
            POLES_COLUMNS,
        )

        rows = list(reader)

        self.assertEqual(
            [row["pole_id"] for row in rows],
            ["pole01", "pole02"],
        )

        self.assertEqual(
            float(rows[1]["mount_height_m"]),
            9.0,
        )

    def test_PA06_preview_hashes(self):
        preview = self.prepare().preview

        self.assertEqual(
            preview.nodes_sha256,
            self.digest(self.nodes),
        )

        self.assertEqual(
            dict(preview.source_sha256),
            {
                "original_poles.csv":
                    self.digest(self.source),
            },
        )

        self.assertEqual(
            preview.inventory_sha256,
            hashlib.sha256(
                preview.csv_content
            ).hexdigest(),
        )

        self.assertEqual(
            preview.mapping_sha256,
            hashlib.sha256(
                preview.mapping_json.encode("utf-8")
            ).hexdigest(),
        )

    def test_PA07_deterministic_preview(self):
        self.assertEqual(
            self.prepare(),
            self.prepare(),
        )

    def test_PA08_valid_approval(self):
        proposal = self.prepare()
        approved = self.approve(proposal)

        self.assertIsInstance(
            approved,
            ApprovedPolesInventory,
        )

        self.assertEqual(
            approved.preview,
            proposal.preview,
        )

    def test_PA09_reject_generic_approval(self):
        with self.assertRaises(PolesApprovalError):
            self.approve(self.prepare(), "sim")

    def test_PA10_reject_missing_proposal(self):
        with self.assertRaises(PolesApprovalError):
            self.approve(None)

    def test_PA11_reject_different_project(self):
        proposal = self.prepare()

        with tempfile.TemporaryDirectory() as other:
            with self.assertRaises(PolesApprovalError):
                approve_poles_inventory(
                    Path(other),
                    proposal,
                    self.confirmation,
                )

    def test_PA12_source_changed_after_proposal(self):
        proposal = self.prepare()

        self.source.write_text(
            self.source.read_text().replace(
                ",7\n",
                ",12\n",
            ),
            encoding="utf-8",
        )

        with self.assertRaises(PolesApprovalError):
            self.approve(proposal)

    def test_PA13_nodes_changed_after_proposal(self):
        proposal = self.prepare()

        self.nodes.write_text(
            self.nodes.read_text().replace(
                "access01",
                "access02",
            ),
            encoding="utf-8",
        )

        with self.assertRaises(PolesApprovalError):
            self.approve(proposal)

    def test_PA14_source_deleted(self):
        proposal = self.prepare()
        self.source.unlink()

        with self.assertRaises(PolesApprovalError):
            self.approve(proposal)

    def test_PA15_modified_preview_content(self):
        preview = self.prepare().preview

        modified = replace(
            preview,
            csv_content=preview.csv_content + b"\n",
        )

        with self.assertRaises(PolesApprovalError):
            verify_poles_preview(
                self.project,
                modified,
            )

    def test_PA16_modified_preview_hash(self):
        preview = self.prepare().preview

        modified = replace(
            preview,
            inventory_sha256="0" * 64,
        )

        with self.assertRaises(PolesApprovalError):
            verify_poles_preview(
                self.project,
                modified,
            )

    def test_PA17_mapping_is_independent(self):
        proposal = self.prepare()

        self.source_config.constants[
            "device_profile"
        ] = "other_profile"

        new_proposal = self.prepare()

        self.assertNotEqual(
            proposal.preview.mapping_sha256,
            new_proposal.preview.mapping_sha256,
        )

        approved = self.approve(proposal)

        self.assertEqual(
            approved.preview,
            proposal.preview,
        )

    def test_PA18_node_id_collision(self):
        self.source.write_text(
            self.source.read_text().replace(
                "pole01",
                "access01",
            ),
            encoding="utf-8",
        )

        with self.assertRaises(PolesValidationError):
            self.prepare()

    def test_PA19_duplicate_pole_id(self):
        self.source.write_text(
            self.source.read_text().replace(
                "pole02",
                "pole01",
            ),
            encoding="utf-8",
        )

        with self.assertRaises(PolesValidationError):
            self.prepare()

    def test_PA20_missing_nodes(self):
        self.nodes.unlink()

        with self.assertRaises(PolesApprovalError):
            self.prepare()

    def test_PA21_existing_poles_protected(self):
        self.poles.write_bytes(b"existing poles\n")

        with self.assertRaises(PolesApprovalError):
            self.prepare()

        self.assertEqual(
            self.poles.read_bytes(),
            b"existing poles\n",
        )

    def test_PA22_existing_output_after_proposal(self):
        proposal = self.prepare()

        self.poles.write_bytes(b"existing poles\n")

        with self.assertRaises(PolesApprovalError):
            self.approve(proposal)

        self.assertEqual(
            self.poles.read_bytes(),
            b"existing poles\n",
        )

    def test_PA23_protected_artifacts(self):
        for relative in (
            "poles_config.toml",
            "poles_inventory.json",
            "scenario.toml",
            "data/poles_config.toml",
        ):
            with self.subTest(relative=relative):
                path = self.project / relative

                path.write_bytes(b"protected\n")

                try:
                    with self.assertRaises(PolesApprovalError):
                        self.prepare()

                    self.assertEqual(
                        path.read_bytes(),
                        b"protected\n",
                    )
                finally:
                    path.unlink()

    def test_PA24_pending_transactions(self):
        for name in (
            ".nodes_transaction",
            ".scenario_transaction",
        ):
            with self.subTest(name=name):
                path = self.project / name
                path.mkdir()

                try:
                    with self.assertRaises(PolesApprovalError):
                        self.prepare()
                finally:
                    path.rmdir()

    def test_PA25_source_symlink(self):
        target = self.data / "external.csv"

        self.source.rename(target)
        self.source.symlink_to(target)

        with self.assertRaises(PolesApprovalError):
            self.prepare()

    def test_PA26_source_path_traversal(self):
        config = PolesConfig(
            sources=(
                replace(
                    self.source_config,
                    file="../nodes.csv",
                ),
            ),
        )

        with self.assertRaises(PolesApprovalError):
            prepare_poles_proposal(
                self.project,
                config,
            )

    def test_PA27_absolute_source_path(self):
        config = PolesConfig(
            sources=(
                replace(
                    self.source_config,
                    file=str(self.source.resolve()),
                ),
            ),
        )

        with self.assertRaises(PolesApprovalError):
            prepare_poles_proposal(
                self.project,
                config,
            )

    def test_PA28_mesh_required(self):
        metadata = self.project / ".cisei_project.json"
        metadata.unlink()

        with self.assertRaises(PolesApprovalError):
            self.prepare()

    def test_PA29_preserve_all_project_files(self):
        before = {
            path.relative_to(self.project): self.digest(path)
            for path in self.project.rglob("*")
            if path.is_file()
        }

        proposal = self.prepare()
        self.approve(proposal)

        after = {
            path.relative_to(self.project): self.digest(path)
            for path in self.project.rglob("*")
            if path.is_file()
        }

        self.assertEqual(before, after)

        self.assertFalse(self.poles.exists())

        self.assertFalse(
            (self.project / "poles_inventory.json").exists()
        )

    def test_PA30_profiles_validated_later(self):
        self.source_config.constants[
            "device_profile"
        ] = "future_mesh_profile"

        approved = self.approve(self.prepare())

        self.assertEqual(
            approved.preview.profile_counts,
            (("future_mesh_profile", 2),),
        )

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )


if __name__ == "__main__":
    unittest.main()
