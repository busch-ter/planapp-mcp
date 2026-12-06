import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace

from cisei_scenario_sdk.nodes_compiler import (
    CompilationReport,
    NodesCompiler,
    inventory_sha256,
)

from cisei_scenario_sdk.notebook_app.provenance import (
    update_preparation_report,
)


class NodesProvenanceTests(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.project = Path(self.temporary.name)
        (self.project / "data").mkdir()

        self.nodes = self.project / "nodes.csv"

        self.nodes.write_bytes(b"inventory-original\n")

        self.state = SimpleNamespace(
            nodes_path=self.nodes,
            preparation_report=None,
            inventory_sha256=None,
            inventory_provenance=None,
        )

    def report(
        self,
        strategy="copel_adapter",
        written=1033,
        validated=1033,
        sources=("data/source.csv",),
    ):
        return CompilationReport(
            output_path=str(self.nodes),
            selected_sources=sources,
            rows_written=written,
            strategy=strategy,
            assessments=(),
            rows_validated=validated,
            inventory_sha256=inventory_sha256(self.nodes),
        )

    def apply(self, report):
        return update_preparation_report(
            self.state,
            report,
        )

    def test_PV01_deterministic_compilation(self):
        result = self.apply(self.report())

        self.assertEqual(
            result["inventory_origin"],
            "deterministic_compilation",
        )

        self.assertEqual(
            result["original_strategy"],
            "copel_adapter",
        )

        self.assertEqual(result["rows_written"], 1033)
        self.assertEqual(result["rows_validated"], 1033)
        self.assertTrue(result["report_matches_inventory"])

        self.assertEqual(
            result["assessment_scope"],
            "generic_canonical_sources",
        )

    def test_PV02_copel_origin_preserved(self):
        self.apply(self.report())

        result = self.apply(
            self.report(
                strategy="validated_existing",
                written=0,
                sources=("nodes.csv",),
            )
        )

        self.assertEqual(
            result["original_strategy"],
            "copel_adapter",
        )

        self.assertEqual(
            result["original_selected_sources"],
            ["data/source.csv"],
        )

        self.assertEqual(result["rows_written"], 0)
        self.assertEqual(result["rows_validated"], 1033)
        self.assertEqual(result["original_rows_written"], 1033)

    def test_PV03_existing_unknown_origin(self):
        result = self.apply(
            self.report(
                strategy="validated_existing",
                written=0,
                sources=("nodes.csv",),
            )
        )

        self.assertEqual(result["inventory_origin"], "unknown")
        self.assertIsNone(result["original_strategy"])
        self.assertEqual(result["rows_written"], 0)

    def test_PV04_external_replacement(self):
        self.apply(self.report())

        self.nodes.write_bytes(b"replacement\n")

        result = self.apply(
            self.report(
                strategy="validated_existing",
                written=0,
                validated=2,
                sources=("nodes.csv",),
            )
        )

        self.assertEqual(result["inventory_origin"], "unknown")
        self.assertIsNone(result["original_strategy"])
        self.assertEqual(result["rows_validated"], 2)

    def test_PV05_stale_report_rejected(self):
        original = self.report()

        self.apply(original)

        self.nodes.write_bytes(b"replacement\n")

        result = self.apply(original)

        self.assertFalse(result["report_matches_inventory"])

        self.assertEqual(
            result["strategy"],
            "stale_or_unverified_report",
        )

        self.assertEqual(result["inventory_origin"], "unknown")
        self.assertEqual(result["rows_written"], 0)
        self.assertIsNone(result["rows_validated"])
        self.assertEqual(result["selected_sources"], [])

    def test_PV06_repeated_report(self):
        report = self.report()

        first = self.apply(report)
        second = self.apply(report)

        self.assertEqual(first["rows_written"], 1033)
        self.assertEqual(second["rows_written"], 0)

        self.assertEqual(
            second["strategy"],
            "validated_existing",
        )

        self.assertEqual(
            second["original_strategy"],
            "copel_adapter",
        )

        self.assertEqual(
            second["original_rows_written"],
            1033,
        )

    def test_PV07_ai_assisted_origin(self):
        sources = (
            "data/cadastro.csv",
            "data/localizacao.csv",
            "data/instalacoes.csv",
        )

        report = self.report(
            strategy="ai_approved_mapping",
            written=4,
            validated=4,
            sources=sources,
        )

        result = self.apply(report)

        self.assertEqual(
            result["inventory_origin"],
            "ai_assisted_compilation",
        )

        self.assertEqual(
            result["original_selected_sources"],
            list(sources),
        )

        self.assertEqual(result["rows_written"], 4)

        reused = self.apply(report)

        self.assertEqual(reused["rows_written"], 0)

        self.assertEqual(
            reused["inventory_origin"],
            "ai_assisted_compilation",
        )

    def test_PV08_provided_records(self):
        result = self.apply(
            self.report(
                strategy="provided_records",
                written=1,
                validated=1,
                sources=(),
            )
        )

        self.assertEqual(
            result["inventory_origin"],
            "provided_records",
        )

    def test_PV09_removed_inventory(self):
        original = self.report()

        self.apply(original)

        self.nodes.unlink()

        result = self.apply(original)

        self.assertIsNone(result["inventory_sha256"])
        self.assertFalse(result["report_matches_inventory"])
        self.assertEqual(result["inventory_origin"], "unknown")
        self.assertEqual(result["rows_written"], 0)

    def test_PV10_project_isolation(self):
        report = self.report()

        self.apply(report)

        other = self.project / "other_project"
        other.mkdir()

        other_nodes = other / "nodes.csv"

        other_nodes.write_bytes(self.nodes.read_bytes())

        other_state = SimpleNamespace(
            nodes_path=other_nodes,
            preparation_report=None,
            inventory_sha256=None,
            inventory_provenance=None,
        )

        result = update_preparation_report(
            other_state,
            report,
        )

        self.assertFalse(result["report_matches_inventory"])
        self.assertEqual(result["inventory_origin"], "unknown")

    def compile_real_inventory(self):
        self.nodes.unlink()

        compiler = NodesCompiler(self.project)

        compiler.compile([
            {
                "site_id": "0001",
                "device_profile": "lorawan_meter",
                "kind": "leaf",
                "lat": "-28.7",
                "lon": "-49.5",
                "x": "",
                "y": "",
                "mount_height_m": "7.0",
                "connected": "FALSE",
                "can_route": "FALSE",
                "rank": "inf",
            }
        ])

        return compiler

    def test_PV11_real_compilation_digest(self):
        compiler = self.compile_real_inventory()

        report = compiler.last_report

        self.assertEqual(
            report.inventory_sha256,
            inventory_sha256(self.nodes),
        )

        self.assertEqual(report.rows_written, 1)
        self.assertEqual(report.rows_validated, 1)

        rows = compiler.read_csv(self.nodes)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["site_id"], "0001")
        self.assertEqual(rows[0]["rank"], "inf")

    def test_PV12_real_inventory_reuse(self):
        compiler = self.compile_real_inventory()

        self.apply(compiler.last_report)

        before = self.nodes.read_bytes()

        another_compiler = NodesCompiler(self.project)

        another_compiler.prepare_output(
            overwrite_existing=False
        )

        report = another_compiler.last_report

        self.assertEqual(
            report.strategy,
            "validated_existing",
        )

        self.assertEqual(report.rows_written, 0)
        self.assertEqual(report.rows_validated, 1)

        self.assertEqual(
            report.inventory_sha256,
            inventory_sha256(self.nodes),
        )

        result = self.apply(report)

        self.assertEqual(
            result["original_strategy"],
            "provided_records",
        )

        self.assertEqual(self.nodes.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
