import json
import tempfile
import unittest

from pathlib import Path

from cisei_scenario_sdk.project_planner import (
    METADATA_FILE,
    ProjectPlannerError,
    validate_planner,
    load_project_planner,
    resolve_project_planner,
    save_project_planner,
)


class TestProjectPlanner(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.project = Path(self.tmp.name)
        self.metadata = self.project / METADATA_FILE
        self.scenario = self.project / "scenario.toml"

    def write_metadata(self, data):
        self.metadata.write_text(
            json.dumps(data),
            encoding="utf-8",
        )

    def write_mesh(self):
        self.scenario.write_text(
            '[scenario]\n'
            'working_crs = "EPSG:31982"\n'
            '[mesh]\n'
            'max_repeaters = 5\n',
            encoding="utf-8",
        )

    def write_conventional(self):
        self.scenario.write_text(
            '[scenario]\n'
            'working_crs = "EPSG:31982"\n',
            encoding="utf-8",
        )

    def test_PP01_valid_planners(self):
        for planner in (None, "cell", "graph", "mesh"):
            with self.subTest(planner=planner):
                self.assertEqual(
                    validate_planner(planner),
                    planner,
                )

    def test_PP02_invalid_planners(self):
        for planner in (
            "",
            "Mesh",
            "MESH",
            " mesh ",
            "lte",
            "lorawan",
            "wisun",
            "fhss",
            True,
            1,
            [],
            {},
        ):
            with self.subTest(planner=planner):
                with self.assertRaises(ProjectPlannerError):
                    validate_planner(planner)

    def test_PP03_unspecified_project(self):
        self.assertIsNone(
            load_project_planner(self.project)
        )

        self.assertIsNone(
            resolve_project_planner(self.project)
        )

        self.assertFalse(self.metadata.exists())

    def test_PP04_explicit_selection_without_publication(self):
        for planner in ("cell", "graph", "mesh"):
            with self.subTest(planner=planner):
                self.assertEqual(
                    resolve_project_planner(
                        self.project,
                        requested=planner,
                    ),
                    planner,
                )

        self.assertFalse(self.metadata.exists())

    def test_PP05_persist_mesh(self):
        path = save_project_planner(
            self.project,
            "mesh",
        )

        self.assertEqual(path, self.metadata)

        self.assertEqual(
            json.loads(path.read_text()),
            {
                "schema_version": 1,
                "planner": "mesh",
            },
        )

    def test_PP06_reopen_unfinished_mesh(self):
        save_project_planner(self.project, "mesh")

        self.assertFalse(self.scenario.exists())

        self.assertEqual(
            resolve_project_planner(self.project),
            "mesh",
        )

    def test_PP07_persist_cell(self):
        save_project_planner(self.project, "cell")

        self.assertEqual(
            load_project_planner(self.project),
            "cell",
        )

    def test_PP08_persist_graph(self):
        save_project_planner(self.project, "graph")

        self.assertEqual(
            load_project_planner(self.project),
            "graph",
        )

    def test_PP09_legacy_mesh(self):
        self.write_mesh()

        self.assertEqual(
            resolve_project_planner(self.project),
            "mesh",
        )

        self.assertFalse(self.metadata.exists())

    def test_PP10_legacy_conventional(self):
        self.write_conventional()

        self.assertIsNone(
            resolve_project_planner(self.project)
        )

        self.assertFalse(self.metadata.exists())

    def test_PP11_mesh_metadata_and_mesh_toml(self):
        self.write_mesh()

        save_project_planner(self.project, "mesh")

        self.assertEqual(
            resolve_project_planner(self.project),
            "mesh",
        )

    def test_PP12_cell_metadata_and_conventional_toml(self):
        self.write_conventional()

        save_project_planner(self.project, "cell")

        self.assertEqual(
            resolve_project_planner(self.project),
            "cell",
        )

    def test_PP13_graph_metadata_and_conventional_toml(self):
        self.write_conventional()

        save_project_planner(self.project, "graph")

        self.assertEqual(
            resolve_project_planner(self.project),
            "graph",
        )

    def test_PP14_mesh_metadata_conflicts_with_toml(self):
        save_project_planner(self.project, "mesh")

        self.write_conventional()

        with self.assertRaises(ProjectPlannerError):
            resolve_project_planner(self.project)

    def test_PP15_conventional_metadata_conflicts_with_mesh(self):
        save_project_planner(self.project, "cell")

        self.write_mesh()

        with self.assertRaises(ProjectPlannerError):
            resolve_project_planner(self.project)

    def test_PP16_requested_planner_conflict(self):
        save_project_planner(self.project, "mesh")

        with self.assertRaises(ProjectPlannerError):
            resolve_project_planner(
                self.project,
                requested="graph",
            )

    def test_PP17_no_implicit_migration(self):
        save_project_planner(self.project, "mesh")

        before = self.metadata.read_bytes()

        with self.assertRaises(ProjectPlannerError):
            save_project_planner(self.project, "cell")

        self.assertEqual(
            self.metadata.read_bytes(),
            before,
        )

    def test_PP18_idempotent_publication(self):
        save_project_planner(self.project, "mesh")

        before = self.metadata.stat()
        content = self.metadata.read_bytes()

        save_project_planner(self.project, "mesh")

        after = self.metadata.stat()

        self.assertEqual(before.st_ino, after.st_ino)
        self.assertEqual(before.st_mtime_ns, after.st_mtime_ns)
        self.assertEqual(content, self.metadata.read_bytes())

    def test_PP19_invalid_json(self):
        self.metadata.write_text(
            '{"planner":',
            encoding="utf-8",
        )

        with self.assertRaises(ProjectPlannerError):
            load_project_planner(self.project)

    def test_PP20_duplicate_metadata_keys(self):
        self.metadata.write_text(
            '{"schema_version":1,'
            '"planner":"mesh","planner":"cell"}',
            encoding="utf-8",
        )

        with self.assertRaises(ProjectPlannerError):
            load_project_planner(self.project)

    def test_PP21_invalid_metadata_structure(self):
        for data in (
            [],
            {},
            {"planner": "mesh"},
            {
                "schema_version": 1,
                "planner": "mesh",
                "unexpected": True,
            },
        ):
            with self.subTest(data=data):
                self.write_metadata(data)

                with self.assertRaises(ProjectPlannerError):
                    load_project_planner(self.project)

    def test_PP22_invalid_schema_version(self):
        for version in (0, 2, True, "1", 1.0):
            with self.subTest(version=version):
                self.write_metadata({
                    "schema_version": version,
                    "planner": "mesh",
                })

                with self.assertRaises(ProjectPlannerError):
                    load_project_planner(self.project)

    def test_PP23_null_persisted_planner(self):
        self.write_metadata({
            "schema_version": 1,
            "planner": None,
        })

        with self.assertRaises(ProjectPlannerError):
            load_project_planner(self.project)

    def test_PP24_null_publication(self):
        with self.assertRaises(ProjectPlannerError):
            save_project_planner(self.project, None)

        self.assertFalse(self.metadata.exists())

    def test_PP25_metadata_symlink(self):
        target = self.project / "external.json"

        target.write_text(
            '{"schema_version":1,"planner":"mesh"}',
            encoding="utf-8",
        )

        self.metadata.symlink_to(target)

        with self.assertRaises(ProjectPlannerError):
            load_project_planner(self.project)

        with self.assertRaises(ProjectPlannerError):
            save_project_planner(self.project, "mesh")

    def test_PP26_scenario_symlink(self):
        target = self.project / "external.toml"

        target.write_text(
            "[mesh]\n",
            encoding="utf-8",
        )

        self.scenario.symlink_to(target)

        with self.assertRaises(ProjectPlannerError):
            resolve_project_planner(self.project)

    def test_PP27_invalid_toml(self):
        self.scenario.write_text(
            "[mesh",
            encoding="utf-8",
        )

        with self.assertRaises(ProjectPlannerError):
            resolve_project_planner(self.project)

    def test_PP28_invalid_mesh_section(self):
        self.scenario.write_text(
            'mesh = "invalid"\n',
            encoding="utf-8",
        )

        with self.assertRaises(ProjectPlannerError):
            resolve_project_planner(self.project)

    def test_PP29_pending_nodes_transaction(self):
        (self.project / ".nodes_transaction").mkdir()

        with self.assertRaises(ProjectPlannerError):
            save_project_planner(self.project, "mesh")

        self.assertFalse(self.metadata.exists())

    def test_PP30_pending_scenario_transaction(self):
        (self.project / ".scenario_transaction").mkdir()

        with self.assertRaises(ProjectPlannerError):
            save_project_planner(self.project, "mesh")

        self.assertFalse(self.metadata.exists())

    def test_PP31_preserve_existing_artifacts(self):
        self.write_mesh()

        nodes = self.project / "nodes.csv"
        poles = self.project / "poles.csv"

        nodes.write_bytes(b"original nodes\n")
        poles.write_bytes(b"original poles\n")

        paths = (nodes, poles, self.scenario)

        before = {
            path: path.read_bytes()
            for path in paths
        }

        save_project_planner(self.project, "mesh")

        after = {
            path: path.read_bytes()
            for path in paths
        }

        self.assertEqual(before, after)

    def test_PP32_no_residual_temporary_files(self):
        save_project_planner(self.project, "mesh")

        self.assertEqual(
            list(self.project.glob(".cisei_project_*.tmp")),
            [],
        )


if __name__ == "__main__":
    unittest.main()
