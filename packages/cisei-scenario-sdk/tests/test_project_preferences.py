import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.project_planner import (
    METADATA_FILE,
    ProjectPlannerError,
    load_project_preferences,
    load_project_planner,
    load_project_technology,
    resolve_project_technology,
    save_project_preferences,
    save_project_planner,
    save_project_technology,
)


class TestProjectPreferences(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        self.metadata = self.project / METADATA_FILE

    def read_metadata(self):
        return json.loads(self.metadata.read_text())

    def write_metadata(self, data):
        self.metadata.write_text(
            json.dumps(data), encoding="utf-8"
        )

    def test_PF01_missing_preferences(self):
        self.assertEqual(
            load_project_preferences(self.project),
            {
                "planner": None,
                "preferred_technology": None,
            },
        )
        self.assertFalse(self.metadata.exists())

    def test_PF02_legacy_v1_without_migration(self):
        save_project_planner(self.project, "mesh")
        before = self.metadata.read_bytes()

        self.assertEqual(
            load_project_planner(self.project), "mesh"
        )
        self.assertIsNone(
            load_project_technology(self.project)
        )
        self.assertEqual(
            self.metadata.read_bytes(), before
        )
        self.assertEqual(
            self.read_metadata()["schema_version"], 1
        )

    def test_PF03_save_both_preferences(self):
        save_project_preferences(
            self.project,
            planner="mesh",
            preferred_technology="wisun",
        )
        self.assertEqual(
            self.read_metadata(),
            {
                "schema_version": 2,
                "planner": "mesh",
                "preferred_technology": "wisun",
            },
        )

    def test_PF04_save_technology_only(self):
        save_project_technology(self.project, "lte")

        self.assertIsNone(
            load_project_planner(self.project)
        )
        self.assertEqual(
            load_project_technology(self.project), "lte"
        )
        self.assertEqual(
            self.read_metadata()["schema_version"], 2
        )

    def test_PF05_upgrade_v1_preserving_planner(self):
        save_project_planner(self.project, "mesh")
        save_project_technology(self.project, "wisun")

        self.assertEqual(
            self.read_metadata(),
            {
                "schema_version": 2,
                "planner": "mesh",
                "preferred_technology": "wisun",
            },
        )

    def test_PF06_add_planner_preserving_technology(self):
        save_project_technology(self.project, "lorawan")
        save_project_planner(self.project, "graph")

        self.assertEqual(
            load_project_preferences(self.project),
            {
                "planner": "graph",
                "preferred_technology": "lorawan",
            },
        )

    def test_PF07_supported_technologies(self):
        for technology in ("lte", "lorawan", "wisun", "fhss"):
            with self.subTest(technology=technology):
                project = self.project / technology
                project.mkdir()
                save_project_technology(project, technology)

                self.assertEqual(
                    load_project_technology(project),
                    technology,
                )

    def test_PF08_invalid_technologies(self):
        for technology in (
            "", "LTE", "mesh", "all", True, 1, [], {},
        ):
            with self.subTest(technology=technology):
                with self.assertRaises(ProjectPlannerError):
                    save_project_technology(
                        self.project, technology
                    )
        self.assertFalse(self.metadata.exists())

    def test_PF09_resolve_persisted_technology(self):
        save_project_technology(self.project, "fhss")

        self.assertEqual(
            resolve_project_technology(self.project),
            "fhss",
        )

    def test_PF10_resolve_without_publication(self):
        self.assertEqual(
            resolve_project_technology(
                self.project, requested="wisun"
            ),
            "wisun",
        )
        self.assertFalse(self.metadata.exists())

    def test_PF11_technology_conflict(self):
        save_project_technology(self.project, "lte")
        before = self.metadata.read_bytes()

        with self.assertRaises(ProjectPlannerError):
            save_project_technology(self.project, "wisun")

        self.assertEqual(
            self.metadata.read_bytes(), before
        )

    def test_PF12_planner_conflict_preserves_metadata(self):
        save_project_preferences(
            self.project,
            planner="mesh",
            preferred_technology="wisun",
        )
        before = self.metadata.read_bytes()

        with self.assertRaises(ProjectPlannerError):
            save_project_planner(self.project, "cell")

        self.assertEqual(
            self.metadata.read_bytes(), before
        )

    def test_PF13_idempotent_publication(self):
        save_project_preferences(
            self.project,
            planner="mesh",
            preferred_technology="wisun",
        )

        before = self.metadata.stat()
        content = self.metadata.read_bytes()

        save_project_preferences(
            self.project,
            planner="mesh",
            preferred_technology="wisun",
        )

        after = self.metadata.stat()

        self.assertEqual(before.st_ino, after.st_ino)
        self.assertEqual(
            before.st_mtime_ns, after.st_mtime_ns
        )
        self.assertEqual(
            self.metadata.read_bytes(), content
        )

    def test_PF14_no_empty_publication(self):
        with self.assertRaises(ProjectPlannerError):
            save_project_preferences(self.project)

        self.assertFalse(self.metadata.exists())

    def test_PF15_invalid_v2_metadata(self):
        invalid = (
            {
                "schema_version": 2,
                "planner": "mesh",
            },
            {
                "schema_version": 2,
                "planner": None,
                "preferred_technology": None,
            },
            {
                "schema_version": 2,
                "planner": "mesh",
                "preferred_technology": "invalid",
            },
            {
                "schema_version": 2,
                "planner": "invalid",
                "preferred_technology": "wisun",
            },
            {
                "schema_version": 2,
                "planner": "mesh",
                "preferred_technology": "wisun",
                "unexpected": True,
            },
        )

        for data in invalid:
            with self.subTest(data=data):
                self.write_metadata(data)
                with self.assertRaises(ProjectPlannerError):
                    load_project_preferences(self.project)

    def test_PF16_pending_transactions(self):
        save_project_planner(self.project, "mesh")
        before = self.metadata.read_bytes()

        for name in (
            ".nodes_transaction",
            ".scenario_transaction",
            ".poles_transaction",
        ):
            with self.subTest(transaction=name):
                journal = self.project / name
                journal.mkdir()
                try:
                    with self.assertRaises(ProjectPlannerError):
                        save_project_technology(
                            self.project, "wisun"
                        )
                    self.assertEqual(
                        self.metadata.read_bytes(), before
                    )
                finally:
                    journal.rmdir()

    def test_PF17_preserve_original_artifacts(self):
        files = {
            "nodes.csv": b"original nodes",
            "poles.csv": b"original poles",
            "scenario.toml": b"[mesh]\nmax_repeaters = 5\n",
        }

        for name, content in files.items():
            (self.project / name).write_bytes(content)

        save_project_preferences(
            self.project,
            planner="mesh",
            preferred_technology="wisun",
        )

        for name, content in files.items():
            self.assertEqual(
                (self.project / name).read_bytes(),
                content,
            )

    def test_PF18_failed_update_preserves_metadata(self):
        save_project_planner(self.project, "mesh")
        before = self.metadata.read_bytes()

        with patch(
            "cisei_scenario_sdk.project_planner.os.replace",
            side_effect=OSError("simulated failure"),
        ):
            with self.assertRaises(OSError):
                save_project_technology(
                    self.project, "wisun"
                )

        self.assertEqual(
            self.metadata.read_bytes(), before
        )
        self.assertEqual(
            list(self.project.glob(".cisei_project_*.tmp")),
            [],
        )

    def test_PF19_metadata_symlink(self):
        external = self.project / "external.json"
        external.write_bytes(b"original")
        self.metadata.symlink_to(external)

        with self.assertRaises(ProjectPlannerError):
            save_project_technology(self.project, "wisun")

        self.assertEqual(
            external.read_bytes(), b"original"
        )

    def test_PF20_no_residual_temporary_files(self):
        save_project_planner(self.project, "mesh")
        save_project_technology(self.project, "wisun")

        self.assertEqual(
            list(self.project.glob(".cisei_project_*.tmp")),
            [],
        )


if __name__ == "__main__":
    unittest.main()
