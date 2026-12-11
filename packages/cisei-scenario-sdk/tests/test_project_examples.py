"""Testes da distribuicao dos exemplos didaticos."""

import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files
from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.project_examples import (
    SUPPORTED_EXAMPLE_TECHNOLOGIES,
    selected_technologies,
    example_filenames,
    install_project_examples,
)


MODULE = "cisei_scenario_sdk.project_examples"


class ProjectExamplesTests(unittest.TestCase):

    def setUp(self):

        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.root = Path(self.temporary.name)
        self.project = self.root / "project"

        self.project.mkdir()

        self.data = self.project / "data"
        self.data.mkdir()

        self.resources = files(
            "cisei_scenario_sdk"
        ).joinpath("resources", "examples")

    def assert_no_staging(self):

        self.assertEqual(
            list(
                self.project.glob(
                    ".examples_staging.*"
                )
            ),
            [],
        )

    def assert_documents(self, technologies, published):

        expected = set()

        for tech in technologies:

            for filename in example_filenames(tech):

                target = (
                    self.project
                    / "examples"
                    / tech
                    / filename
                )

                original = self.resources.joinpath(
                    tech,
                    filename,
                )

                self.assertTrue(target.is_file())

                self.assertEqual(
                    target.read_bytes(),
                    original.read_bytes(),
                )

                expected.add(target)

        self.assertEqual(set(published), expected)

        self.assertEqual(
            set(
                (self.project / "examples").rglob(
                    "*.pdf"
                )
            ),
            expected,
        )

        self.assertEqual(
            {
                item.name
                for item in (
                    self.project / "examples"
                ).iterdir()
            },
            set(technologies),
        )

        self.assert_no_staging()

    def test_supported_technologies(self):

        self.assertEqual(
            set(SUPPORTED_EXAMPLE_TECHNOLOGIES),
            {"lte", "lorawan", "wisun", "fhss"},
        )

    def test_no_selection(self):

        self.assertEqual(
            selected_technologies(None),
            SUPPORTED_EXAMPLE_TECHNOLOGIES,
        )

    def test_explicit_selection(self):

        for tech in SUPPORTED_EXAMPLE_TECHNOLOGIES:

            with self.subTest(technology=tech):

                self.assertEqual(
                    selected_technologies(tech),
                    (tech,),
                )

    def test_invalid_selection(self):

        for value in (
            "",
            "dts",
            "LTE",
            "unknown",
            "../lte",
            123,
            [],
            {},
        ):

            with self.subTest(value=value):

                with self.assertRaises(ValueError):

                    install_project_examples(
                        self.project,
                        value,
                    )

                self.assertFalse(
                    (self.project / "examples").exists()
                )

    def test_install_lte(self):

        published = install_project_examples(
            self.project,
            "lte",
        )

        self.assert_documents(("lte",), published)

    def test_install_lorawan(self):

        published = install_project_examples(
            self.project,
            "lorawan",
        )

        self.assert_documents(("lorawan",), published)

    def test_install_wisun(self):

        published = install_project_examples(
            self.project,
            "wisun",
        )

        self.assert_documents(("wisun",), published)

    def test_install_fhss(self):

        published = install_project_examples(
            self.project,
            "fhss",
        )

        self.assert_documents(("fhss",), published)

    def test_install_all(self):

        published = install_project_examples(
            self.project
        )

        self.assertEqual(len(published), 8)

        self.assert_documents(
            SUPPORTED_EXAMPLE_TECHNOLOGIES,
            published,
        )

    def test_existing_examples_preserved(self):

        destination = self.project / "examples"
        destination.mkdir()

        sentinel = destination / "original.txt"
        sentinel.write_bytes(b"preserve me")

        with self.assertRaises(FileExistsError):

            install_project_examples(
                self.project,
                "lte",
            )

        self.assertEqual(
            sentinel.read_bytes(),
            b"preserve me",
        )

        self.assertEqual(
            list(destination.iterdir()),
            [sentinel],
        )

        self.assert_no_staging()

    def test_existing_empty_examples_preserved(self):

        destination = self.project / "examples"
        destination.mkdir()

        with self.assertRaises(FileExistsError):

            install_project_examples(self.project)

        self.assertTrue(destination.is_dir())
        self.assertEqual(list(destination.iterdir()), [])

    def test_existing_file_preserved(self):

        destination = self.project / "examples"
        destination.write_bytes(b"original")

        with self.assertRaises(FileExistsError):

            install_project_examples(self.project)

        self.assertEqual(
            destination.read_bytes(),
            b"original",
        )

    def test_destination_symlink_rejected(self):

        external = self.root / "external"
        external.mkdir()

        sentinel = external / "original.txt"
        sentinel.write_bytes(b"original")

        destination = self.project / "examples"
        destination.symlink_to(
            external,
            target_is_directory=True,
        )

        with self.assertRaises(FileExistsError):

            install_project_examples(self.project)

        self.assertTrue(destination.is_symlink())

        self.assertEqual(
            sentinel.read_bytes(),
            b"original",
        )

        self.assertEqual(
            list(external.iterdir()),
            [sentinel],
        )

    def test_dangling_symlink_rejected(self):

        destination = self.project / "examples"
        missing = self.root / "missing"

        destination.symlink_to(missing)

        with self.assertRaises(FileExistsError):

            install_project_examples(self.project)

        self.assertTrue(destination.is_symlink())
        self.assertFalse(missing.exists())

    def test_project_symlink_rejected(self):

        alias = self.root / "alias"

        alias.symlink_to(
            self.project,
            target_is_directory=True,
        )

        with self.assertRaises(ValueError):

            install_project_examples(alias)

        self.assertFalse(
            (self.project / "examples").exists()
        )

    def test_missing_project_rejected(self):

        missing = self.root / "missing_project"

        with self.assertRaises(ValueError):

            install_project_examples(missing)

        self.assertFalse(missing.exists())

    def test_project_files_preserved(self):

        originals = {
            self.data / "source.csv": b"source",
            self.project / "nodes.csv": b"nodes",
            self.project / "scenario.toml": b"scenario",
            self.project / "result.json": b"result",
            self.project / "nodes_inventory.json": b"inventory",
        }

        for path, content in originals.items():
            path.write_bytes(content)

        install_project_examples(
            self.project,
            "lte",
        )

        for path, content in originals.items():

            self.assertEqual(
                path.read_bytes(),
                content,
            )

    def test_missing_resource(self):

        fake_package = self.root / "fake_package"
        fake_package.mkdir()

        with patch(
            MODULE + ".files",
            return_value=fake_package,
        ):

            with self.assertRaises(FileNotFoundError):

                install_project_examples(
                    self.project,
                    "lte",
                )

        self.assertFalse(
            (self.project / "examples").exists()
        )

        self.assert_no_staging()

    def test_invalid_pdf(self):

        fake_package = self.root / "fake_package"

        directory = (
            fake_package
            / "resources"
            / "examples"
            / "lte"
        )

        directory.mkdir(parents=True)

        for filename in example_filenames("lte"):

            (directory / filename).write_bytes(
                b"not a PDF"
            )

        with patch(
            MODULE + ".files",
            return_value=fake_package,
        ):

            with self.assertRaises(ValueError):

                install_project_examples(
                    self.project,
                    "lte",
                )

        self.assertFalse(
            (self.project / "examples").exists()
        )

        self.assert_no_staging()

    def test_publication_failure_cleanup(self):

        with patch(
            MODULE + ".Path.rename",
            side_effect=OSError("simulated failure"),
        ):

            with self.assertRaises(OSError):

                install_project_examples(
                    self.project,
                    "lte",
                )

        self.assertFalse(
            (self.project / "examples").exists()
        )

        self.assertTrue(self.data.is_dir())
        self.assert_no_staging()

    def test_concurrent_installation(self):

        def install(tech):

            try:

                install_project_examples(
                    self.project,
                    tech,
                )

                return ("success", tech)

            except FileExistsError:

                return ("exists", tech)

        with ThreadPoolExecutor(max_workers=2) as pool:

            results = list(
                pool.map(
                    install,
                    ("lte", "lorawan"),
                )
            )

        self.assertEqual(
            sorted(status for status, _ in results),
            ["exists", "success"],
        )

        winner = next(
            tech
            for status, tech in results
            if status == "success"
        )

        published = tuple(
            (self.project / "examples").rglob(
                "*.pdf"
            )
        )

        self.assert_documents(
            (winner,),
            published,
        )

    def test_repeated_installation(self):

        published = install_project_examples(
            self.project,
            "wisun",
        )

        before = {
            path: path.read_bytes()
            for path in published
        }

        with self.assertRaises(FileExistsError):

            install_project_examples(
                self.project,
                "fhss",
            )

        for path, content in before.items():

            self.assertEqual(
                path.read_bytes(),
                content,
            )

        self.assertFalse(
            (
                self.project
                / "examples"
                / "fhss"
            ).exists()
        )

        self.assert_no_staging()


if __name__ == "__main__":
    unittest.main()
