"""Editable multilingual conversation templates for NODES.

Engineering references:
    resources/references/12_NODES_COMPILATION_SPECIFICATION.md

Templates never authorize raw-value disclosure, approve mappings,
write files or execute compilation automatically.
"""

from __future__ import annotations

from .conversation_templates import (
    SourceAvailability,
    TemplateContext,
    TemplateMessage,
    TemplatePhase,
    TemplateSequence,
)


# Each entry contains:
# message_id, requires_user_input, requires_review,
# Portuguese, English and Spanish title/text pairs.

_MESSAGES = {
    "inspect": (
        False,
        False,
        {
            "pt": (
                "Objetivo e investigação das fontes",
                """Quero construir o nodes.csv do projeto {project}.

Investigue os arquivos disponíveis no diretório data/ deste projeto.
Identifique os arquivos, cabeçalhos, quantidade de registros,
codificação, delimitadores e possíveis relações entre as fontes.

Não modifique os arquivos originais.
Respeite a política de autorização de acesso aos valores originais.
Identifique quais informações estão disponíveis e quais precisam
ser complementadas.

Nesta etapa, não construa o scenario.toml e não execute o planejamento.""",
            ),
            "en": (
                "Objective and source investigation",
                """I want to build nodes.csv for project {project}.

Investigate the available files in this project's data/ directory.
Identify files, headers, record counts, encodings, delimiters
and possible relationships between sources.

Do not modify original files.
Respect the authorization policy for access to original values.
Identify available information and missing information.

Do not build scenario.toml or execute network planning at this stage.""",
            ),
            "es": (
                "Objetivo e investigación de fuentes",
                """Quiero construir nodes.csv para el proyecto {project}.

Investigue los archivos disponibles en el directorio data/ del proyecto.
Identifique archivos, encabezados, cantidades de registros,
codificaciones, delimitadores y posibles relaciones entre fuentes.

No modifique los archivos originales.
Respete la política de autorización de acceso a los valores originales.
Identifique la información disponible y la información faltante.

No construya scenario.toml ni ejecute la planificación en esta etapa.""",
            ),
        },
    ),

    "inventory": (
        True,
        False,
        {
            "pt": (
                "Descrição do inventário",
                """Quero construir o inventário do projeto {project}.

As informações disponíveis são:

- Finalidade da rede: [PREENCHER]
- Região geográfica: [PREENCHER]
- Inventário real ou sintético: [PREENCHER]
- Tecnologia ou tecnologias: [PREENCHER]
- Grupos de instalações e respectivas quantidades: [PREENCHER]
- Identificadores disponíveis: [PREENCHER]
- Coordenadas disponíveis ou critérios de distribuição: [PREENCHER]

Identifique as informações ainda necessárias.
Não invente instalações reais, coordenadas ou parâmetros.
Se alguma operação não for suportada pelas ferramentas atuais,
explique a limitação antes de prosseguir.""",
            ),
            "en": (
                "Inventory description",
                """I want to build the inventory for project {project}.

The available information is:

- Network purpose: [FILL IN]
- Geographic region: [FILL IN]
- Real or synthetic inventory: [FILL IN]
- Technology or technologies: [FILL IN]
- Installation groups and their quantities: [FILL IN]
- Available identifiers: [FILL IN]
- Available coordinates or distribution criteria: [FILL IN]

Identify any remaining information requirements.
Do not invent real installations, coordinates or parameters.
If an operation is unsupported by the current tools,
explain the limitation before proceeding.""",
            ),
            "es": (
                "Descripción del inventario",
                """Quiero construir el inventario del proyecto {project}.

La información disponible es:

- Finalidad de la red: [COMPLETAR]
- Región geográfica: [COMPLETAR]
- Inventario real o sintético: [COMPLETAR]
- Tecnología o tecnologías: [COMPLETAR]
- Grupos de instalaciones y sus cantidades: [COMPLETAR]
- Identificadores disponibles: [COMPLETAR]
- Coordenadas disponibles o criterios de distribución: [COMPLETAR]

Identifique la información adicional necesaria.
No invente instalaciones reales, coordenadas ni parámetros.
Si una operación no está soportada por las herramientas actuales,
explique la limitación antes de continuar.""",
            ),
        },
    ),

    "complement": (
        True,
        False,
        {
            "pt": (
                "Complementação das informações",
                """Complemente a investigação das fontes do projeto {project}
com as seguintes informações:

- Informações adicionais: [PREENCHER]
- Arquivos complementares, se disponíveis: [PREENCHER]
- Relação entre os registros das diferentes fontes: [PREENCHER]

Utilize as informações já estabelecidas na conversa.
Não solicite novamente informações conhecidas.
Identifique as lacunas que ainda impedem a construção do nodes.csv.
Não invente valores para preencher essas lacunas.""",
            ),
            "en": (
                "Supplementary information",
                """Supplement the source investigation for project {project}
with the following information:

- Additional information: [FILL IN]
- Supplementary files, if available: [FILL IN]
- Relationships between records from different sources: [FILL IN]

Use information already established in the conversation.
Do not request known information again.
Identify remaining gaps preventing construction of nodes.csv.
Do not invent values to fill these gaps.""",
            ),
            "es": (
                "Información complementaria",
                """Complemente la investigación de fuentes del proyecto {project}
con la siguiente información:

- Información adicional: [COMPLETAR]
- Archivos complementarios, si están disponibles: [COMPLETAR]
- Relaciones entre registros de diferentes fuentes: [COMPLETAR]

Utilice la información ya establecida en la conversación.
No solicite nuevamente información conocida.
Identifique las carencias que impiden construir nodes.csv.
No invente valores para completar esas carencias.""",
            ),
        },
    ),

    "profiles": (
        True,
        False,
        {
            "pt": (
                "Perfis e classificação das instalações",
                """Defina a classificação das instalações do projeto {project}
a partir das evidências disponíveis e das informações abaixo.

Para cada grupo de instalações, estabeleça:

- Grupo ou categoria original: [PREENCHER]
- device_profile: [PREENCHER]
- kind (cell ou leaf): [PREENCHER]
- connected: [PREENCHER]
- can_route: [PREENCHER]
- rank: [PREENCHER]
- mount_height_m ou coluna de origem: [PREENCHER]

Repita essa definição para os demais grupos, quando necessário.

Preserve os identificadores de perfis existentes e válidos.
Não deduza conectividade, roteamento, altura ou rank apenas
a partir do nome do device_profile.

Preserve rank = inf quando explicitamente estabelecido.
Não introduza uma coluna tech no nodes.csv.

Frequências, potências, antenas, interfaces e métricas
serão tratadas posteriormente na fase SCENARIO.""",
            ),
            "en": (
                "Installation profiles and classification",
                """Define the installation classification for project {project}
using available evidence and the information below.

For each installation group, establish:

- Original group or category: [FILL IN]
- device_profile: [FILL IN]
- kind (cell or leaf): [FILL IN]
- connected: [FILL IN]
- can_route: [FILL IN]
- rank: [FILL IN]
- mount_height_m or source column: [FILL IN]

Repeat this definition for other groups as necessary.

Preserve existing valid profile identifiers.
Do not infer connectivity, routing, height or rank solely
from the device_profile name.

Preserve rank = inf when explicitly established.
Do not introduce a tech column in nodes.csv.

Frequencies, powers, antennas, interfaces and metrics
will be addressed later during the SCENARIO phase.""",
            ),
            "es": (
                "Perfiles y clasificación de instalaciones",
                """Defina la clasificación de las instalaciones del proyecto
{project} utilizando las evidencias disponibles y la información siguiente.

Para cada grupo de instalaciones, establezca:

- Grupo o categoría original: [COMPLETAR]
- device_profile: [COMPLETAR]
- kind (cell o leaf): [COMPLETAR]
- connected: [COMPLETAR]
- can_route: [COMPLETAR]
- rank: [COMPLETAR]
- mount_height_m o columna de origen: [COMPLETAR]

Repita esta definición para los demás grupos cuando sea necesario.

Preserve los identificadores de perfiles existentes y válidos.
No deduzca conectividad, enrutamiento, altura ni rank
solamente a partir del nombre de device_profile.

Preserve rank = inf cuando esté explícitamente establecido.
No introduzca una columna tech en nodes.csv.

Las frecuencias, potencias, antenas, interfaces y métricas
se tratarán posteriormente durante la fase SCENARIO.""",
            ),
        },
    ),

    "coordinates": (
        True,
        False,
        {
            "pt": (
                "Identificadores e coordenadas",
                """Estabeleça o tratamento dos identificadores e coordenadas.

- Identificador original: [PREENCHER]
- Colunas de coordenadas: [PREENCHER]
- Sistema de coordenadas de origem: [PREENCHER]
- Separador decimal: [PREENCHER]

Preserve identificadores originais adequados, inclusive zeros à esquerda.

Caso não exista identificador adequado, apresente uma proposta
de geração determinística de site_id para minha avaliação.
Não considere esta mensagem uma autorização para gerar IDs.

Não invente o CRS de origem.
Diferencie source_crs de scenario.working_crs.
Preserve x e y como um par de coordenadas opcionais.""",
            ),
            "en": (
                "Identifiers and coordinates",
                """Establish how identifiers and coordinates will be handled.

- Original identifier: [FILL IN]
- Coordinate columns: [FILL IN]
- Source coordinate reference system: [FILL IN]
- Decimal separator: [FILL IN]

Preserve suitable original identifiers, including leading zeros.

If no suitable identifier exists, propose deterministic
site_id generation for my review.
Do not treat this message as authorization to generate IDs.

Do not invent the source CRS.
Distinguish source_crs from scenario.working_crs.
Preserve x and y as a pair of optional coordinates.""",
            ),
            "es": (
                "Identificadores y coordenadas",
                """Establezca el tratamiento de identificadores y coordenadas.

- Identificador original: [COMPLETAR]
- Columnas de coordenadas: [COMPLETAR]
- Sistema de coordenadas de origen: [COMPLETAR]
- Separador decimal: [COMPLETAR]

Preserve los identificadores originales adecuados,
incluidos los ceros iniciales.

Si no existe un identificador adecuado, presente una propuesta
de generación determinista de site_id para mi evaluación.
No considere este mensaje una autorización para generar IDs.

No invente el CRS de origen.
Distinga source_crs de scenario.working_crs.
Preserve x e y como un par de coordenadas opcionales.""",
            ),
        },
    ),

    "mapping": (
        False,
        False,
        {
            "pt": (
                "Proposta de mapeamento e consolidação",
                """Com base nas informações já estabelecidas, proponha
o mapeamento declarativo para construir nodes.csv.

Utilize somente operações suportadas pelo NodesCompiler.

Determine se a consolidação deve utilizar concat ou join_by_site_id,
justificando a escolha com base nas relações entre as fontes.

Preserve exatamente as onze colunas canônicas:

site_id,device_profile,kind,lat,lon,x,y,mount_height_m,connected,can_route,rank

Não adicione, remova, renomeie ou reordene colunas.
Não descarte registros silenciosamente.
Não invente constantes, categorias ou transformações.

Apresente as informações ainda ausentes antes de propor
um mapeamento definitivo.""",
            ),
            "en": (
                "Mapping and consolidation proposal",
                """Based on the information already established, propose
the declarative mapping for building nodes.csv.

Use only operations supported by NodesCompiler.

Determine whether consolidation should use concat or join_by_site_id,
justifying the choice based on relationships between sources.

Preserve exactly the eleven canonical columns:

site_id,device_profile,kind,lat,lon,x,y,mount_height_m,connected,can_route,rank

Do not add, remove, rename or reorder columns.
Do not silently discard records.
Do not invent constants, categories or transformations.

Identify any remaining missing information before proposing
a definitive mapping.""",
            ),
            "es": (
                "Propuesta de mapeo y consolidación",
                """Con base en la información ya establecida, proponga
el mapeo declarativo para construir nodes.csv.

Utilice únicamente operaciones soportadas por NodesCompiler.

Determine si la consolidación debe utilizar concat o join_by_site_id,
justificando la elección según las relaciones entre fuentes.

Preserve exactamente las once columnas canónicas:

site_id,device_profile,kind,lat,lon,x,y,mount_height_m,connected,can_route,rank

No agregue, elimine, renombre ni reordene columnas.
No descarte registros silenciosamente.
No invente constantes, categorías ni transformaciones.

Identifique la información faltante antes de proponer
un mapeo definitivo.""",
            ),
        },
    ),

    "validate": (
        False,
        True,
        {
            "pt": (
                "Compilação experimental e validação",
                """Submeta o mapeamento proposto à compilação experimental.

Apresente:

- Resultado da validação.
- Quantidade de registros.
- Distribuição por device_profile e kind.
- Mapeamentos de identificadores e coordenadas.
- Constantes e mapeamentos categóricos.
- Regras de geração de IDs, quando autorizadas.
- Erros, conflitos e informações pendentes.

Explique eventuais limitações de estabilidade dos IDs gerados.

Não publique nodes.csv nem nodes_config.toml nesta etapa.
Aguarde minha aprovação explícita do mapeamento.""",
            ),
            "en": (
                "Experimental compilation and validation",
                """Submit the proposed mapping for experimental compilation.

Present:

- Validation result.
- Record count.
- Distribution by device_profile and kind.
- Identifier and coordinate mappings.
- Constants and categorical mappings.
- ID generation rules, when authorized.
- Errors, conflicts and pending information.

Explain any stability limitations of generated IDs.

Do not publish nodes.csv or nodes_config.toml at this stage.
Wait for my explicit mapping approval.""",
            ),
            "es": (
                "Compilación experimental y validación",
                """Someta el mapeo propuesto a compilación experimental.

Presente:

- Resultado de la validación.
- Cantidad de registros.
- Distribución por device_profile y kind.
- Mapeos de identificadores y coordenadas.
- Constantes y mapeos categóricos.
- Reglas de generación de IDs, cuando estén autorizadas.
- Errores, conflictos e información pendiente.

Explique las limitaciones de estabilidad de los IDs generados.

No publique nodes.csv ni nodes_config.toml en esta etapa.
Espere mi aprobación explícita del mapeo.""",
            ),
        },
    ),

    "approve": (
        False,
        True,
        {
            "pt": (
                "Confirmar somente após revisar o mapeamento",
                "Confirmo o mapeamento do nodes.csv",
            ),
            "en": (
                "Confirm only after reviewing the mapping",
                "I confirm the nodes.csv mapping",
            ),
            "es": (
                "Confirmar solo después de revisar el mapeo",
                "Confirmo el mapeo de nodes.csv",
            ),
        },
    ),
    "generated_coordinates": (
        True,
        False,
        {
            "pt": (
                "Coordenadas e distribuição das instalações",
                """Defina as coordenadas e os identificadores das instalações
do projeto {project}.

Para cada grupo de instalações, informe:

- Perfil de dispositivo: [PREENCHER]
- Coordenadas explícitas ou distribuição sintética: [PREENCHER]
- Coordenadas conhecidas e respectivos identificadores: [PREENCHER]
- Quantidade de instalações sintéticas: [PREENCHER]
- Latitude mínima e máxima: [PREENCHER]
- Longitude mínima e máxima: [PREENCHER]
- Semente aleatória: [PREENCHER]
- Precisão decimal das coordenadas: [PREENCHER]
- Prefixo dos identificadores: [PREENCHER]
- Número inicial dos identificadores: [PREENCHER]
- Quantidade de dígitos dos identificadores: [PREENCHER]

Repita para os demais grupos, quando necessário.
Preencha somente os campos aplicáveis a cada grupo.

Utilize coordenadas geográficas em EPSG:4326.
Para distribuição sintética, utilize somente métodos suportados
pelo gerador determinístico de inventários.

Não invente coordenadas de instalações reais.
Não assuma valores ausentes.
Não publique o nodes.csv nesta etapa.""",
            ),
            "en": (
                "Installation coordinates and distribution",
                """Define coordinates and identifiers for installations
in project {project}.

For each installation group, provide:

- Device profile: [FILL IN]
- Explicit coordinates or synthetic distribution: [FILL IN]
- Known coordinates and corresponding identifiers: [FILL IN]
- Number of synthetic installations: [FILL IN]
- Minimum and maximum latitude: [FILL IN]
- Minimum and maximum longitude: [FILL IN]
- Random seed: [FILL IN]
- Coordinate decimal precision: [FILL IN]
- Identifier prefix: [FILL IN]
- Initial identifier number: [FILL IN]
- Number of identifier digits: [FILL IN]

Repeat for other groups as necessary.
Complete only the fields applicable to each group.

Use geographic coordinates in EPSG:4326.
For synthetic distributions, use only methods supported
by the deterministic inventory generator.

Do not invent coordinates for real installations.
Do not assume missing values.
Do not publish nodes.csv at this stage.""",
            ),
            "es": (
                "Coordenadas y distribución de instalaciones",
                """Defina las coordenadas y los identificadores de las
instalaciones del proyecto {project}.

Para cada grupo de instalaciones, indique:

- Perfil de dispositivo: [COMPLETAR]
- Coordenadas explícitas o distribución sintética: [COMPLETAR]
- Coordenadas conocidas y sus identificadores: [COMPLETAR]
- Cantidad de instalaciones sintéticas: [COMPLETAR]
- Latitud mínima y máxima: [COMPLETAR]
- Longitud mínima y máxima: [COMPLETAR]
- Semilla aleatoria: [COMPLETAR]
- Precisión decimal de las coordenadas: [COMPLETAR]
- Prefijo de los identificadores: [COMPLETAR]
- Número inicial de los identificadores: [COMPLETAR]
- Cantidad de dígitos de los identificadores: [COMPLETAR]

Repita para los demás grupos cuando sea necesario.
Complete solamente los campos aplicables a cada grupo.

Utilice coordenadas geográficas en EPSG:4326.
Para distribuciones sintéticas, utilice únicamente métodos
soportados por el generador determinista de inventarios.

No invente coordenadas de instalaciones reales.
No suponga valores faltantes.
No publique nodes.csv en esta etapa.""",
            ),
        },
    ),

    "propose_inventory": (
        False,
        True,
        {
            "pt": (
                "Geração experimental e proposta de inventário",
                """Com base nas informações estabelecidas na conversa,
prepare uma proposta declarativa de geração do inventário.

Utilize a ação propose_nodes_inventory e o contrato de geração
determinística documentado no contextualizador CISEI.

Caso existam informações obrigatórias pendentes, solicite-as
antes de apresentar a proposta.

Apresente a especificação completa e o resultado da validação
experimental, incluindo:

- Quantidade total de instalações.
- Distribuição por device_profile e kind.
- Coordenadas explícitas e regras de distribuição sintética.
- Regras de identificação.
- Alturas, conectividade, roteamento e rank.

Preserve exatamente as onze colunas canônicas do nodes.csv.
Preserve rank = inf quando explicitamente estabelecido.
Não introduza uma coluna tech.

Não publique arquivos definitivos.
Aguarde minha aprovação explícita do inventário gerado.
Não construa scenario.toml nem execute o planejamento.""",
            ),
            "en": (
                "Experimental generation and inventory proposal",
                """Based on the information established in the conversation,
prepare a declarative inventory generation proposal.

Use the propose_nodes_inventory action and the deterministic
generation contract documented in the CISEI domain context.

Request any missing mandatory information before proposing
the inventory.

Present the complete specification and experimental validation,
including:

- Total number of installations.
- Distribution by device_profile and kind.
- Explicit coordinates and synthetic distribution rules.
- Identifier generation rules.
- Heights, connectivity, routing and rank.

Preserve exactly the eleven canonical nodes.csv columns.
Preserve rank = inf when explicitly established.
Do not introduce a tech column.

Do not publish final files.
Wait for my explicit approval of the generated inventory.
Do not build scenario.toml or execute network planning.""",
            ),
            "es": (
                "Generación experimental y propuesta de inventario",
                """Con base en la información establecida en la conversación,
prepare una propuesta declarativa de generación del inventario.

Utilice la acción propose_nodes_inventory y el contrato de
generación determinista documentado en el contexto CISEI.

Solicite cualquier información obligatoria faltante antes
de presentar la propuesta.

Presente la especificación completa y la validación experimental,
incluyendo:

- Cantidad total de instalaciones.
- Distribución por device_profile y kind.
- Coordenadas explícitas y reglas de distribución sintética.
- Reglas de generación de identificadores.
- Alturas, conectividad, enrutamiento y rank.

Preserve exactamente las once columnas canónicas de nodes.csv.
Preserve rank = inf cuando esté explícitamente establecido.
No introduzca una columna tech.

No publique archivos definitivos.
Espere mi aprobación explícita del inventario generado.
No construya scenario.toml ni ejecute la planificación.""",
            ),
        },
    ),

    "approve_inventory": (
        False,
        True,
        {
            "pt": (
                "Confirmar somente após revisar o inventário",
                "Confirmo o inventário gerado",
            ),
            "en": (
                "Confirm only after reviewing the inventory",
                "I confirm the generated inventory",
            ),
            "es": (
                "Confirmar solo después de revisar el inventario",
                "Confirmo el inventario generado",
            ),
        },
    ),

}


_SEQUENCE_IDS = {
    SourceAvailability.AVAILABLE: (
        "inspect",
        "profiles",
        "coordinates",
        "mapping",
        "validate",
        "approve",
    ),

    SourceAvailability.INSUFFICIENT: (
        "inspect",
        "complement",
        "profiles",
        "coordinates",
        "mapping",
        "validate",
        "approve",
    ),

    SourceAvailability.ABSENT: (
        "inventory",
        "profiles",
        "generated_coordinates",
        "propose_inventory",
        "approve_inventory",
    ),

    SourceAvailability.UNKNOWN: (
        "inspect",
    ),
}




def _nodes_technology_guidance(
    context: TemplateContext,
) -> str:
    """Orientacao editavel, sem inferencia de parametros."""

    technology = context.preferred_technology

    if technology is None:
        return ""

    labels = {
        "lte": "LTE",
        "lorawan": "LoRaWAN",
        "wisun": "Wi-SUN",
        "fhss": "FHSS",
    }

    roles = {
        "lte": {
            "pt": "estações-base e dispositivos remotos",
            "en": "base stations and remote devices",
            "es": "estaciones base y dispositivos remotos",
        },
        "lorawan": {
            "pt": "gateways e dispositivos finais",
            "en": "gateways and end devices",
            "es": "gateways y dispositivos finales",
        },
        "wisun": {
            "pt": "gateways, roteadores e dispositivos finais",
            "en": "gateways, routers and end devices",
            "es": "gateways, routers y dispositivos finales",
        },
        "fhss": {
            "pt": "concentradores e terminais",
            "en": "concentrators and terminals",
            "es": "concentradores y terminales",
        },
    }

    language = context.language
    label = labels[technology]
    examples = roles[technology][language]

    translations = {
        "pt": (
            "Preferência tecnológica inicial: {technology}.\n"
            "Considere, quando aplicável à arquitetura pretendida, "
            "perfis como {roles}.\n"
            "Identifique os perfis efetivamente necessários a partir "
            "dos dados e das informações que eu fornecer.\n"
            "Esta preferência não restringe o projeto a uma única "
            "tecnologia nem autoriza assumir parâmetros técnicos.\n"
            "Não presuma quantidades, coordenadas, alturas, "
            "conectividade, capacidade de roteamento ou rank.\n"
            "Preserve o esquema canônico do nodes.csv.\n"
            "A seleção não comprova suporte pelo motor de planejamento."
        ),
        "en": (
            "Initial technology preference: {technology}.\n"
            "Where applicable to the intended architecture, "
            "consider profiles such as {roles}.\n"
            "Identify the actual profiles required from the data "
            "and information I provide.\n"
            "This preference does not restrict the project to a "
            "single technology or authorize technical assumptions.\n"
            "Do not assume quantities, coordinates, heights, "
            "connectivity, routing capability or rank.\n"
            "Preserve the canonical nodes.csv schema.\n"
            "The selection does not establish planning engine support."
        ),
        "es": (
            "Preferencia tecnológica inicial: {technology}.\n"
            "Cuando corresponda a la arquitectura prevista, "
            "considere perfiles como {roles}.\n"
            "Identifique los perfiles realmente necesarios a partir "
            "de los datos y la información que yo proporcione.\n"
            "Esta preferencia no restringe el proyecto a una sola "
            "tecnología ni autoriza asumir parámetros técnicos.\n"
            "No presuponga cantidades, coordenadas, alturas, "
            "conectividad, capacidad de enrutamiento ni rank.\n"
            "Preserve el esquema canónico de nodes.csv.\n"
            "La selección no demuestra compatibilidad con el "
            "motor de planificación."
        ),
    }

    return translations[language].format(
        technology=label,
        roles=examples,
    )


def build_nodes_sequence(
    context: TemplateContext,
) -> TemplateSequence:
    """Build editable guidance without executing NODES actions."""

    if context.phase != TemplatePhase.NODES:
        raise ValueError("NODES context required")

    if context.nodes_valid:
        raise ValueError("Project already has validated nodes.csv")

    messages = []

    for message_id in _SEQUENCE_IDS[
        context.source_availability
    ]:
        requires_input, requires_review, translations = (
            _MESSAGES[message_id]
        )

        title, text = translations[context.language]

        messages.append(
            TemplateMessage(
                message_id=f"nodes.{message_id}",
                title=title,
                text=text.format(
                    project=context.project_name,
                ),
                requires_user_input=requires_input,
                requires_review=requires_review,
            )
        )

    guidance = _nodes_technology_guidance(context)

    if guidance and messages:
        from dataclasses import replace

        first = messages[0]

        if first.message_id in (
            "nodes.inspect",
            "nodes.inventory",
        ):
            messages[0] = replace(
                first,
                text=first.text + "\n\n" + guidance,
            )

    return TemplateSequence(
        sequence_id=(
            f"nodes.{context.source_availability.value}"
        ),
        phase=TemplatePhase.NODES,
        language=context.language,
        messages=tuple(messages),
    )
