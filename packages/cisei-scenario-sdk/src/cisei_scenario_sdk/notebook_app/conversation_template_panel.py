"""Editable conversation template panel.

This component never sends messages, calls an LLM,
compiles inventories or writes project files.
"""

import hashlib

from dataclasses import replace
from html import escape

import ipywidgets as widgets

from ..conversation_templates import (
    SourceAvailability,
    TemplateContext,
    TemplatePhase,
    TECHNOLOGY_PREFIXES,
)

from ..conversation_templates_nodes import (
    build_nodes_sequence,
)

from ..conversation_templates_scenario import (
    build_scenario_sequence,
)

from ..conversation_templates_inventory import (
    summarize_inventory,
)


_LABELS = {
    "pt": {
        "button": "Templates para geração do nodes.csv",
        "scenario_button": "Templates para geração do scenario.toml",
        "instruction": (
            "Selecione uma mensagem, insira no campo de edição "
            "e adapte os parâmetros antes de enviar ao agente."
        ),
        "insert": "Inserir na mensagem",
        "replace": "Substituir mensagem em edição",
        "protected": (
            "Existe uma mensagem em edição. "
            "Autorize sua substituição ou preserve o texto atual."
        ),
        "inserted": "Mensagem inserida. Revise antes de enviar.",
        "review": "Requer revisão antes do envio.",
        "input": "Requer preenchimento dos parâmetros.",
        "initialize": (
            "Inicialize o agente para poder enviar a mensagem."
        ),
        "error": "Não foi possível carregar os templates",
    },
    "en": {
        "button": "Templates for nodes.csv generation",
        "scenario_button": "Templates for scenario.toml generation",
        "instruction": (
            "Select a message, insert it into the editor "
            "and adapt its parameters before sending."
        ),
        "insert": "Insert into message",
        "replace": "Replace current draft",
        "protected": (
            "A draft already exists. "
            "Authorize replacement or preserve the current text."
        ),
        "inserted": "Message inserted. Review before sending.",
        "review": "Review required before sending.",
        "input": "Parameter input required.",
        "initialize": "Initialize the agent before sending.",
        "error": "Unable to load templates",
    },
    "es": {
        "button": "Plantillas para generar nodes.csv",
        "scenario_button": "Plantillas para generar scenario.toml",
        "instruction": (
            "Seleccione un mensaje, insértelo en el editor "
            "y adapte los parámetros antes de enviarlo."
        ),
        "insert": "Insertar en el mensaje",
        "replace": "Reemplazar mensaje en edición",
        "protected": (
            "Ya existe un mensaje en edición. "
            "Autorice su reemplazo o conserve el texto actual."
        ),
        "inserted": "Mensaje insertado. Revise antes de enviar.",
        "review": "Requiere revisión antes del envío.",
        "input": "Requiere completar los parámetros.",
        "initialize": "Inicialice el agente antes de enviar.",
        "error": "No se pudieron cargar las plantillas",
    },
}


_TECHNOLOGY_LABELS = {
    "lte": "LTE",
    "lorawan": "LoRaWAN",
    "wisun": "Wi-SUN",
    "fhss": "FHSS",
    "dts": "DTS",
}


_RESOLUTION_LABELS = {
    "pt": {
        "heading": "Identificação das tecnologias",
        "instruction": (
            "Selecione explicitamente a tecnologia "
            "dos perfis ambíguos. Nenhuma seleção "
            "certifica suporte pelo planejador."
        ),
        "select": "Selecione a tecnologia",
        "pending": "Perfis aguardando identificação",
        "resolved": "Associações tecnológicas definidas.",
        "records": "instalações",
    },
    "en": {
        "heading": "Technology identification",
        "instruction": (
            "Explicitly select the technology "
            "for ambiguous profiles. No selection "
            "certifies planner support."
        ),
        "select": "Select technology",
        "pending": "Profiles awaiting identification",
        "resolved": "Technology associations defined.",
        "records": "installations",
    },
    "es": {
        "heading": "Identificación de tecnologías",
        "instruction": (
            "Seleccione explícitamente la tecnología "
            "de los perfiles ambiguos. Ninguna selección "
            "certifica compatibilidad con el planificador."
        ),
        "select": "Seleccione la tecnología",
        "pending": "Perfiles pendientes de identificación",
        "resolved": "Asociaciones tecnológicas definidas.",
        "records": "instalaciones",
    },
}


def detect_source_availability(state):
    """Conservative filesystem-only source classification."""

    root = state.data_root

    try:
        if root.is_symlink():
            return SourceAvailability.UNKNOWN

        if not root.exists():
            return SourceAvailability.ABSENT

        if not root.is_dir():
            return SourceAvailability.UNKNOWN

        entries = tuple(root.iterdir())

        if not entries:
            return SourceAvailability.ABSENT

        # Presence of files does not establish sufficiency.
        # In the NODES phase the inventory remains unresolved.
        return SourceAvailability.INSUFFICIENT

    except OSError:
        return SourceAvailability.UNKNOWN


class ConversationTemplatePanel:

    def __init__(
        self,
        *,
        state,
        entry,
        translator,
        phase=TemplatePhase.NODES,
    ):

        if phase not in (
            TemplatePhase.NODES,
            TemplatePhase.SCENARIO,
        ):
            raise ValueError("Invalid template panel phase")

        self.phase = phase

        self.state = state
        self.entry = entry
        self.translator = translator

        self.sequence = None
        self._context = None
        self._updating = False

        self._technology_scope = None
        self._technology_assignments = {}
        self._technology_selectors = {}
        self._updating_technology = False

        self.toggle = widgets.ToggleButton(
            value=False,
            icon="list",
            layout=widgets.Layout(width="100%"),
        )

        self.instruction = widgets.HTML()

        self.technology_heading = widgets.HTML()

        self.technology_rows = widgets.VBox()

        self.technology_status = widgets.HTML()

        self.technology_box = widgets.VBox([
            self.technology_heading,
            self.technology_rows,
            self.technology_status,
        ])

        self.technology_box.layout.display = "none"

        self.selector = widgets.Dropdown(
            options=[],
            layout=widgets.Layout(width="100%"),
        )

        self.preview = widgets.Textarea(
            disabled=True,
            layout=widgets.Layout(
                width="100%",
                height="260px",
            ),
        )

        self.requirements = widgets.HTML()

        self.replace = widgets.Checkbox(
            value=False,
            indent=False,
        )

        self.insert = widgets.Button(
            button_style="info",
            icon="edit",
            layout=widgets.Layout(width="100%"),
        )

        self.status = widgets.HTML()

        self.body = widgets.VBox([
            self.instruction,
            self.technology_box,
            self.selector,
            self.preview,
            self.requirements,
            self.replace,
            self.insert,
            self.status,
        ])

        self.body.layout.display = "none"

        self.widget = widgets.VBox([
            self.toggle,
            self.body,
        ])

        self.toggle.observe(
            self._toggle,
            names="value",
        )

        self.selector.observe(
            self._selection_changed,
            names="value",
        )

        self.insert.on_click(self._insert)

        self.refresh()

    @property
    def labels(self):
        return _LABELS[self.translator.language]

    def _toggle(self, change):
        self.body.layout.display = (
            "" if change["new"] else "none"
        )

    def _selected_message(self):

        if self.sequence is None:
            return None

        return next(
            (
                message
                for message in self.sequence.messages
                if message.message_id == self.selector.value
            ),
            None,
        )

    def _selection_changed(self, change):

        if self._updating:
            return

        self.replace.value = False
        self.status.value = ""
        self._show_message()

    def _show_message(self):

        message = self._selected_message()

        self.preview.value = (
            message.text if message else ""
        )

        requirements = []

        if message is not None:

            if message.requires_user_input:
                requirements.append(self.labels["input"])

            if message.requires_review:
                requirements.append(self.labels["review"])

        if self.state.agent is None:
            requirements.append(self.labels["initialize"])

        self.requirements.value = (
            "<p>" + escape(" ".join(requirements)) + "</p>"
        )

        self.insert.disabled = message is None

    def _is_visible(self):

        agent = self.state.agent

        if self.phase == TemplatePhase.NODES:
            return (
                not self.state.nodes_ready
                and (
                    agent is None
                    or agent.phase == agent.PHASE_NODES
                )
            )

        return (
            self.state.nodes_ready
            and agent is not None
            and agent.phase == agent.PHASE_SCENARIO
        )

    def _clear_technology_resolution(self):

        self._updating_technology = True

        try:

            for selector in self._technology_selectors.values():

                selector.unobserve(
                    self._technology_changed,
                    names="value",
                )

                selector.close()

            for row in self.technology_rows.children:

                for child in row.children:

                    if isinstance(child, widgets.HTML):
                        child.close()

                row.close()

            self._technology_selectors.clear()
            self._technology_assignments.clear()
            self._technology_scope = None

            self.technology_rows.children = ()
            self.technology_status.value = ""
            self.technology_heading.value = ""
            self.technology_box.layout.display = "none"

        finally:

            self._updating_technology = False

    def _inventory_scope(self):

        path = self.state.nodes_path

        if path.is_symlink() or not path.is_file():
            raise ValueError("Unsafe or missing nodes.csv")

        digest = hashlib.sha256()

        with path.open("rb") as stream:

            for block in iter(
                lambda: stream.read(1024 * 1024),
                b"",
            ):
                digest.update(block)

        return (
            str(path.resolve()),
            self.state.project_name,
            id(self.state.agent),
            digest.hexdigest(),
        )

    def _technology_changed(self, change):

        if self._updating_technology or self._updating:
            return

        if not self._is_visible():
            return

        owner = change["owner"]

        profile_id = next(
            (
                name
                for name, selector
                in self._technology_selectors.items()
                if selector is owner
            ),
            None,
        )

        if profile_id is None:
            return

        try:

            current_scope = self._inventory_scope()

        except Exception:

            self._clear_technology_resolution()
            self.refresh()
            return

        if current_scope != self._technology_scope:

            self._clear_technology_resolution()
            self.refresh()
            return

        technology = change["new"]

        if technology is None:

            self._technology_assignments.pop(
                profile_id,
                None,
            )

        elif technology in TECHNOLOGY_PREFIXES:

            self._technology_assignments[
                profile_id
            ] = technology

        else:

            self.refresh()
            return

        self.refresh()

    def _refresh_technology_controls(self, context):

        if self.phase != TemplatePhase.SCENARIO:

            self.technology_box.layout.display = "none"
            return

        unresolved = (
            context.observed_technology_evidence
            .unresolved_profiles
        )

        if not unresolved:

            self._clear_technology_resolution()
            return

        labels = _RESOLUTION_LABELS[
            context.language
        ]

        options = [
            (labels["select"], None),
        ] + [
            (_TECHNOLOGY_LABELS[technology], technology)
            for technology in TECHNOLOGY_PREFIXES
        ]

        profiles = {
            profile.profile_id: profile
            for profile in context.profiles
        }

        self._updating_technology = True

        try:

            self.technology_heading.value = (
                "<b>" + escape(labels["heading"]) + "</b>"
                + "<p>" + escape(labels["instruction"]) + "</p>"
            )

            if (
                tuple(self._technology_selectors)
                != unresolved
            ):

                for selector in self._technology_selectors.values():

                    selector.unobserve(
                        self._technology_changed,
                        names="value",
                    )

                    selector.close()

                for row in self.technology_rows.children:

                    for child in row.children:

                        if isinstance(child, widgets.HTML):
                            child.close()

                    row.close()

                self._technology_selectors.clear()

                rows = []

                for profile_id in unresolved:

                    selector = widgets.Dropdown(
                        options=options,
                        value=self._technology_assignments.get(
                            profile_id
                        ),
                        layout=widgets.Layout(
                            width="55%"
                        ),
                    )

                    self._technology_selectors[
                        profile_id
                    ] = selector

                    selector.observe(
                        self._technology_changed,
                        names="value",
                    )

                    rows.append(
                        widgets.HBox([
                            widgets.HTML(
                                layout=widgets.Layout(
                                    width="45%"
                                )
                            ),
                            selector,
                        ])
                    )

                self.technology_rows.children = tuple(rows)

            for profile_id, row in zip(
                unresolved,
                self.technology_rows.children,
            ):

                label, selector = row.children

                label.value = (
                    "<b>" + escape(profile_id) + "</b>"
                    + " (" + str(profiles[profile_id].count)
                    + " " + escape(labels["records"]) + ")"
                )

                selector.options = options

                selector.value = (
                    self._technology_assignments.get(
                        profile_id
                    )
                )

            pending = len(
                context.technology_evidence
                .unresolved_profiles
            )

            message = (
                f"{labels['pending']}: {pending}"
                if pending
                else labels["resolved"]
            )

            self.technology_status.value = (
                "<p>" + escape(message) + "</p>"
            )

            self.technology_box.layout.display = ""

        finally:

            self._updating_technology = False

    def _build_context(self):

        if self.phase == TemplatePhase.NODES:
            return TemplateContext(
                project_name=self.state.project_name,
                preferred_technology=getattr(
                    self.state, "preferred_technology", None,
                ),
                language=self.translator.language,
                phase=TemplatePhase.NODES,
                source_availability=detect_source_availability(
                    self.state
                ),
                nodes_valid=False,
            )

        scope = self._inventory_scope()

        profiles = summarize_inventory(
            self.state.nodes_path
        )

        if scope != self._inventory_scope():

            self._clear_technology_resolution()

            raise RuntimeError(
                "Inventory changed while reading"
            )

        if scope != self._technology_scope:

            self._clear_technology_resolution()
            self._technology_scope = scope

        context = TemplateContext(
            project_name=self.state.project_name,
            preferred_technology=getattr(
                self.state, "preferred_technology", None,
            ),
            language=self.translator.language,
            phase=TemplatePhase.SCENARIO,
            source_availability=detect_source_availability(
                self.state
            ),
            nodes_valid=True,
            profiles=profiles,
        )

        unresolved = set(
            context.observed_technology_evidence
            .unresolved_profiles
        )

        assignments = tuple(sorted(
            (profile_id, technology)
            for profile_id, technology
            in self._technology_assignments.items()
            if profile_id in unresolved
        ))

        return replace(
            context,
            technology_assignments=assignments,
        )

    def _insert(self, _):

        if not self._is_visible():
            return

        if self.phase == TemplatePhase.SCENARIO:
            try:
                current_context = self._build_context()
            except Exception:
                self.refresh()
                return

            if current_context != self._context:
                self.refresh()
                return

        message = self._selected_message()

        if message is None:
            return

        if self.entry.value.strip() and not self.replace.value:

            self.status.value = (
                "<p>" + escape(self.labels["protected"]) + "</p>"
            )

            return

        self.entry.value = message.text

        self.replace.value = False

        self.status.value = (
            "<p>" + escape(self.labels["inserted"]) + "</p>"
        )

    def refresh(self):

        visible = self._is_visible()

        self.widget.layout.display = (
            "" if visible else "none"
        )

        if not visible:

            self._clear_technology_resolution()

            self.toggle.value = False
            self.replace.value = False
            self.sequence = None
            self._context = None
            self.status.value = ""

            return

        labels = self.labels

        self.toggle.description = labels[
            "button"
            if self.phase == TemplatePhase.NODES
            else "scenario_button"
        ]

        self.instruction.value = (
            "<p>" + escape(labels["instruction"]) + "</p>"
        )

        self.insert.description = labels["insert"]
        self.replace.description = labels["replace"]

        try:
            context = self._build_context()

            self._refresh_technology_controls(
                context
            )

        except Exception as exc:

            self._clear_technology_resolution()

            self._updating = True

            try:
                self.sequence = None
                self._context = None
                self.selector.options = []
                self.replace.value = False

                self.status.value = (
                    "<p>"
                    + escape(
                        f"{labels['error']}: {exc}"
                    )
                    + "</p>"
                )

            finally:
                self._updating = False

            self._show_message()
            return

        if context != self._context:

            previous = self.selector.value

            self._updating = True

            try:

                builder = (
                    build_nodes_sequence
                    if self.phase == TemplatePhase.NODES
                    else build_scenario_sequence
                )

                self.sequence = builder(context)

                options = [
                    (
                        f"{index}. {message.title}",
                        message.message_id,
                    )
                    for index, message in enumerate(
                        self.sequence.messages,
                        start=1,
                    )
                ]

                self.selector.options = options

                ids = {
                    value for _, value in options
                }

                if previous in ids:
                    self.selector.value = previous

                elif options:
                    self.selector.value = options[0][1]

                else:
                    self.selector.value = None

                self._context = context

                self.replace.value = False
                self.status.value = ""

            except Exception as exc:

                self.sequence = None
                self._context = None
                self.selector.options = []

                self.status.value = (
                    "<p>"
                    + escape(
                        f"{labels['error']}: {exc}"
                    )
                    + "</p>"
                )

            finally:

                self._updating = False

        self._show_message()
