"""Integration tests for transactional scenario generation."""

import csv
import hashlib
import io
import multiprocessing
import tempfile
import unittest
from cisei_scenario_sdk.i18n import Translator

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from contextlib import redirect_stdout

from cisei_scenario_sdk.notebook_app import workflow

from cisei_scenario_sdk.nodes_compiler import NodesCompiler

from cisei_scenario_sdk.nodes_transaction import _locked

from cisei_scenario_sdk import scenario_transaction as tx

from test_scenario_transaction import INVENTORY, SCENARIO


def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def acquire_lock(root, started, acquired):
    started.set()

    with _locked(Path(root)):
        acquired.set()


class ScenarioGenerationTransactionTests(unittest.TestCase):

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
        self.original_hash = digest(self.nodes)

        self.data = self.root / "data"
        self.data.mkdir()

        self.source = self.data / "original.csv"
        self.source.write_bytes(b"original source")

        self.config = self.root / "nodes_config.toml"
        self.config.write_bytes(b"# original config\n")

        self.state = SimpleNamespace(
            project_root=self.root,
            nodes_path=self.nodes,
            scenario_path=self.scenario,
            compiler=NodesCompiler(self.root),
            agent=SimpleNamespace(
                scenario=SimpleNamespace(
                    generate_toml=Mock(
                        return_value=SCENARIO
                    )
                )
            ),
            inventory_sha256=self.original_hash,
            inventory_provenance={
                "inventory_origin": "ai_assisted_compilation",
                "original_strategy": "ai_approved_mapping",
                "original_selected_sources": [
                    "data/original.csv"
                ],
                "original_rows_written": 4,
            },
            preparation_report=None,
        )

        self.status = {
            "nodes_ready": True,
            "phase": "SCENARIO",
            "valid": True,
            "complete": True,
            "confirmed": True,
        }

        self.local_calls = []
        self.sdk_calls = []

    def read_rows(self, path):
        with path.open(
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            return list(csv.DictReader(handle))

    def assert_resolved(self, path):
        rows = self.read_rows(path)

        self.assertEqual(len(rows), 4)

        for row in rows:
            self.assertTrue(row["x"])
            self.assertTrue(row["y"])
            self.assertEqual(row["rank"], "inf")

    def local_validation(self, state, text, *, translator):
        self.assertIsInstance(translator, Translator)
        self.local_calls.append(
            state.project_root
        )

        rows = state.compiler.read_csv(
            state.nodes_path
        )

        self.assertEqual(len(rows), 4)

        if state.project_root != self.root:
            self.assert_resolved(
                state.nodes_path
            )

        return (
            {
                "profiles_without_device_definition": [],
            },
            {
                "level1_ok": True,
                "errors": [],
                "warnings": [],
            },
        )

    def sdk_validation(self, state, text, **kwargs):
        self.sdk_calls.append(
            state.project_root
        )

        self.assertNotEqual(
            state.project_root,
            self.root,
        )

        self.assertEqual(
            state.project_root.parent,
            self.root,
        )

        self.assert_resolved(
            state.nodes_path
        )

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertEqual(
            state.scenario_path.read_text(
                encoding="utf-8"
            ),
            text,
        )

        return {
            "sdk_ok": True,
            "cleanup_ok": True,
            "validation_errors": [],
        }

    def generate(
        self,
        *,
        overwrite=False,
        sdk=None,
        local=None,
    ):
        with (
            patch.object(
                workflow,
                "conversation_state",
                return_value=self.status,
            ),
            patch.object(
                workflow,
                "_validate_local_text",
                side_effect=local or self.local_validation,
            ),
            patch.object(
                workflow,
                "validate_sdk_text",
                side_effect=sdk or self.sdk_validation,
            ),
            redirect_stdout(io.StringIO()),
        ):
            return workflow.generate(
                self.state,
                overwrite=overwrite,
                base_url="http://unused",
                workspace=str(self.root),
            )

    def assert_no_staging(self):
        self.assertEqual(
            list(
                self.root.glob(".scenario_staging.*")
            ),
            [],
        )

    def assert_original_preserved(self):
        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

        self.assertFalse(
            (self.root / tx.TRANSACTION).exists()
        )

        self.assert_no_staging()

    def assert_sources_preserved(self):
        self.assertEqual(
            self.source.read_bytes(),
            b"original source",
        )

        self.assertEqual(
            self.config.read_bytes(),
            b"# original config\n",
        )

    def test_GT01_generation_uses_resolved_inventory(self):
        result = self.generate()

        self.assertEqual(result, SCENARIO)

        self.assertEqual(
            len(self.local_calls),
            2,
        )

        self.assertEqual(
            len(self.sdk_calls),
            1,
        )

        self.assertEqual(
            self.local_calls[1],
            self.sdk_calls[0],
        )

        self.assert_resolved(self.nodes)

        self.assertEqual(
            self.scenario.read_text(
                encoding="utf-8"
            ),
            SCENARIO,
        )

        self.assertEqual(
            self.state.inventory_sha256,
            digest(self.nodes),
        )

        self.assertEqual(
            self.state.inventory_provenance[
                "inventory_origin"
            ],
            "ai_assisted_compilation",
        )

        self.assert_sources_preserved()
        self.assert_no_staging()

        self.assertFalse(
            (self.root / tx.TRANSACTION).exists()
        )

    def test_GT02_sdk_rejection_preserves_original(self):
        def rejected(state, text, **kwargs):
            self.sdk_validation(
                state,
                text,
                **kwargs,
            )

            return {
                "sdk_ok": False,
                "cleanup_ok": True,
                "validation_errors": [
                    "Simulated SDK rejection"
                ],
            }

        with self.assertRaises(ValueError):
            self.generate(sdk=rejected)

        self.assert_original_preserved()
        self.assertFalse(self.scenario.exists())
        self.assert_sources_preserved()

    def test_GT03_sdk_exception_preserves_original(self):
        def failed(state, text, **kwargs):
            self.sdk_validation(
                state,
                text,
                **kwargs,
            )

            raise TimeoutError(
                "Simulated SDK timeout"
            )

        with self.assertRaises(TimeoutError):
            self.generate(sdk=failed)

        self.assert_original_preserved()
        self.assertFalse(self.scenario.exists())

    def test_GT04_rejection_preserves_existing_toml(self):
        existing = b"# existing scenario\n"

        self.scenario.write_bytes(existing)

        def rejected(state, text, **kwargs):
            self.sdk_validation(
                state,
                text,
                **kwargs,
            )

            return {
                "sdk_ok": False,
                "cleanup_ok": True,
                "validation_errors": ["Rejected"],
            }

        with self.assertRaises(ValueError):
            self.generate(
                overwrite=True,
                sdk=rejected,
            )

        self.assert_original_preserved()

        self.assertEqual(
            self.scenario.read_bytes(),
            existing,
        )

    def test_GT05_confirmation_required(self):
        self.status["confirmed"] = False

        with self.assertRaises(RuntimeError):
            self.generate()

        self.assertEqual(self.sdk_calls, [])
        self.assert_original_preserved()

    def test_GT06_pending_transaction_blocks_generation(self):
        pending = self.root / tx.TRANSACTION
        pending.mkdir()

        with self.assertRaises(RuntimeError):
            self.generate()

        self.assertTrue(pending.is_dir())
        self.assertEqual(self.sdk_calls, [])

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original,
        )

    def test_GT07_external_change_blocks_publication(self):
        changed = self.original + b"\n"

        def external_change(state, text, **kwargs):
            result = self.sdk_validation(
                state,
                text,
                **kwargs,
            )

            self.nodes.write_bytes(changed)

            return result

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.generate(sdk=external_change)

        self.assertEqual(
            self.nodes.read_bytes(),
            changed,
        )

        self.assertFalse(self.scenario.exists())
        self.assert_no_staging()

    def test_GT08_staged_change_blocks_publication(self):
        def staged_change(state, text, **kwargs):
            result = self.sdk_validation(
                state,
                text,
                **kwargs,
            )

            state.nodes_path.write_bytes(
                state.nodes_path.read_bytes()
                + b"\n"
            )

            return result

        with self.assertRaises(
            tx.ScenarioTransactionError
        ):
            self.generate(sdk=staged_change)

        self.assert_original_preserved()
        self.assertFalse(self.scenario.exists())

    def test_GT09_interrupted_workflow_is_recoverable(self):
        publish = tx._publish

        def interrupted(
            source,
            destination,
            before,
            after,
        ):
            if destination.name == "scenario.toml":
                raise OSError(
                    "Simulated publication failure"
                )

            return publish(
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
            with self.assertRaises(OSError):
                self.generate()

        self.assertTrue(
            (self.root / tx.TRANSACTION).is_dir()
        )

        self.assert_resolved(self.nodes)

        self.assertFalse(self.scenario.exists())
        self.assert_no_staging()

        self.assertTrue(
            tx.recover_scenario_transaction(
                self.root
            )
        )

        self.assert_resolved(self.nodes)

        self.assertEqual(
            self.scenario.read_text(
                encoding="utf-8"
            ),
            SCENARIO,
        )

        self.assert_sources_preserved()

    def test_GT10_shared_lock_serializes_processes(self):
        context = multiprocessing.get_context(
            "spawn"
        )

        started = context.Event()
        acquired = context.Event()

        process = context.Process(
            target=acquire_lock,
            args=(
                str(self.root),
                started,
                acquired,
            ),
        )

        try:
            with _locked(self.root):
                process.start()

                self.assertTrue(
                    started.wait(10)
                )

                self.assertFalse(
                    acquired.wait(0.3)
                )

            self.assertTrue(
                acquired.wait(10)
            )

            process.join(10)

            self.assertEqual(
                process.exitcode,
                0,
            )

        finally:
            if process.pid is not None:
                if process.is_alive():
                    process.terminate()

                process.join(5)

    def test_GT11_staged_local_rejection(self):
        def rejected(state, text, *, translator):
            diagnostic, report = (
                self.local_validation(
                    state,
                    text,
                    translator=translator,
                )
            )

            if state.project_root != self.root:
                report["level1_ok"] = False
                report["errors"] = [
                    "Staged inventory rejected"
                ]

            return diagnostic, report

        with self.assertRaises(
            (ValueError, RuntimeError)
        ):
            self.generate(local=rejected)

        self.assertEqual(self.sdk_calls, [])
        self.assert_original_preserved()
        self.assertFalse(self.scenario.exists())

    def test_GT12_overwrite_requires_authorization(self):
        existing = b"# existing scenario\n"

        self.scenario.write_bytes(existing)

        with self.assertRaises(FileExistsError):
            self.generate()

        self.assertEqual(self.sdk_calls, [])

        self.assertEqual(
            self.scenario.read_bytes(),
            existing,
        )

        self.assert_original_preserved()


if __name__ == "__main__":
    unittest.main()
