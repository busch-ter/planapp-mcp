"""Editable SCENARIO conversation templates.

Technology-specific guidance derived from validated inventory
evidence and the bundled CISEI engineering references.

No LLM calls, project writes, engineering defaults,
scenario confirmation or planning execution.
"""

from __future__ import annotations

import json

from .conversation_templates import (
    TemplateContext,
    TemplateMessage,
    TemplatePhase,
    TemplateSequence,
)


_TECH_LABELS = {
    "lte": "LTE",
    "lorawan": "LoRaWAN",
    "wisun": "Wi-SUN",
    "fhss": "FHSS",
    "dts": "DTS",
}


_PLACEHOLDERS = {
    "pt": "[PREENCHER]",
    "en": "[FILL IN]",
    "es": "[COMPLETAR]",
}


_COMMON = {
    "overview": {
        "pt": (
            "Caracterização do cenário",
            "Vamos construir o scenario.toml do projeto {project}. "
            "Utilize o nodes.csv validado como inventário de referência.\n\n"
            "Perfis existentes:\n{inventory}\n\n"
            "Tecnologias identificadas semanticamente ou declaradas pelo usuário: {technologies}.\n{explicit_assignments}"
            "Preserve os nomes dos perfis e os dados das instâncias. "
            "Utilize as referências do contextualizador CISEI. "
            "Não assuma parâmetros técnicos ainda não informados."
        ),
        "en": (
            "Scenario characterization",
            "Let us build scenario.toml for project {project}. "
            "Use the validated nodes.csv as the reference inventory.\n\n"
            "Existing profiles:\n{inventory}\n\n"
            "Semantically identified or user-declared technologies: {technologies}.\n{explicit_assignments}"
            "Preserve profile names and instance data. "
            "Use the CISEI engineering context references. "
            "Do not assume unspecified engineering parameters."
        ),
        "es": (
            "Caracterización del escenario",
            "Construyamos scenario.toml para el proyecto {project}. "
            "Utilice el nodes.csv validado como inventario de referencia.\n\n"
            "Perfiles existentes:\n{inventory}\n\n"
            "Tecnologías identificadas semánticamente o declaradas por el usuario: {technologies}.\n{explicit_assignments}"
            "Conserve los nombres de perfiles y los datos de las instancias. "
            "Utilice las referencias del contextualizador CISEI. "
            "No suponga parámetros técnicos no especificados."
        ),
    },

    "clarify": {
        "pt": (
            "Esclarecer tecnologias",
            "O nodes.csv contém os seguintes perfis cuja tecnologia "
            "não pôde ser identificada de forma inequívoca:\n\n"
            "{unresolved}\n\n"
            "As tecnologias correspondentes são:\n{assignments}\n\n"
            "Não renomeie os perfis nem altere o nodes.csv. "
            "Verifique a compatibilidade das tecnologias declaradas "
            "com as referências e capacidades do planejador."
        ),
        "en": (
            "Clarify technologies",
            "The following nodes.csv profiles have unresolved "
            "technology identification:\n\n"
            "{unresolved}\n\n"
            "Their corresponding technologies are:\n{assignments}\n\n"
            "Do not rename profiles or modify nodes.csv. "
            "Check declared technologies against the engineering "
            "references and planner capabilities."
        ),
        "es": (
            "Aclarar tecnologías",
            "Los siguientes perfiles de nodes.csv tienen una "
            "identificación tecnológica no concluyente:\n\n"
            "{unresolved}\n\n"
            "Sus tecnologías correspondientes son:\n{assignments}\n\n"
            "No cambie los nombres de perfiles ni modifique nodes.csv. "
            "Compruebe las tecnologías declaradas con las referencias "
            "y capacidades del planificador."
        ),
    },

    "coordinates": {
        "pt": (
            "Sistema de coordenadas",
            "O sistema de coordenadas de trabalho do cenário "
            "é {fill}.\n"
            "Valide o CRS informado e sua adequação à região "
            "do inventário. Utilize-o em scenario.working_crs. "
            "Preserve as coordenadas geográficas originais."
        ),
        "en": (
            "Coordinate reference system",
            "The scenario working coordinate reference system "
            "is {fill}.\n"
            "Validate the specified CRS and its suitability "
            "for the inventory region. Set scenario.working_crs. "
            "Preserve the original geographic coordinates."
        ),
        "es": (
            "Sistema de coordenadas",
            "El sistema de coordenadas de trabajo del escenario "
            "es {fill}.\n"
            "Valide el CRS indicado y su adecuación a la región "
            "del inventario. Utilícelo en scenario.working_crs. "
            "Conserve las coordenadas geográficas originales."
        ),
    },

    "review": {
        "pt": (
            "Revisão e validação",
            "Revise a configuração completa do cenário, incluindo "
            "scenario, antennas, interfaces, devices, metrics e instances, "
            "além das seções opcionais pertinentes.\n\n"
            "Verifique a correspondência entre todos os device_profile "
            "do nodes.csv e os dispositivos definidos no cenário.\n"
            "Utilize nodes.csv como instances.source, csv como "
            "instances.format e device_profile como "
            "instances.profile_column.\n"
            "Execute somente as validações disponíveis e permitidas "
            "para esta etapa do ScenarioBuilder.\n"
            "Apresente erros, pendências e incompatibilidades. "
            "Não confirme, não finalize e não execute o planejamento."
        ),
        "en": (
            "Review and validation",
            "Review the complete scenario configuration, including "
            "scenario, antennas, interfaces, devices, metrics and instances, "
            "plus relevant optional sections.\n\n"
            "Check that every nodes.csv device_profile corresponds "
            "to a device defined in the scenario.\n"
            "Use nodes.csv as instances.source, csv as "
            "instances.format and device_profile as "
            "instances.profile_column.\n"
            "Perform only validations available and permitted "
            "at this ScenarioBuilder stage.\n"
            "Report errors, missing information and incompatibilities. "
            "Do not confirm, finalize or execute planning."
        ),
        "es": (
            "Revisión y validación",
            "Revise la configuración completa del escenario, incluyendo "
            "scenario, antennas, interfaces, devices, metrics e instances, "
            "además de las secciones opcionales pertinentes.\n\n"
            "Compruebe que cada device_profile de nodes.csv corresponda "
            "a un dispositivo definido en el escenario.\n"
            "Utilice nodes.csv como instances.source, csv como "
            "instances.format y device_profile como "
            "instances.profile_column.\n"
            "Ejecute únicamente las validaciones disponibles y permitidas "
            "en esta etapa del ScenarioBuilder.\n"
            "Presente errores, datos pendientes e incompatibilidades. "
            "No confirme, finalice ni ejecute la planificación."
        ),
    },
}


_TECHNICAL = {
    "antennas": {
        "pt": (
            "Antenas",
            "Defina as antenas da tecnologia {tech} para os perfis "
            "indicados abaixo.\n\n"
            "{profiles}\n\n"
            "Para cada antena, informe identificador, tipo "
            "(omnidirecional ou setorial), ganho em dBi, "
            "azimute e inclinação quando aplicáveis. "
            "Para antenas setoriais, informe também a abertura angular.\n\n"
            "{assignments}\n\n"
            "Não altere as alturas das instâncias existentes no nodes.csv. "
            "Não assuma valores ausentes."
        ),
        "en": (
            "Antennas",
            "Define antennas for {tech} and the profiles below.\n\n"
            "{profiles}\n\n"
            "For each antenna, specify its identifier, type "
            "(omnidirectional or sector), gain in dBi, "
            "azimuth and tilt where applicable. "
            "For sector antennas, also specify beamwidth.\n\n"
            "{assignments}\n\n"
            "Do not change existing instance heights in nodes.csv. "
            "Do not assume missing values."
        ),
        "es": (
            "Antenas",
            "Defina las antenas de {tech} para los perfiles "
            "indicados a continuación.\n\n"
            "{profiles}\n\n"
            "Para cada antena, indique identificador, tipo "
            "(omnidireccional o sectorial), ganancia en dBi, "
            "azimut e inclinación cuando corresponda. "
            "Para antenas sectoriales, indique también la apertura.\n\n"
            "{assignments}\n\n"
            "No modifique las alturas de las instancias en nodes.csv. "
            "No suponga valores ausentes."
        ),
    },

    "interfaces": {
        "pt": (
            "Interfaces de rádio",
            "Defina as interfaces de rádio da tecnologia {tech}.\n\n"
            "{profiles}\n\n"
            "Para cada interface, informe identificador, tecnologia, "
            "frequência em MHz, potência de transmissão em dBm, "
            "antena associada e capacidade de retransmissão "
            "quando aplicável.\n\n"
            "{assignments}\n\n"
            "{guidance}\n\n"
            "Utilize somente campos e valores suportados "
            "pelo contrato do cenário."
        ),
        "en": (
            "Radio interfaces",
            "Define radio interfaces for {tech}.\n\n"
            "{profiles}\n\n"
            "For each interface, specify identifier, technology, "
            "frequency in MHz, transmit power in dBm, "
            "associated antenna and relay capability "
            "where applicable.\n\n"
            "{assignments}\n\n"
            "{guidance}\n\n"
            "Use only fields and values supported "
            "by the scenario contract."
        ),
        "es": (
            "Interfaces de radio",
            "Defina las interfaces de radio de {tech}.\n\n"
            "{profiles}\n\n"
            "Para cada interfaz, indique identificador, tecnología, "
            "frecuencia en MHz, potencia de transmisión en dBm, "
            "antena asociada y capacidad de retransmisión "
            "cuando corresponda.\n\n"
            "{assignments}\n\n"
            "{guidance}\n\n"
            "Utilice únicamente campos y valores compatibles "
            "con el contrato del escenario."
        ),
    },

    "devices": {
        "pt": (
            "Dispositivos e perfis",
            "Defina os dispositivos da tecnologia {tech} "
            "preservando exatamente estes identificadores:\n\n"
            "{profiles}\n\n"
            "Associe cada perfil às interfaces de rádio correspondentes:\n"
            "{assignments}\n\n"
            "Diferencie os perfis pelas funções efetivamente declaradas. "
            "Não substitua os valores de connected, can_route ou rank "
            "das instâncias por valores inferidos."
        ),
        "en": (
            "Devices and profiles",
            "Define devices for {tech}, preserving these exact "
            "profile identifiers:\n\n"
            "{profiles}\n\n"
            "Associate each profile with its radio interfaces:\n"
            "{assignments}\n\n"
            "Distinguish profiles using their explicitly declared roles. "
            "Do not replace instance connected, can_route or rank "
            "values with inferred values."
        ),
        "es": (
            "Dispositivos y perfiles",
            "Defina los dispositivos de {tech}, conservando exactamente "
            "estos identificadores:\n\n"
            "{profiles}\n\n"
            "Asocie cada perfil con sus interfaces de radio:\n"
            "{assignments}\n\n"
            "Distinga los perfiles por sus funciones declaradas. "
            "No sustituya los valores connected, can_route o rank "
            "de las instancias por valores inferidos."
        ),
    },

    "metrics": {
        "pt": (
            "Métricas de avaliação",
            "Defina as métricas para a tecnologia {tech}.\n\n"
            "Especificação ou modelo de métrica: {fill}.\n"
            "Parâmetros e critérios adicionais, se necessários: {fill}.\n\n"
            "{guidance}\n\n"
            "Consulte as especificações disponíveis no contextualizador. "
            "Não invente nomes de métricas nem parâmetros."
        ),
        "en": (
            "Evaluation metrics",
            "Define evaluation metrics for {tech}.\n\n"
            "Metric specification or model: {fill}.\n"
            "Additional parameters and criteria, if needed: {fill}.\n\n"
            "{guidance}\n\n"
            "Consult the available engineering specifications. "
            "Do not invent metric names or parameters."
        ),
        "es": (
            "Métricas de evaluación",
            "Defina las métricas de evaluación para {tech}.\n\n"
            "Especificación o modelo de métrica: {fill}.\n"
            "Parámetros y criterios adicionales, si son necesarios: {fill}.\n\n"
            "{guidance}\n\n"
            "Consulte las especificaciones del contextualizador. "
            "No invente nombres de métricas ni parámetros."
        ),
    },

    "connectivity": {
        "pt": (
            "Arquitetura e conectividade",
            "Caracterize a arquitetura de conectividade de {tech}.\n\n"
            "{profiles}\n\n"
            "{guidance}\n\n"
            "Relações permitidas entre perfis, restrições e regras "
            "adicionais de conectividade: {fill}.\n\n"
            "Preserve os estados de conectividade, roteamento "
            "e rank existentes no nodes.csv. "
            "Não execute o planejador."
        ),
        "en": (
            "Architecture and connectivity",
            "Characterize the connectivity architecture of {tech}.\n\n"
            "{profiles}\n\n"
            "{guidance}\n\n"
            "Allowed profile relationships, restrictions and "
            "additional connectivity rules: {fill}.\n\n"
            "Preserve existing connectivity, routing and rank "
            "values in nodes.csv. Do not execute the planner."
        ),
        "es": (
            "Arquitectura y conectividad",
            "Caracterice la arquitectura de conectividad de {tech}.\n\n"
            "{profiles}\n\n"
            "{guidance}\n\n"
            "Relaciones permitidas entre perfiles, restricciones y "
            "reglas adicionales de conectividad: {fill}.\n\n"
            "Conserve los valores de conectividad, encaminamiento "
            "y rank existentes en nodes.csv. "
            "No ejecute el planificador."
        ),
    },
}


_GUIDANCE = {
    "lte": {
        "pt": {
            "interfaces": (
                "Diferencie interfaces de estações-base e terminais. "
                "Declare separadamente suas frequências, potências "
                "e configurações de antenas."
            ),
            "metrics": (
                "Verifique a aplicabilidade da especificação "
                "lte_tower_node documentada para LTE. "
                "Sua seleção deve ser explicitamente autorizada."
            ),
            "connectivity": (
                "Descreva as relações entre estações-base, "
                "setores e terminais, quando existentes. "
                "Não presuma retransmissão entre terminais."
            ),
        },
        "en": {
            "interfaces": (
                "Distinguish base-station and terminal interfaces. "
                "Declare their frequencies, transmit powers "
                "and antenna configurations separately."
            ),
            "metrics": (
                "Check the applicability of the documented LTE "
                "lte_tower_node specification. "
                "Its selection requires explicit authorization."
            ),
            "connectivity": (
                "Describe relationships between base stations, "
                "sectors and terminals where present. "
                "Do not assume relaying between terminals."
            ),
        },
        "es": {
            "interfaces": (
                "Distinga las interfaces de estaciones base y terminales. "
                "Declare por separado sus frecuencias, potencias "
                "y configuraciones de antenas."
            ),
            "metrics": (
                "Compruebe la aplicabilidad de la especificación "
                "LTE lte_tower_node documentada. "
                "Su selección requiere autorización explícita."
            ),
            "connectivity": (
                "Describa las relaciones entre estaciones base, "
                "sectores y terminales cuando existan. "
                "No suponga retransmisión entre terminales."
            ),
        },
    },

    "lorawan": {
        "pt": {
            "interfaces": (
                "Diferencie gateways e dispositivos finais. "
                "Informe os parâmetros de rádio e, se pertinentes "
                "à métrica suportada, largura de banda e spreading factor."
            ),
            "metrics": (
                "Identifique a métrica compatível com LoRaWAN "
                "e os parâmetros exigidos por sua especificação."
            ),
            "connectivity": (
                "Descreva as relações entre gateways e dispositivos "
                "finais. Não presuma uma arquitetura mesh."
            ),
        },
        "en": {
            "interfaces": (
                "Distinguish gateways and end devices. "
                "Specify radio parameters and, where relevant to "
                "the supported metric, bandwidth and spreading factor."
            ),
            "metrics": (
                "Identify the compatible LoRaWAN metric and "
                "the parameters required by its specification."
            ),
            "connectivity": (
                "Describe relationships between gateways and "
                "end devices. Do not assume a mesh architecture."
            ),
        },
        "es": {
            "interfaces": (
                "Distinga gateways y dispositivos finales. "
                "Indique los parámetros de radio y, si son pertinentes "
                "para la métrica compatible, ancho de banda "
                "y spreading factor."
            ),
            "metrics": (
                "Identifique la métrica compatible con LoRaWAN "
                "y los parámetros exigidos por su especificación."
            ),
            "connectivity": (
                "Describa las relaciones entre gateways y dispositivos "
                "finales. No suponga una arquitectura mesh."
            ),
        },
    },

    "wisun": {
        "pt": {
            "interfaces": (
                "Diferencie border routers, roteadores e medidores "
                "quando essas funções existirem no inventário. "
                "Declare explicitamente as capacidades de retransmissão."
            ),
            "metrics": (
                "Identifique a métrica suportada para os enlaces "
                "Wi-SUN e os parâmetros exigidos pelo modelo."
            ),
            "connectivity": (
                "Caracterize a topologia mesh, os nós de acesso "
                "e as relações de roteamento permitidas. "
                "Não atribua capacidade de roteamento por inferência."
            ),
        },
        "en": {
            "interfaces": (
                "Distinguish border routers, routers and meters "
                "where these roles exist in the inventory. "
                "Explicitly declare relay capabilities."
            ),
            "metrics": (
                "Identify the supported Wi-SUN link metric "
                "and the parameters required by its model."
            ),
            "connectivity": (
                "Characterize the mesh topology, access nodes "
                "and allowed routing relationships. "
                "Do not infer routing capability."
            ),
        },
        "es": {
            "interfaces": (
                "Distinga border routers, routers y medidores "
                "cuando estas funciones existan en el inventario. "
                "Declare explícitamente las capacidades de retransmisión."
            ),
            "metrics": (
                "Identifique la métrica compatible con los enlaces "
                "Wi-SUN y los parámetros exigidos por su modelo."
            ),
            "connectivity": (
                "Caracterice la topología mesh, los nodos de acceso "
                "y las relaciones de encaminamiento permitidas. "
                "No infiera capacidades de encaminamiento."
            ),
        },
    },

    "fhss": {
        "pt": {
            "interfaces": (
                "Caracterize a operação FHSS e informe os parâmetros "
                "de salto de frequência relevantes, quando suportados. "
                "Verifique a identificação tecnológica aceita pelo motor."
            ),
            "metrics": (
                "Identifique uma métrica compatível com a operação "
                "FHSS. Não presuma a existência de uma métrica nativa."
            ),
            "connectivity": (
                "Declare a arquitetura de rede e as funções dos nós. "
                "FHSS, por si só, não determina a topologia."
            ),
        },
        "en": {
            "interfaces": (
                "Characterize FHSS operation and specify relevant "
                "frequency-hopping parameters where supported. "
                "Verify the technology identifier accepted by the engine."
            ),
            "metrics": (
                "Identify a metric compatible with FHSS operation. "
                "Do not assume a native metric exists."
            ),
            "connectivity": (
                "Declare the network architecture and node roles. "
                "FHSS alone does not determine topology."
            ),
        },
        "es": {
            "interfaces": (
                "Caracterice la operación FHSS e indique los parámetros "
                "de salto de frecuencia pertinentes cuando sean compatibles. "
                "Verifique el identificador tecnológico aceptado por el motor."
            ),
            "metrics": (
                "Identifique una métrica compatible con FHSS. "
                "No suponga que existe una métrica nativa."
            ),
            "connectivity": (
                "Declare la arquitectura de red y las funciones de los nodos. "
                "FHSS por sí solo no determina la topología."
            ),
        },
    },

    "dts": {
        "pt": {
            "interfaces": (
                "Caracterize a operação DTS e os parâmetros "
                "de transmissão pertinentes. Verifique o identificador "
                "tecnológico e os campos aceitos pelo motor."
            ),
            "metrics": (
                "Identifique uma métrica compatível com a operação DTS. "
                "Não presuma suporte nativo nem invente especificações."
            ),
            "connectivity": (
                "Declare a arquitetura e as funções dos dispositivos. "
                "A designação DTS não determina a topologia."
            ),
        },
        "en": {
            "interfaces": (
                "Characterize DTS operation and relevant transmission "
                "parameters. Verify the technology identifier "
                "and fields accepted by the engine."
            ),
            "metrics": (
                "Identify a metric compatible with DTS operation. "
                "Do not assume native support or invent specifications."
            ),
            "connectivity": (
                "Declare the architecture and device roles. "
                "The DTS designation does not determine topology."
            ),
        },
        "es": {
            "interfaces": (
                "Caracterice la operación DTS y los parámetros "
                "de transmisión pertinentes. Verifique el identificador "
                "tecnológico y los campos aceptados por el motor."
            ),
            "metrics": (
                "Identifique una métrica compatible con DTS. "
                "No suponga soporte nativo ni invente especificaciones."
            ),
            "connectivity": (
                "Declare la arquitectura y las funciones de los dispositivos. "
                "La denominación DTS no determina la topología."
            ),
        },
    },
}


_MIXED = {
    "pt": (
        "Integração entre tecnologias",
        "O cenário contém as tecnologias {technologies}.\n\n"
        "Descreva se suas redes são independentes ou integradas, "
        "quais perfis podem estabelecer relações entre tecnologias "
        "e quais regras são necessárias: {fill}.\n\n"
        "Não presuma interoperabilidade de rádio. "
        "Valide a compatibilidade com o contrato do planejador."
    ),
    "en": (
        "Cross-technology integration",
        "The scenario contains {technologies}.\n\n"
        "Describe whether their networks are independent or integrated, "
        "which profiles may establish cross-technology relationships "
        "and which rules are required: {fill}.\n\n"
        "Do not assume radio interoperability. "
        "Validate compatibility with the planner contract."
    ),
    "es": (
        "Integración entre tecnologías",
        "El escenario contiene las tecnologías {technologies}.\n\n"
        "Describa si sus redes son independientes o integradas, "
        "qué perfiles pueden establecer relaciones entre tecnologías "
        "y qué reglas son necesarias: {fill}.\n\n"
        "No suponga interoperabilidad de radio. "
        "Valide la compatibilidad con el contrato del planificador."
    ),
}


def _quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _profile_summary(profile, language: str) -> str:

    labels = {
        "pt": (
            "registros", "tipos", "conectados", "roteáveis",
        ),
        "en": (
            "records", "kinds", "connected", "routing-capable",
        ),
        "es": (
            "registros", "tipos", "conectados", "encaminables",
        ),
    }[language]

    parts = [
        f"{profile.count} {labels[0]}",
    ]

    if profile.kinds:
        parts.append(
            f"{labels[1]}: {', '.join(profile.kinds)}"
        )

    if profile.connected_count is not None:
        parts.append(
            f"{labels[2]}: {profile.connected_count}"
        )

    if profile.routing_count is not None:
        parts.append(
            f"{labels[3]}: {profile.routing_count}"
        )

    return (
        f"- {_quote(profile.profile_id)}: "
        + "; ".join(parts)
    )


def _assignments(profiles, fill: str) -> str:

    return "\n".join(
        f"- {_quote(profile.profile_id)}: {fill}"
        for profile in profiles
    )


def _explicit_technology_assignments(
    context: TemplateContext,
) -> str:
    """Expose user-declared technology associations to the agent."""

    if not context.technology_assignments:
        return ""

    heading = {
        "pt": (
            "Associações tecnológicas declaradas "
            "explicitamente pelo usuário:"
        ),
        "en": (
            "Technology associations explicitly "
            "declared by the user:"
        ),
        "es": (
            "Asociaciones tecnológicas declaradas "
            "explícitamente por el usuario:"
        ),
    }[context.language]

    guidance = {
        "pt": (
            "Utilize essas associações como orientação explícita "
            "para a configuração das interfaces. "
            "Verifique a compatibilidade com o planejador. "
            "Não renomeie os perfis nem modifique o nodes.csv."
        ),
        "en": (
            "Use these associations as explicit guidance "
            "for interface configuration. "
            "Verify planner compatibility. "
            "Do not rename profiles or modify nodes.csv."
        ),
        "es": (
            "Utilice estas asociaciones como orientación explícita "
            "para configurar las interfaces. "
            "Compruebe la compatibilidad con el planificador. "
            "No cambie los nombres de perfiles ni modifique nodes.csv."
        ),
    }[context.language]

    lines = [
        f"- {_quote(profile_id)}: {technology}"
        for profile_id, technology
        in sorted(context.technology_assignments)
    ]

    return (
        "\n" + heading + "\n"
        + "\n".join(lines)
        + "\n\n" + guidance + "\n\n"
    )




def _scenario_technology_guidance(
    context: TemplateContext,
) -> str:
    """Contextualiza a preferencia sem substituir evidencias."""

    preference = context.preferred_technology

    if preference is None:
        return ""

    language = context.language
    evidence = context.technology_evidence

    label = _TECH_LABELS[preference]

    translations = {
        "pt": {
            "initial": (
                "Preferência tecnológica inicial: {technology}."
            ),
            "clarification": (
                "Esta preferência não resolve automaticamente "
                "os perfis ambíguos do inventário. "
                "Solicite a associação explícita entre cada "
                "perfil não resolvido e sua tecnologia."
            ),
            "compatible": (
                "A preferência inicial é compatível com as "
                "tecnologias identificadas no inventário. "
                "Considere-a apenas como orientação contextual."
            ),
            "different": (
                "A preferência inicial difere das tecnologias "
                "identificadas no inventário. "
                "Priorize as evidências disponíveis e solicite "
                "esclarecimento sobre eventuais divergências."
            ),
            "rules": (
                "Não restrinja o cenário a uma única tecnologia. "
                "Não altere automaticamente os perfis existentes "
                "nem presuma parâmetros técnicos. "
                "A seleção não comprova suporte pelo motor "
                "de planejamento. "
                "Preserve as associações explícitas e as "
                "validações do cenário."
            ),
        },
        "en": {
            "initial": (
                "Initial technology preference: {technology}."
            ),
            "clarification": (
                "This preference does not automatically resolve "
                "ambiguous inventory profiles. "
                "Request an explicit association between each "
                "unresolved profile and its technology."
            ),
            "compatible": (
                "The initial preference is consistent with "
                "the technologies identified in the inventory. "
                "Use it only as contextual guidance."
            ),
            "different": (
                "The initial preference differs from the "
                "technologies identified in the inventory. "
                "Prioritize available evidence and request "
                "clarification about any discrepancies."
            ),
            "rules": (
                "Do not restrict the scenario to a single technology. "
                "Do not automatically change existing profiles "
                "or assume technical parameters. "
                "The selection does not establish planning "
                "engine support. "
                "Preserve explicit associations and "
                "scenario validations."
            ),
        },
        "es": {
            "initial": (
                "Preferencia tecnológica inicial: {technology}."
            ),
            "clarification": (
                "Esta preferencia no resuelve automáticamente "
                "los perfiles ambiguos del inventario. "
                "Solicite una asociación explícita entre cada "
                "perfil no resuelto y su tecnología."
            ),
            "compatible": (
                "La preferencia inicial es compatible con "
                "las tecnologías identificadas en el inventario. "
                "Utilícela únicamente como orientación contextual."
            ),
            "different": (
                "La preferencia inicial difiere de las tecnologías "
                "identificadas en el inventario. "
                "Priorice las evidencias disponibles y solicite "
                "aclaraciones sobre posibles discrepancias."
            ),
            "rules": (
                "No restrinja el escenario a una sola tecnología. "
                "No modifique automáticamente los perfiles "
                "existentes ni presuponga parámetros técnicos. "
                "La selección no demuestra compatibilidad "
                "con el motor de planificación. "
                "Preserve las asociaciones explícitas y "
                "las validaciones del escenario."
            ),
        },
    }

    texts = translations[language]

    if evidence.requires_clarification:
        status = "clarification"
    elif preference in evidence.technologies:
        status = "compatible"
    else:
        status = "different"

    return "\n".join((
        texts["initial"].format(technology=label),
        texts[status],
        texts["rules"],
    ))


def build_scenario_sequence(
    context: TemplateContext,
) -> TemplateSequence:
    """Build editable guidance from validated inventory evidence."""

    if context.phase != TemplatePhase.SCENARIO:
        raise ValueError("SCENARIO context required")

    if not context.nodes_valid:
        raise ValueError("Validated nodes.csv required")

    if not context.profiles:
        raise ValueError("Observed device profiles required")

    language = context.language
    fill = _PLACEHOLDERS[language]
    evidence = context.technology_evidence

    profiles = tuple(sorted(
        context.profiles,
        key=lambda profile: profile.profile_id,
    ))

    messages = []

    def append(
        message_id,
        translations,
        *,
        requires_input=False,
        requires_review=False,
        **values,
    ):

        title, text = translations[language]

        rendered_text = text.format(
            fill=fill,
            **values,
        )

        if message_id in ("overview", "clarify"):
            guidance = _scenario_technology_guidance(context)

            if guidance:
                rendered_text += "\n\n" + guidance

        messages.append(
            TemplateMessage(
                message_id=f"scenario.{message_id}",
                title=title,
                text=rendered_text,
                requires_user_input=requires_input,
                requires_review=requires_review,
            )
        )

    technologies = ", ".join(
        _TECH_LABELS[tech]
        for tech in evidence.technologies
    )

    if evidence.requires_clarification:

        unresolved = tuple(
            profile
            for profile in profiles
            if profile.profile_id
            in evidence.unresolved_profiles
        )

        append(
            "clarify",
            _COMMON["clarify"],
            requires_input=True,
            unresolved="\n".join(
                _profile_summary(profile, language)
                for profile in unresolved
            ),
            assignments=_assignments(unresolved, fill),
        )

        return TemplateSequence(
            sequence_id="scenario.clarification",
            phase=TemplatePhase.SCENARIO,
            language=language,
            messages=tuple(messages),
        )

    append(
        "overview",
        _COMMON["overview"],
        project=_quote(context.project_name),
        inventory="\n".join(
            _profile_summary(profile, language)
            for profile in profiles
        ),
        technologies=technologies,
        explicit_assignments=_explicit_technology_assignments(
            context
        ),
    )

    append(
        "coordinates",
        _COMMON["coordinates"],
        requires_input=True,
    )

    for tech in evidence.technologies:

        profile_ids = {
            item.profile_id
            for item in evidence.profiles
            if item.technologies == (tech,)
        }

        tech_profiles = tuple(
            profile
            for profile in profiles
            if profile.profile_id in profile_ids
        )

        profile_text = "\n".join(
            _profile_summary(profile, language)
            for profile in tech_profiles
        )

        assignments = _assignments(
            tech_profiles,
            fill,
        )

        for stage in (
            "antennas",
            "interfaces",
            "devices",
            "metrics",
            "connectivity",
        ):

            append(
                f"{tech}.{stage}",
                _TECHNICAL[stage],
                requires_input=True,
                tech=_TECH_LABELS[tech],
                profiles=profile_text,
                assignments=assignments,
                guidance=_GUIDANCE[tech][language].get(
                    stage,
                    "",
                ),
            )

    if evidence.mixed_technology:

        append(
            "mixed.integration",
            _MIXED,
            requires_input=True,
            technologies=technologies,
        )

    append(
        "review",
        _COMMON["review"],
        requires_review=True,
    )

    sequence_id = (
        "scenario.mixed"
        if evidence.mixed_technology
        else f"scenario.{evidence.technologies[0]}"
    )

    return TemplateSequence(
        sequence_id=sequence_id,
        phase=TemplatePhase.SCENARIO,
        language=language,
        messages=tuple(messages),
    )
