"""Tests for notebook introduction and planning context."""

import json
import tempfile
import time
import unittest

from pathlib import Path
from unittest.mock import patch

from cisei_scenario_sdk.notebook_app import notebook_intro


class NotebookIntroTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.workspace = Path(temporary.name)
        self.projects = self.workspace / "projects"
        self.projects.mkdir()

        self.project = self.projects / "test_project"
        self.project.mkdir()

        self.context = (
            self.workspace / ".cisei_planning_context.json"
        )

        self.registry = patch.object(
            notebook_intro,
            "_active_intros",
            {},
        )

        self.registry.start()
        self.addCleanup(self.registry.stop)
        self.addCleanup(self.close_intros)

        display = patch.object(notebook_intro, "display")
        self.display = display.start()
        self.addCleanup(display.stop)

        clear = patch.object(notebook_intro, "clear_output")
        clear.start()
        self.addCleanup(clear.stop)

    def close_intros(self):
        for intro in notebook_intro._active_intros.values():
            intro.close()

    def write_context(self, **changes):
        payload = {
            "project": self.project.name,
            "created": time.time(),
        }

        payload.update(changes)

        self.context.write_text(
            json.dumps(payload),
            encoding="utf-8",
        )

    def consume(self):
        return notebook_intro.consume_planning_context(
            self.workspace
        )

    def launch_planner(self, language="pt"):
        with patch.object(
            notebook_intro,
            "consume_planning_context",
            return_value={"project": self.project.name},
        ):
            return notebook_intro.launch_intro(
                "planner",
                language=language,
            )

    def test_NI01_planner_has_no_language_selector(self):
        with patch.object(
            notebook_intro,
            "Translator",
            side_effect=AssertionError(
                "Planner must not instantiate Translator"
            ),
        ), patch.object(
            notebook_intro,
            "LanguageSelector",
            side_effect=AssertionError(
                "Planner must not instantiate LanguageSelector"
            ),
        ):
            intro = self.launch_planner(language="en")

        self.assertIsInstance(
            intro,
            notebook_intro.PlannerNotebookIntro,
        )

        self.assertFalse(hasattr(intro, "translator"))
        self.assertFalse(hasattr(intro, "selector"))
        self.assertFalse(hasattr(intro, "language_signal"))

        self.assertEqual(
            intro.planning_context,
            {"project": self.project.name},
        )

        self.assertNotIn(
            "Selecione o idioma",
            notebook_intro._PLANNER_TEXTS[
                "intro.planner.markdown"
            ],
        )

    def test_NI02_builder_remains_multilingual(self):
        for language in ("pt", "en", "es"):
            with self.subTest(language=language):
                intro = notebook_intro.launch_intro(
                    "builder",
                    language=language,
                )

                self.assertIsInstance(
                    intro,
                    notebook_intro.NotebookIntro,
                )

                self.assertEqual(
                    intro.translator.language,
                    language,
                )

                self.assertTrue(hasattr(intro, "selector"))
                self.assertTrue(
                    hasattr(intro, "language_signal")
                )

                intro.close()

    def test_NI03_planner_intro_is_reused(self):
        first = self.launch_planner()
        second = self.launch_planner(language="es")

        self.assertIs(first, second)

    def test_NI04_planner_stage_headings(self):
        intro = self.launch_planner()

        stages = (
            "candidates",
            "inspect_candidates",
            "metrics",
            "solve",
            "evaluate",
            "visualize",
            "inspect_solution",
            "finish",
        )

        for stage in stages:
            with self.subTest(stage=stage):
                key = "planner.stage." + stage

                self.display.reset_mock()
                intro.show_heading(key)

                self.display.assert_called_once()

                heading = self.display.call_args.args[0]

                try:
                    self.assertIn(
                        notebook_intro._PLANNER_TEXTS[key],
                        heading.value,
                    )
                finally:
                    heading.close()

    def test_NI05_context_consumed_once(self):
        self.write_context()

        self.assertEqual(
            self.consume(),
            {"project": self.project.name},
        )

        self.assertFalse(self.context.exists())
        self.assertEqual(self.consume(), {})

    def test_NI06_legacy_language_is_ignored(self):
        self.write_context(language="es")

        self.assertEqual(
            self.consume(),
            {"project": self.project.name},
        )

        self.assertFalse(self.context.exists())

    def test_NI07_expired_context_is_rejected(self):
        self.write_context(
            created=time.time() - 601,
        )

        self.assertEqual(self.consume(), {})
        self.assertFalse(self.context.exists())

    def test_NI08_missing_project_is_rejected(self):
        self.write_context(project="missing_project")

        self.assertEqual(self.consume(), {})
        self.assertFalse(self.context.exists())

    def test_NI09_invalid_project_path_is_rejected(self):
        self.write_context(project="../test_project")

        self.assertEqual(self.consume(), {})
        self.assertFalse(self.context.exists())

    def test_NI10_symbolic_project_is_rejected(self):
        alias = self.projects / "alias"

        alias.symlink_to(
            self.project,
            target_is_directory=True,
        )

        self.write_context(project="alias")

        self.assertEqual(self.consume(), {})
        self.assertFalse(self.context.exists())


if __name__ == "__main__":
    unittest.main()
