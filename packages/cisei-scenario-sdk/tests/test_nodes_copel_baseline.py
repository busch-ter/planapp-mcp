import csv
import hashlib
import shutil
import tempfile
import unittest

from collections import Counter
from pathlib import Path

import cisei_scenario_sdk

from cisei_scenario_sdk.nodes_compiler import NodesCompiler


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def snapshot_files(root):
    return {
        str(path.relative_to(root)): sha256(path)
        for path in root.rglob("*")
        if path.is_file()
    }


def read_rows(path):
    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as f:
        return list(csv.DictReader(f))


class CopelBaselineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.project = Path(self.temp.name)

        self.fixture = (
            Path(cisei_scenario_sdk.__file__).parent
            / "resources"
            / "examples"
            / "copel_palmeira"
        )

        self.assertTrue(self.fixture.is_dir())

        self.reference = (
            self.fixture / "nodes_generated.csv"
        )

        self.assertTrue(self.reference.is_file())

        shutil.copytree(
            self.fixture / "data",
            self.project / "data",
        )

        shutil.copy2(
            self.fixture / "nodes_config.toml",
            self.project / "nodes_config.toml",
        )

        self.output = self.project / "nodes.csv"

    def test_NC04_compile_real_copel_sources(self):

        before_data = snapshot_files(
            self.project / "data"
        )

        before_config = sha256(
            self.project / "nodes_config.toml"
        )

        before_reference = sha256(self.reference)

        self.assertEqual(len(before_data), 3)
        self.assertFalse(self.output.exists())

        compiler = NodesCompiler(self.project)

        compiler.prepare_output()

        self.assertTrue(self.output.is_file())

        compiler.read_csv(self.output)

        generated = read_rows(self.output)
        expected = read_rows(self.reference)

        self.assertGreater(len(generated), 0)

        print("\n===== RESULTADO COPEL =====")

        print("Registros gerados:", len(generated))
        print("Registros de referencia:", len(expected))

        print(
            "Perfis:",
            dict(Counter(
                row["device_profile"]
                for row in generated
            )),
        )

        print(
            "Tipos:",
            dict(Counter(
                row["kind"]
                for row in generated
            )),
        )

        self.assertEqual(
            len(generated),
            len(expected),
        )

        actual_by_id = {
            row["site_id"]: row
            for row in generated
        }

        expected_by_id = {
            row["site_id"]: row
            for row in expected
        }

        self.assertEqual(
            len(actual_by_id),
            len(generated),
        )

        self.assertEqual(
            len(expected_by_id),
            len(expected),
        )

        self.assertEqual(
            set(actual_by_id),
            set(expected_by_id),
        )

        text_fields = (
            "site_id",
            "device_profile",
            "kind",
        )

        numeric_fields = (
            "lat",
            "lon",
            "x",
            "y",
            "mount_height_m",
            "rank",
        )

        boolean_fields = (
            "connected",
            "can_route",
        )

        for site_id, actual in actual_by_id.items():

            reference = expected_by_id[site_id]

            for field in text_fields:
                self.assertEqual(
                    actual[field],
                    reference[field],
                    f"{site_id}: {field}",
                )

            for field in boolean_fields:
                self.assertEqual(
                    actual[field].strip().lower(),
                    reference[field].strip().lower(),
                    f"{site_id}: {field}",
                )

            for field in numeric_fields:

                a = actual[field].strip()
                b = reference[field].strip()

                if not a or not b:
                    self.assertEqual(
                        a,
                        b,
                        f"{site_id}: {field}",
                    )
                else:
                    self.assertAlmostEqual(
                        float(a),
                        float(b),
                        places=7,
                        msg=f"{site_id}: {field}",
                    )

        self.assertEqual(
            snapshot_files(self.project / "data"),
            before_data,
        )

        self.assertEqual(
            sha256(self.project / "nodes_config.toml"),
            before_config,
        )

        self.assertEqual(
            sha256(self.reference),
            before_reference,
        )

        before_output = sha256(self.output)

        compiler.prepare_output()

        self.assertEqual(
            sha256(self.output),
            before_output,
        )

        print("OK: registros equivalentes")
        print("OK: arquivos originais preservados")
        print("OK: configuracao preservada")
        print("OK: reutilizacao do nodes.csv")


if __name__ == "__main__":
    unittest.main(verbosity=2)
