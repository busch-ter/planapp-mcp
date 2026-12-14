"""Introducao multilingue compartilhada pelos notebooks oficiais."""

from html import escape

import ipywidgets as widgets

from IPython.display import display, Markdown, clear_output

import json
import os
import time
import uuid

from pathlib import Path

from ..i18n import Translator
from .language_selector import LanguageSelector


def consume_planning_context(workspace=None):

    if workspace is None:
        workspace = Path(
            "/home/jovyan/work/cisei_workspace"
        )

    workspace = Path(workspace)

    context = workspace / ".cisei_planning_context.json"

    claim = workspace / (
        ".cisei_context_claim_" + uuid.uuid4().hex
    )

    try:
        os.replace(context, claim)

    except FileNotFoundError:
        return {}

    try:
        payload = json.loads(
            claim.read_text(encoding="utf-8")
        )

        if not isinstance(payload, dict):
            return {}

        project = payload.get("project")
        created = float(payload["created"])

        if not 0 <= time.time() - created <= 600:
            return {}

        if (
            not isinstance(project, str)
            or not project
            or project in (".", "..")
            or Path(project).name != project
            or "/" in project
            or chr(92) in project
        ):
            return {}

        projects = workspace / "projects"
        target = projects / project

        if (
            target.is_symlink()
            or not target.is_dir()
            or target.resolve().parent != projects.resolve()
        ):
            return {}

        return {
            "project": project,
        }

    except (ValueError, TypeError, KeyError, OSError):
        return {}

    finally:
        claim.unlink(missing_ok=True)


class NotebookIntro:

    def __init__(
        self,
        kind,
        language="pt",
        planning_context=None,
    ):

        if kind not in ("builder", "planner"):
            raise ValueError(f"Invalid notebook kind: {kind}")

        self.kind = kind
        self._closed = False

        self.planning_context = dict(
            planning_context or {}
        )
        self.translator = Translator(language)
        self._callbacks = {}

        self.output = widgets.Output()
        self.language_signal = widgets.HTML()
        self._publish_language()

        self.selector = LanguageSelector(
            self.translator,
            self._language_changed,
        )

        self.widget = widgets.VBox(
            [
                self.selector.widget,
                self.language_signal,
                self.output,
            ],
            layout=widgets.Layout(width="100%"),
        )

        self.refresh()

    def _publish_language(self):
        language = escape(self.translator.language, quote=True)
        kind = escape(self.kind, quote=True)

        self.language_signal.value = (
            f'<span data-cisei-language="{language}" '
            f'data-cisei-notebook-kind="{kind}" hidden></span>'
        )

    def refresh(self):

        content = self.translator(
            f"intro.{self.kind}.markdown"
        )

        with self.output:
            clear_output(wait=True)
            display(Markdown(content))

    def subscribe(self, key, callback):

        if not callable(callback):
            raise TypeError("callback must be callable")

        self._callbacks[key] = callback

    def unsubscribe(self, key):

        self._callbacks.pop(key, None)

    def _language_changed(self, language):

        self.refresh()

        for callback in tuple(self._callbacks.values()):
            callback(language)

        self._publish_language()

    def show_heading(self, key):

        heading = widgets.HTML()

        def refresh_heading(language=None):

            heading.value = (
                "<h2>"
                + escape(self.translator(key))
                + "</h2>"
            )

        refresh_heading()

        self.subscribe(
            ("heading", key),
            refresh_heading,
        )

        display(heading)

    def show(self):

        display(self.widget)

        return self

    def close(self):

        if self._closed:
            return

        self._closed = True


        self._callbacks.clear()
        self.selector.close()
        self.output.close()
        self.language_signal.close()
        self.widget.close()




# Textos fixos do notebook de planejamento.
_PLANNER_TEXTS = {'intro.planner.markdown': '# CISEI Planning and Link Inspection\n'
                           '\n'
                           'Execute as etapas '
                           'individualmente, na ordem apresentada.',
 'planner.stage.candidates': 'Construir enlaces candidatos',
 'planner.stage.inspect_candidates': 'Inspecionar enlaces candidatos',
 'planner.stage.metrics': 'Calcular métricas',
 'planner.stage.solve': 'Executar planejamento',
 'planner.stage.evaluate': 'Avaliar e salvar resultados',
 'planner.stage.visualize': 'Visualizar rede planejada',
 'planner.stage.inspect_solution': 'Inspecionar enlaces planejados',
 'planner.stage.finish': 'Finalizar'}


class PlannerNotebookIntro:
    """Introdução fixa em português, sem internacionalização."""

    def __init__(self, planning_context=None):
        self.kind = "planner"
        self._closed = False

        self.planning_context = dict(
            planning_context or {}
        )

        self.output = widgets.Output()

        self.widget = widgets.VBox(
            [self.output],
            layout=widgets.Layout(width="100%"),
        )

        self.refresh()

    def refresh(self):
        with self.output:
            clear_output(wait=True)
            display(
                Markdown(
                    _PLANNER_TEXTS["intro.planner.markdown"]
                )
            )

    def show_heading(self, key):
        display(
            widgets.HTML(
                value="<h2>"
                + escape(_PLANNER_TEXTS[key])
                + "</h2>"
            )
        )

    def show(self):
        display(self.widget)
        return self

    def close(self):
        if self._closed:
            return

        self._closed = True
        self.output.close()
        self.widget.close()


# Uma introducao por tipo de notebook e por kernel.
_active_intros = {}


def launch_intro(kind, language="pt"):

    existing = _active_intros.get(kind)

    if existing is not None and not existing._closed:
        return existing.show()


    if kind == "planner":
        intro = PlannerNotebookIntro(
            planning_context=consume_planning_context(),
        )
    else:
        intro = NotebookIntro(
            kind=kind,
            language=language,
            planning_context={},
        )

    _active_intros[kind] = intro

    return intro.show()
