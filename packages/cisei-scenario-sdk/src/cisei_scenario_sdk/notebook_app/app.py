from cisei_scenario_sdk.example_projects import install_example_projects
import json
from html import escape
from ..i18n import Translator
from pathlib import Path
import ipywidgets as widgets
from IPython.display import display
from .project import create_state, prepare_nodes, save_uploads, uploaded_entries
from .agent import (
    initialize_agent,
    conversation_state,
    chat,
    response_text,
    synchronize_agent_state,
    require_scenario_ready,
)
from .conversation_template_panel import ConversationTemplatePanel
from ..conversation_templates import TemplatePhase
from .workflow import confirm, generate
from .workflow import validate_current
from .validation import validate_existing, validate_profiles


class ScenarioBuilderApp:
    """Controlador de widgets; nenhuma chamada ao LLM é feita na construção."""

    def __init__(
        self,
        project_name,
        *,
        workspace,
        code_root,
        sdk_base_url,
        on_project_files_changed=None,
        translator=None, preferred_technology: str | None = None,
        preferred_planner: str | None = None,
    ):
        self.translator = (
            translator if translator is not None else Translator()
        )
        self.on_project_files_changed = on_project_files_changed
        install_example_projects(workspace)
        self.state = create_state(
            project_name,
            Path(workspace),
            Path(code_root),
            preferred_technology=preferred_technology,
            preferred_planner=preferred_planner,
        )
        self.sdk_base_url = sdk_base_url
        self.upload = widgets.FileUpload(accept="", multiple=True, description=self.translator("app.select_files"),
                                         layout=widgets.Layout(width="100%"))
        self.replace_uploads = widgets.Checkbox(value=False, description=self.translator("app.replace_uploads"), indent=False)
        self.nodes_output = widgets.Output(layout=widgets.Layout(border="1px solid #ccc", padding="10px"))
        self.prepare_button = widgets.Button(description=self.translator("app.prepare_nodes"), button_style="success")
        self.upload_button = widgets.Button(description=self.translator("app.save_uploads"), button_style="primary")
        self.init_button = widgets.Button(description=self.translator("app.start_agent"), button_style="info")
        self.init_output = widgets.Output()

        self.phase_indicator = widgets.HTML(
            value=("<b>" + escape(self.translator("app.phase")) + ":</b> " + escape(self.translator("app.phase_not_initialized")))
        )
        self.entry = widgets.Textarea(placeholder=self.translator("app.message_placeholder"),
                                      layout=widgets.Layout(width="100%", min_height="100px"))
        self.send_button = widgets.Button(description=self.translator("app.send"), button_style="primary")
        self.clear_button = widgets.Button(description=self.translator("app.clear"))
        self.reply_output = widgets.Output(layout=widgets.Layout(border="1px solid #8aa4c8", padding="10px", min_height="70px"))
        self.history_output = widgets.Output(layout=widgets.Layout(border="1px solid #ccc", padding="10px", max_height="500px", overflow="auto"))
        self.state_output = widgets.Output(layout=widgets.Layout(border="1px solid #ccc", padding="10px", max_height="350px", overflow="auto"))
        self.validate_button = widgets.Button(
            description=self.translator("app.validate"),
            button_style="info",
        )

        self.confirm_button = widgets.Button(description=self.translator("app.confirm"), button_style="warning")
        self.generate_button = widgets.Button(description=self.translator("app.generate"), button_style="success")
        self.replace_toml = widgets.Checkbox(value=False, description=self.translator("app.replace_toml"), indent=False)
        self.action_output = widgets.Output(layout=widgets.Layout(border="1px solid #ccc", padding="10px"))
        self.existing_name = widgets.Text(value=self.state.project_name, description=self.translator("common.project") + ":", layout=widgets.Layout(width="70%"))
        self.existing_button = widgets.Button(description=self.translator("app.validate_existing"), button_style="info")
        self.existing_output = widgets.Output(layout=widgets.Layout(border="1px solid #ccc", padding="10px"))
        self.template_panel = ConversationTemplatePanel(
            state=self.state,
            entry=self.entry,
            translator=self.translator,
        )

        self.scenario_template_panel = ConversationTemplatePanel(state=self.state, entry=self.entry, translator=self.translator, phase=TemplatePhase.SCENARIO)

        self.section_project = widgets.HTML()
        self.section_agent = widgets.HTML()
        self.section_conversation = widgets.HTML()
        self.section_reply = widgets.HTML()
        self.section_history = widgets.HTML()
        self.section_state = widgets.HTML()
        self.section_workflow = widgets.HTML()
        self.section_existing = widgets.HTML()
        self.project_details = widgets.HTML()
        self._refresh_language_labels()

        self.prepare_button.on_click(self._prepare)
        self.upload_button.on_click(self._upload)
        self.init_button.on_click(self._initialize)
        self.send_button.on_click(self._send)
        self.clear_button.on_click(self._clear)
        self.validate_button.on_click(
            self._validate_current
        )

        self.confirm_button.on_click(self._confirm)
        self.generate_button.on_click(self._generate)
        self.existing_button.on_click(self._validate_existing)

        self._refresh_controls()


    def _response_text(self, response, *, status=None):
        return response_text(
            response,
            status=status,
            translator=self.translator,
        )

    def _refresh_language_labels(self):
        t = self.translator
        self.upload.description = t("app.select_files")
        self.replace_uploads.description = t("app.replace_uploads")
        self.prepare_button.description = t("app.prepare_nodes")
        self.upload_button.description = t("app.save_uploads")
        self.init_button.description = t("app.start_agent")
        self.entry.placeholder = t("app.message_placeholder")
        self.send_button.description = t("app.send")
        self.clear_button.description = t("app.clear")
        self.validate_button.description = t("app.validate")
        self.confirm_button.description = t("app.confirm")
        self.generate_button.description = t("app.generate")
        self.replace_toml.description = t("app.replace_toml")
        self.existing_button.description = t("app.validate_existing")

        self.existing_name.description = t("common.project") + ":"

        self.section_project.value = "<h3>" + escape(t("app.section_project")) + "</h3>"
        self.section_agent.value = "<h3>" + escape(t("app.section_agent")) + "</h3>"
        self.section_conversation.value = "<h3>" + escape(t("app.section_conversation")) + "</h3>"
        self.section_reply.value = "<h3>" + escape(t("app.section_reply")) + "</h3>"
        self.section_history.value = "<h3>" + escape(t("app.section_history")) + "</h3>"
        self.section_state.value = "<h3>" + escape(t("app.section_state")) + "</h3>"
        self.section_workflow.value = "<h3>" + escape(t("app.section_workflow")) + "</h3>"
        self.section_existing.value = "<h3>" + escape(t("app.section_existing")) + "</h3>"

        self.project_details.value = (
            "<p>" + escape(t("common.project")) + ": <code>"
            + escape(str(self.state.project_root))
            + "</code><br>"
            + escape(t("app.sources")) + ": <code>"
            + escape(str(self.state.data_root))
            + "</code></p>"
        )

    def refresh_language(self):
        """Refresh communication language without resetting the session."""
        if self.state.agent is not None:
            self.state.agent.set_language(
                self.translator.language
            )

        self._refresh_language_labels()
        self._refresh_controls()

    def _refresh_controls(self):

        agent = self.state.agent

        initialized = agent is not None

        ready = bool(
            initialized
            and agent.phase == agent.PHASE_SCENARIO
            and self.state.nodes_ready
            and self.state.conversation_session is not None
        )

        status = {}

        if ready:

            try:

                status = conversation_state(self.state)

            except Exception:

                # Em caso de falha, bloqueia confirmacao e geracao.
                status = {}

        complete = (
            ready
            and status.get("nodes_ready") is True
            and status.get("valid") is True
            and status.get("complete") is True
            and not status.get("errors")
            and not status.get("missing")
        )

        confirmed = (
            complete
            and status.get("confirmed") is True
        )

        self.init_button.disabled = initialized

        self.send_button.disabled = not initialized
        self.entry.disabled = not initialized

        self.validate_button.disabled = not ready

        self.confirm_button.disabled = (
            not complete or confirmed
        )

        self.generate_button.disabled = not confirmed

        if not initialized:

            self.phase_indicator.value = (
                "<b>" + escape(self.translator("app.phase")) + ":</b> " + escape(self.translator("app.phase_not_initialized"))
            )

        elif (
            agent.phase == agent.PHASE_NODES
            and callable(getattr(agent, "_awaiting_poles", None))
            and agent._awaiting_poles()
        ):

            detail = {
                "pt": "Nós validados — preparação do inventário de postes.",
                "en": "Nodes validated — preparing pole inventory.",
                "es": "Nodos validados — preparación del inventario de postes.",
            }[self.translator.language]

            self.phase_indicator.value = (
                "<b>NODES / MESH:</b> " + escape(detail)
            )

        elif agent.phase == agent.PHASE_NODES:

            self.phase_indicator.value = (
                "<b>" + escape(self.translator("app.phase_nodes")) + ":</b> " + escape(self.translator("app.phase_nodes_detail"))
            )

        elif ready:

            count = len(self.state.validated_rows)

            if confirmed:

                detail = self.translator("app.phase_confirmed")

            elif complete:

                detail = self.translator("app.phase_complete")

            else:

                detail = self.translator("app.phase_in_progress")

            self.phase_indicator.value = (
                "<b>" + escape(self.translator("app.phase_scenario")) + ":</b> " + escape(self.translator("app.phase_validated_nodes", count=count, detail=detail))
            )

        else:

            self.phase_indicator.value = (
                "<b>" + escape(self.translator("app.phase_scenario")) + ":</b> " + escape(self.translator("app.phase_pending_nodes"))
            )

        # Atualiza os resultados operacionais somente na
        # transicao para um inventario validado.
        previous_ready = getattr(
            self, "_previous_nodes_ready", False
        )

        if ready and not previous_ready:

            self._refresh_validated_inventory_outputs()

        self._previous_nodes_ready = ready

        self.template_panel.refresh()
        self.scenario_template_panel.refresh()

        callback = getattr(
            self, "on_project_files_changed", None
        )

        if callback is not None:
            callback()

    def _refresh_validated_inventory_outputs(self):
        """Atualiza os resultados operacionais apos validar o inventario."""

        count = len(self.state.validated_rows)

        with self.nodes_output:

            self.nodes_output.clear_output(wait=True)

            print(
                self.translator("operation.validated_nodes"),
                count,
            )

        with self.init_output:

            self.init_output.clear_output(wait=True)

            print(
                self.translator("operation.agent_scenario")
            )

            print(
                self.translator("operation.validated_nodes"),
                count,
            )

            sections = getattr(
                self.state.agent,
                "domain_context_sections",
                (),
            )

            if sections:

                print(
                    self.translator("operation.plugin_context"),
                    ", ".join(sections),
                )


    def _prepare_current_nodes(self):

        agent = self.state.agent

        if agent is None:

            return prepare_nodes(self.state, translator=self.translator)

        if agent.phase == agent.PHASE_NODES:

            # Recria somente o compilador para detectar
            # novas configuracoes em data/.
            # O agente e seu historico sao preservados.

            from cisei_scenario_sdk.nodes_compiler import (
                NodesCompiler,
            )

            agent.nodes_compiler = NodesCompiler(
                self.state.project_root
            )

            agent._prepare_nodes_and_activate_scenario()

        ready = synchronize_agent_state(
            self.state
        )

        if ready:

            print(
                self.translator("app.nodes_validated"),
                self.state.nodes_path,
            )

            print(
                self.translator("app.nodes_count"),
                len(self.state.validated_rows),
            )

        elif (
            callable(getattr(agent, "_awaiting_poles", None))
            and agent._awaiting_poles()
        ):

            print({
                "pt": "nodes.csv validado. Aguardando poles.csv.",
                "en": "nodes.csv validated. Waiting for poles.csv.",
                "es": "nodes.csv validado. Esperando poles.csv.",
            }[self.translator.language])

        else:

            print(
                self.translator("app.nodes_not_ready")
            )

        return ready

    def _prepare(self, _):
        with self.nodes_output:
            self.nodes_output.clear_output(wait=True)
            try:

                self._prepare_current_nodes()

            except Exception as exc:

                self.state.nodes_ready = False

                print(
                    self.translator("app.prepare_blocked", error=f"{type(exc).__name__}: {exc}")
                )

        self._refresh_controls()

        if self.state.agent is not None:

            self._show_state()

    def _upload(self, _):
        with self.nodes_output:
            self.nodes_output.clear_output(wait=True)
            try:
                entries = uploaded_entries(self.upload.value)
                if entries:
                    save_uploads(self.state, entries, overwrite=self.replace_uploads.value, translator=self.translator)
                else:
                    print(self.translator("app.no_new_files"))
                if (
                    entries
                    and self.state.agent is not None
                    and self.state.agent.phase
                    == self.state.agent.PHASE_NODES
                ):

                    self.state.agent.pending_nodes_mapping = None
                    self.state.agent.pending_nodes_inventory = None

                    if hasattr(
                        self.state.agent, "pending_poles_inventory"
                    ):
                        self.state.agent.pending_poles_inventory = None
                    self.state.agent.pending_question = None

                    print(
                        self.translator("app.proposal_invalidated")
                    )

                self._prepare_current_nodes()

            except Exception as exc:

                self.state.nodes_ready = False

                print(
                    self.translator("app.upload_failed", error=f"{type(exc).__name__}: {exc}")
                )

        self._refresh_controls()

        if self.state.agent is not None:

            self._show_state()

    def _initialize(self, _):
        try:
            with self.init_output:
                self.init_output.clear_output(wait=True)
                try:
                    if self.state.agent is not None:
                        print(self.translator("app.agent_initialized"))

                        synchronize_agent_state(
                            self.state
                        )

                        self._show_state()

                        return
                    initialize_agent(self.state, translator=self.translator)
                    self._show_state()
                except Exception as exc:
                    print(self.translator("app.init_blocked", error=f"{type(exc).__name__}: {exc}"))

                finally:

                    self._refresh_controls()

        finally:
            self._refresh_controls()

    def _show_state(self):

        self._refresh_controls()

        with self.state_output:
            self.state_output.clear_output(wait=True)
            try:
                print(json.dumps(conversation_state(self.state), indent=2, ensure_ascii=False, default=str))
            except Exception as exc:
                print(self.translator("app.state_unavailable", error=f"{type(exc).__name__}: {exc}"))

    def _history(self, message, answer):
        with self.history_output:
            print("=" * 72)
            print(self.translator("app.history_user"))
            print("=" * 72)
            print(message)
            print("\n" + "=" * 72)
            print(self.translator("app.history_agent"))
            print("=" * 72)
            print(answer)
            print()

    def _send(self, _):
        try:
            message = self.entry.value.strip()
            if not message:
                return
            self.reply_output.clear_output(wait=True)
            with self.reply_output:
                print(self.translator("app.section_reply"))
                print("=" * 48)
                try:
                    result = chat(
                        self.state,
                        message,
                    )

                    answer = self._response_text(result, status=conversation_state(self.state))
                except Exception as exc:
                    answer = self.translator("app.error", error=f"{type(exc).__name__}: {exc}")
                print(answer)
            self._history(message, answer)
            self.entry.value = ""
            self._show_state()

        finally:
            self._refresh_controls()

    def _clear(self, _):
        # Mantém o estado interno do agente, exatamente como o notebook original.
        self.reply_output.clear_output()
        self.history_output.clear_output()
        self.state_output.clear_output()

    def _confirm(self, _):
        try:
            with self.action_output:
                self.action_output.clear_output(wait=True)
                try:
                    require_scenario_ready(
                        self.state
                    )

                    result = confirm(self.state, translator=self.translator)
                    answer = self._response_text(result, status=conversation_state(self.state))
                    print(answer)
                    self._history(self.translator("app.history_confirmation"), answer)
                    self._show_state()
                except Exception as exc:
                    print(self.translator("app.confirm_blocked", error=f"{type(exc).__name__}: {exc}"))

        finally:
            self._refresh_controls()

    def _generate(self, _):
        try:
            with self.action_output:
                self.action_output.clear_output(wait=True)
                try:
                    require_scenario_ready(
                        self.state
                    )

                    generate(self.state, overwrite=self.replace_toml.value,
                             base_url=self.sdk_base_url, workspace=self.state.workspace, translator=self.translator)
                except Exception as exc:
                    print(self.translator("app.generate_blocked", error=f"{type(exc).__name__}: {exc}"))

        finally:
            self._refresh_controls()

    def _validate_current(self, _):

        with self.action_output:

            self.action_output.clear_output(wait=True)

            try:

                require_scenario_ready(self.state)

                report = validate_current(self.state, translator=self.translator)

                if report["validation_ok"]:

                    print(
                        self.translator("app.validation_ok")
                    )

                else:

                    print(
                        self.translator("app.validation_pending")
                    )

                print()

                print(
                    self._response_text(
                        {
                            "action": "collect_missing_fields",
                            "missing": report["missing"],
                        },
                        status={
                            **conversation_state(self.state),
                            "valid": (
                                report["valid"]
                                and not report["errors"]
                            ),
                            "complete": report["validation_ok"],
                            "confirmed": (
                                report["confirmed"]
                                and report["validation_ok"]
                            ),
                            "errors": report["errors"],
                            "missing": report["missing"],
                            "warnings": report["warnings"],
                        },
                    )
                )

                print()

                print(self.translator("app.technical_diagnostic"))

                print(
                    json.dumps(
                        report,
                        indent=2,
                        ensure_ascii=False,
                        default=str,
                    )
                )

            except Exception as exc:

                print(
                    self.translator("app.validation_blocked", error=f"{type(exc).__name__}: {exc}")
                )

        self._refresh_controls()

    def _validate_existing(self, _):
        with self.existing_output:
            self.existing_output.clear_output(wait=True)
            try:
                report = validate_existing(self.existing_name.value, self.state.workspace / "projects",
                                           base_url=self.sdk_base_url, workspace=self.state.workspace, translator=self.translator)
                print(self.translator("app.result"), self.translator("app.sdk_approved") if report["sdk_ok"] else self.translator("app.sdk_rejected"))
                print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
            except Exception as exc:
                print(self.translator("app.validation_failed", error=f"{type(exc).__name__}: {exc}"))

    def render(self):

        state = self.state

        display(widgets.VBox([

            self.section_project,

            self.project_details,

            self.upload,
            self.replace_uploads,

            widgets.HBox([
                self.upload_button,
                self.prepare_button,
            ]),

            self.nodes_output,

            self.section_agent,

            self.init_button,
            self.init_output,
            self.phase_indicator,

            self.section_conversation,

            self.template_panel.widget,
            self.scenario_template_panel.widget,

            self.entry,

            widgets.HBox([
                self.send_button,
                self.clear_button,
            ]),

            self.section_reply,

            self.reply_output,

            self.section_history,

            self.history_output,

            self.section_state,

            self.state_output,

            self.section_workflow,

            widgets.HBox([
                self.validate_button,
                self.confirm_button,
                self.generate_button,
            ]),

            self.replace_toml,
            self.action_output,

            self.section_existing,

            self.existing_name,
            self.existing_button,
            self.existing_output,

        ]))

        # Preserva a preparacao deterministica inicial.
        # O agente somente inicia mediante acao explicita.
        self._prepare(None)

        self._refresh_controls()

        return self
