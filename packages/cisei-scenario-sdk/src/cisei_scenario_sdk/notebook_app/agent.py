import json
from .provenance import update_preparation_report
from cisei_scenario_sdk.scenario_agent_openai import create_scenario_agent_openai
from cisei_scenario_sdk.scenario_domain.providers import CISEIPluginDomainContextProvider

DOMAIN_CONTEXT_SECTIONS = ("scenario_format", "assistant_workflow", "design_gaps_and_decisions")
INSTANCE_BINDING = {"source": "nodes.csv", "format": "csv", "profile_column": "device_profile"}


def synchronize_agent_state(state):
    """Sincroniza a interface sem reinicializar o agente."""

    state.nodes_ready = False

    if state.agent is None:

        state.conversation_session = None
        state.validated_rows = []

        return False

    agent = state.agent

    state.compiler = agent.nodes_compiler

    if agent.phase == agent.PHASE_NODES:

        state.conversation_session = None
        state.validated_rows = []

        report = state.compiler.last_report

        update_preparation_report(state, report)

        return False

    if agent.phase != agent.PHASE_SCENARIO:

        raise RuntimeError(
            f"Fase desconhecida: {agent.phase}"
        )

    if agent.scenario_agent is None:

        raise RuntimeError(
            "ScenarioAgent ainda indisponivel."
        )

    state.nodes_path = (
        state.project_root / "nodes.csv"
    )

    rows = state.compiler.read_csv(
        state.nodes_path
    )

    session = (
        agent.scenario_agent
        .conversation.session
    )

    current = session.builder.spec.get(
        "instances", {}
    )

    # Aplica o binding somente quando necessario.
    # Evita invalidar confirmacoes a cada mensagem.

    if any(
        current.get(key) != expected
        for key, expected
        in INSTANCE_BINDING.items()
    ):

        if state.conversation_session is session:

            raise RuntimeError(
                "Binding de instances alterado "
                "durante a conversa."
            )

        if callable(
            getattr(session, "update", None)
        ):

            session.update({
                "instances": INSTANCE_BINDING
            })

        else:

            session.builder.update({
                "instances": INSTANCE_BINDING
            })

    current = session.builder.spec.get(
        "instances", {}
    )

    for key, expected in INSTANCE_BINDING.items():

        if current.get(key) != expected:

            raise RuntimeError(
                f"instances.{key} deveria ser "
                f"{expected!r}"
            )

    state.validated_rows = rows

    state.conversation_session = session

    report = state.compiler.last_report

    update_preparation_report(state, report)

    state.nodes_ready = True

    return True


def initialize_agent(state, *, translator=None):
    from ..i18n import Translator

    t = translator if translator is not None else Translator()


    if state.agent is not None:

        synchronize_agent_state(state)

        return state.agent

    provider = CISEIPluginDomainContextProvider()

    agent = create_scenario_agent_openai(
        state.project_root,
        domain_context_provider=provider,
        language=t.language,
        preferred_technology=state.preferred_technology,
        **(
            {"preferred_planner": state.preferred_planner}
            if getattr(state, "preferred_planner", None) is not None
            else {}
        ),
    )

    state.agent = agent

    try:

        synchronize_agent_state(state)

    except Exception:

        state.agent = None
        state.conversation_session = None
        state.nodes_ready = False
        state.validated_rows = []

        raise

    if state.nodes_ready:

        print(
            t("operation.agent_scenario")
        )

        print(
            t("operation.validated_nodes"),
            len(state.validated_rows),
        )

    else:

        print(
            t("operation.agent_nodes")
        )

        print(
            t("operation.deterministic_pending")
        )

        print(
            t("operation.investigate_sources")
        )

    print(
        t("operation.plugin_context"),
        ", ".join(agent.domain_context_sections),
    )

    return agent


def conversation_state(state):

    if state.agent is None:

        raise RuntimeError(
            "Agente ainda nao inicializado."
        )

    result = dict(
        state.agent.scenario_state
    )

    result["phase"] = state.agent.phase

    result["nodes_ready"] = (
        state.nodes_ready
    )

    result["validated_nodes"] = len(
        state.validated_rows
    )

    if state.agent.phase == state.agent.PHASE_NODES:

        result["mapping_pending"] = (
            state.agent.pending_nodes_mapping
            is not None
        )

        result["inventory_pending"] = (
            getattr(
                state.agent,
                "pending_nodes_inventory",
                None,
            )
            is not None
        )

    return result


def chat(state, message):

    message = str(message).strip()

    if not message:

        return None

    if state.agent is None:

        raise RuntimeError(
            "Inicialize o agente antes de enviar "
            "mensagens."
        )

    # Se o CSV foi preparado externamente, ativa
    # a sessao antes de processar a mensagem.

    if state.agent.phase == state.agent.PHASE_NODES:

        state.agent._prepare_nodes_and_activate_scenario()

    synchronize_agent_state(state)

    try:

        return state.agent.chat(message)

    finally:

        synchronize_agent_state(state)


def require_scenario_ready(state):
    """Protecao obrigatoria das acoes de cenario."""

    if not synchronize_agent_state(state):

        raise RuntimeError(
            "Construa e valide nodes.csv antes "
            "de confirmar ou gerar scenario.toml."
        )

    return state.conversation_session



_INVENTORY_LABELS = {
    "pt": {
        "proposal": "Proposta de inventário gerado",
        "specification": "Especificação declarativa",
        "preview": "Resultado da geração experimental",
        "provenance": "Arquivo de proveniência",
        "pending": "Nenhum arquivo definitivo foi publicado.",
    },
    "en": {
        "proposal": "Generated inventory proposal",
        "specification": "Declarative specification",
        "preview": "Experimental generation result",
        "provenance": "Provenance file",
        "pending": "No final files have been published.",
    },
    "es": {
        "proposal": "Propuesta de inventario generado",
        "specification": "Especificación declarativa",
        "preview": "Resultado de la generación experimental",
        "provenance": "Archivo de procedencia",
        "pending": "No se han publicado archivos definitivos.",
    },
}


def response_text(response, *, status=None, translator=None):
    from ..i18n import Translator

    t = translator if translator is not None else Translator()
    if isinstance(response, dict):
        action = response.get("action")


        if action in {
            "poles_pending",
            "propose_poles_inventory",
            "poles_ready",
        }:

            labels = {
                "pt": {
                    "pending": "Nós validados. Inventário de postes pendente.",
                    "proposal": "Proposta de inventário de postes",
                    "mapping": "Mapeamento declarativo dos postes",
                    "preview": "Resultado da compilação experimental",
                    "approval": "Comando de confirmação",
                    "unpublished": "Nenhum arquivo definitivo de postes foi publicado.",
                    "ready": "Inventário de postes validado e publicado.",
                    "scenario": "Início da configuração técnica do cenário.",
                },
                "en": {
                    "pending": "Nodes validated. Pole inventory pending.",
                    "proposal": "Pole inventory proposal",
                    "mapping": "Declarative pole mapping",
                    "preview": "Experimental compilation result",
                    "approval": "Confirmation command",
                    "unpublished": "No final pole inventory files have been published.",
                    "ready": "Pole inventory validated and published.",
                    "scenario": "Starting technical scenario configuration.",
                },
                "es": {
                    "pending": "Nodos validados. Inventario de postes pendiente.",
                    "proposal": "Propuesta de inventario de postes",
                    "mapping": "Mapeo declarativo de postes",
                    "preview": "Resultado de la compilación experimental",
                    "approval": "Comando de confirmación",
                    "unpublished": "No se han publicado archivos definitivos de postes.",
                    "ready": "Inventario de postes validado y publicado.",
                    "scenario": "Inicio de la configuración técnica del escenario.",
                },
            }[t.language]

            def formatted(value):
                return json.dumps(
                    value,
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                )

            if action == "poles_pending":

                sections = [
                    labels["pending"],
                    str(response.get("nodes_path", "")),
                ]

            elif action == "propose_poles_inventory":

                sections = [
                    labels["proposal"],
                    str(response.get("explanation", "")),
                    labels["mapping"],
                    formatted(response.get("mapping", {})),
                    labels["preview"],
                    formatted(response.get("preview", {})),
                    labels["unpublished"],
                    labels["approval"] + ":",
                    str(response.get("confirmation_command", "")),
                ]

            else:

                sections = [
                    labels["ready"],
                    str(response.get("poles_path", "")),
                    formatted(response.get("publication", {})),
                    labels["scenario"],
                ]

            sections.append(
                str(response.get("question", ""))
            )

            return "\\n\\n".join(
                section for section in sections
                if section.strip()
            )

        if action == "propose_nodes_inventory":

            labels = _INVENTORY_LABELS[t.language]

            sections = [
                labels["proposal"],
                "",
                str(response.get("explanation", "")),
                "",
                labels["specification"],
                json.dumps(
                    response.get("specification", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                labels["preview"],
                json.dumps(
                    response.get("preview", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                labels["pending"],
                "",
                str(response.get("question", "")),
            ]

            return "\n".join(sections)

        if action == "propose_nodes_mapping":

            sections = [
                t("response.mapping_proposal"),
                "",
                str(response.get("explanation", "")),
                "",
                t("response.declarative_mapping"),
                json.dumps(
                    response.get("mapping", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                t("response.experimental_compilation"),
                json.dumps(
                    response.get("preview", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                t("response.no_final_files"),
                "",
                str(response.get("question", "")),
            ]

            return "\n".join(sections)

        if action == "nodes_ready":

            sections = [
                t("response.nodes_ready"),
                "",
                t("response.file", path=response.get("nodes_path")),
                *(
                    [
                        t(
                            "response.configuration",
                            path=response["config_path"],
                        )
                    ]
                    if response.get("config_path")
                    else []
                ),
                *(
                    [
                        _INVENTORY_LABELS[t.language]["provenance"]
                        + ": "
                        + str(response["provenance_path"])
                    ]
                    if response.get("provenance_path")
                    else []
                ),
                "",
                json.dumps(
                    response.get("preview", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                t("response.scenario_phase"),
                "",
                str(response.get("question", "")),
            ]

            return "\n".join(sections)


        if action == "answer_user":

            message = response.get("message")

            if isinstance(message, str) and message.strip():
                return message.strip()

            return t("response.no_text")

        if action in {
            "update_scenario",
            "collect_missing_fields",
        }:

            sections = []

            message = response.get("assistant_message")

            if isinstance(message, str) and message.strip():
                sections.append(message.strip())

            effective = (
                status
                if isinstance(status, dict)
                else {}
            )

            if effective.get("nodes_ready") is False:

                sections.append(
                    t("response.inventory_pending")
                )

                return "\n\n".join(sections)

            missing = effective.get(
                "missing",
                response.get("missing", []),
            )

            descriptions = {
                "scenario.working_crs":
                    t("response.working_crs"),
                "antennas.<at_least_one>":
                    t("response.antennas"),
                "interfaces.<at_least_one>":
                    t("response.interfaces"),
                "devices.<at_least_one>":
                    t("response.devices"),
                "metrics.<at_least_one>":
                    t("response.metrics"),
                "instances.source":
                    t("response.instances_source"),
                "instances.format":
                    t("response.instances_format"),
                "instances.profile_column":
                    t("response.profile_column"),
            }

            if (
                effective.get("valid") is True
                and effective.get("complete") is True
            ):

                if effective.get("confirmed") is True:

                    sections.append(
                        t("response.valid_complete_confirmed")
                    )

                else:

                    sections.append(
                        t("response.valid_complete")
                    )

            elif isinstance(missing, list) and missing:

                pending = []

                for field in missing:

                    if not isinstance(field, str):
                        continue

                    description = descriptions.get(
                        field,
                        t("response.technical_field", field=field),
                    )

                    if description not in pending:
                        pending.append(description)

                if pending:

                    sections.append(
                        t("response.pending_fields")
                        + "\n".join(
                            f"- {item}" for item in pending
                        )
                    )

            if effective.get("errors"):

                sections.append(
                    t("response.validation_errors")
                )

            if not sections:

                sections.append(
                    t("response.processed")
                )

            return "\n\n".join(sections)

        if action == "ask_user" and response.get("question"):
            return str(response["question"])
        if action == "confirm":

            if not isinstance(status, dict):
                return (
                    t("response.confirmation_unverified")
                )

            if status.get("nodes_ready") is False:
                return (
                    t("response.confirmation_nodes_pending")
                )

            if status.get("valid") is not True:
                return (
                    t("response.confirmation_invalid")
                )

            if status.get("complete") is not True:
                return (
                    t("response.confirmation_incomplete")
                )

            if status.get("confirmed") is not True:
                request = response.get("request")

                if (
                    isinstance(request, dict)
                    and request.get("type") == "confirmation"
                    and response.get("confirmation_succeeded") is not False
                    and status.get("nodes_ready") is True
                ):
                    return (
                        t("response.confirmation_requested")
                    )

                return (
                    t("response.not_confirmed")
                )

            return (
                t("response.confirmed")
            )

        messages = {"update_scenario": t("response.update_processed"),
                    "finalize": t("response.finalized")}
        if action in messages:
            return messages[action]
    if isinstance(response, (dict, list)):
        return json.dumps(response, indent=2, ensure_ascii=False, default=str)
    return str(response) if response is not None else t("response.no_content")
