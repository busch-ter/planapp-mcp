import json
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

        state.preparation_report = (
            report.as_dict()
            if report is not None
            else None
        )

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

    state.preparation_report = (
        report.as_dict()
        if report is not None
        else None
    )

    state.nodes_ready = True

    return True


def initialize_agent(state):

    if state.agent is not None:

        synchronize_agent_state(state)

        return state.agent

    provider = CISEIPluginDomainContextProvider()

    agent = create_scenario_agent_openai(
        state.project_root,
        domain_context_provider=provider,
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
            "ScenarioAgentOpenAI inicializado "
            "na fase SCENARIO."
        )

        print(
            "Nos validados:",
            len(state.validated_rows),
        )

    else:

        print(
            "ScenarioAgentOpenAI inicializado "
            "na fase NODES."
        )

        print(
            "A preparacao deterministica nao "
            "produziu um nodes.csv valido."
        )

        print(
            "Utilize o campo de mensagens para "
            "investigar as fontes e complementar "
            "as informacoes necessarias."
        )

    print(
        "Contexto do plugin:",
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


def response_text(response, *, status=None):
    if isinstance(response, dict):
        action = response.get("action")

        if action == "propose_nodes_mapping":

            sections = [
                "PROPOSTA DE MAPEAMENTO DO nodes.csv",
                "",
                str(response.get("explanation", "")),
                "",
                "MAPEAMENTO DECLARATIVO",
                json.dumps(
                    response.get("mapping", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                "RESULTADO DA COMPILACAO EXPERIMENTAL",
                json.dumps(
                    response.get("preview", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                "Nenhum arquivo definitivo foi criado.",
                "",
                str(response.get("question", "")),
            ]

            return "\n".join(sections)

        if action == "nodes_ready":

            sections = [
                "nodes.csv CONSTRUIDO E VALIDADO",
                "",
                f"Arquivo: {response.get('nodes_path')}",
                f"Configuracao: {response.get('config_path')}",
                "",
                json.dumps(
                    response.get("preview", {}),
                    indent=2,
                    ensure_ascii=False,
                    default=str,
                ),
                "",
                "Fase atual: SCENARIO",
                "",
                str(response.get("question", "")),
            ]

            return "\n".join(sections)


        if action == "answer_user":

            message = response.get("message")

            if isinstance(message, str) and message.strip():
                return message.strip()

            return "O agente não retornou uma resposta textual."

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
                    "O inventário nodes.csv ainda não está pronto."
                )

                return "\n\n".join(sections)

            missing = effective.get(
                "missing",
                response.get("missing", []),
            )

            descriptions = {
                "scenario.working_crs":
                    "Sistema de coordenadas de trabalho (CRS).",
                "antennas.<at_least_one>":
                    "Características e perfis das antenas.",
                "interfaces.<at_least_one>":
                    "Interfaces de rádio, frequência, potência "
                    "e associação às antenas.",
                "devices.<at_least_one>":
                    "Perfis técnicos dos equipamentos e suas interfaces.",
                "metrics.<at_least_one>":
                    "Métrica de avaliação dos enlaces.",
                "instances.source":
                    "Arquivo de origem das instâncias.",
                "instances.format":
                    "Formato do arquivo de instâncias.",
                "instances.profile_column":
                    "Coluna que identifica os perfis dos equipamentos.",
            }

            if (
                effective.get("valid") is True
                and effective.get("complete") is True
            ):

                if effective.get("confirmed") is True:

                    sections.append(
                        "O cenário está válido, completo e confirmado."
                    )

                else:

                    sections.append(
                        "O cenário está válido e completo. "
                        "Revise os parâmetros e confirme quando "
                        "estiver de acordo."
                    )

            elif isinstance(missing, list) and missing:

                pending = []

                for field in missing:

                    if not isinstance(field, str):
                        continue

                    description = descriptions.get(
                        field,
                        f"Definição técnica de {field}.",
                    )

                    if description not in pending:
                        pending.append(description)

                if pending:

                    sections.append(
                        "Ainda precisamos definir:\n"
                        + "\n".join(
                            f"- {item}" for item in pending
                        )
                    )

            if effective.get("errors"):

                sections.append(
                    "Existem inconsistências na validação. "
                    "Consulte os detalhes técnicos do estado do cenário."
                )

            if not sections:

                sections.append(
                    "Informações processadas. "
                    "Consulte o estado atual do cenário."
                )

            return "\n\n".join(sections)

        if action == "ask_user" and response.get("question"):
            return str(response["question"])
        if action == "confirm":

            if not isinstance(status, dict):
                return (
                    "Confirmação solicitada, mas o estado "
                    "efetivo da sessão não foi verificado."
                )

            if status.get("nodes_ready") is False:
                return (
                    "Confirmação bloqueada: "
                    "nodes.csv ainda não está pronto."
                )

            if status.get("valid") is not True:
                return (
                    "Cenário não confirmado: "
                    "a validação não foi aprovada. "
                    "Consulte o estado atual do cenário."
                )

            if status.get("complete") is not True:
                return (
                    "Cenário não confirmado: "
                    "existem parâmetros pendentes. "
                    "Consulte o estado atual do cenário."
                )

            if status.get("confirmed") is not True:
                return (
                    "Cenário não confirmado. "
                    "A solicitação foi processada, "
                    "mas a sessão permanece sem confirmação."
                )

            return (
                "Cenário confirmado com sucesso. "
                "A sessão está válida, completa e confirmada."
            )

        messages = {"update_scenario": "Informações recebidas e encaminhadas para validação. Consulte o estado atual do cenário abaixo.",
                    "finalize": "Finalização processada. Verifique scenario.toml."}
        if action in messages:
            return messages[action]
    if isinstance(response, (dict, list)):
        return json.dumps(response, indent=2, ensure_ascii=False, default=str)
    return str(response) if response is not None else "O agente não retornou conteúdo."
