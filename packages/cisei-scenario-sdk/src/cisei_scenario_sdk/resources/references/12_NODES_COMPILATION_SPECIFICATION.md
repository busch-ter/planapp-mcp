# CISEI Nodes Compilation Specification

## 1. Purpose

The NODES phase produces a valid canonical nodes.csv from
original project data sources and explicit user information.

The agent investigates, interprets and proposes declarative
mappings. The deterministic NodesCompiler transforms,
consolidates, validates and writes the resulting data.

The agent must not generate arbitrary executable transformation
code or invent missing engineering information.

NODES and SCENARIO are distinct authoring phases.

NODES does not require an existing scenario.toml.
Explicitly authorized device_profile identifiers may be
used before their technical device definitions exist.

Do not require frequency, transmission power, antenna
definitions, interfaces or planning metrics to complete
the NODES phase.

Collect those parameters during SCENARIO authoring.

Preserve relevant technical information already supplied
by the user without requesting it again.

## 2. Immutable canonical schema

The canonical nodes.csv schema is an external planning-engine
contract and must not be modified.

The exact column names and order are:

site_id,device_profile,kind,lat,lon,x,y,mount_height_m,connected,can_route,rank

Never add, remove, rename or reorder columns.

Never introduce a tech column or technology-specific columns.

Preserve existing field semantics and compatibility with the
planning engine.

The planning engine is outside the scope of the NODES workflow.

## 3. Canonical fields

- site_id: unique, non-empty installation identifier.
  Preserve leading zeros and meaningful identifier characters.
- device_profile: identifier of the device profile that must
  subsequently be defined in scenario.toml.
- kind: canonical node classification, leaf or cell.
- lat: geographic latitude in decimal degrees.
- lon: geographic longitude in decimal degrees.
- x: optional projected coordinate.
- y: optional projected coordinate.
- mount_height_m: positive installation height in meters.
- connected: boolean indicating existing connectivity.
- can_route: boolean indicating routing capability.
- rank: optional planning rank, preserving positive infinity
  when explicitly required.

The required canonical values are:

site_id
device_profile
kind
lat
lon
mount_height_m
connected
can_route

The x and y fields are optional and must be treated as a pair.

The rank field may be empty when permitted by the compiler.

Positive infinity is a valid special rank value.
Never replace inf with zero or another finite value merely
to simplify validation.

The output retains all eleven columns, including optional
columns with empty values.

## 4. Technology and device profiles

The device_profile field provides semantic evidence about
the technology and network role of an installation.

Recognized naming conventions include:

LTE:
- lte_cell
- lte_leaf

FHSS/DTS:
- fhss_ap
- fhss_remote
- fhss_repeater

Wi-SUN:
- wisun_border_router
- wisun_router
- wisun_meter

LoRaWAN:
- lorawan_gateway
- lorawan_meter

These names are examples, not an exhaustive enumeration
or mandatory naming scheme.

Existing valid device_profile identifiers must be preserved.

Specialized profiles and multiple technologies may coexist
in the same project.

A profile name is evidence, not an authoritative technology
definition.

The authoritative technology is defined by the tech field
of the corresponding interfaces in scenario.toml.

A device may have multiple interfaces and technologies.

Do not infer frequency, power, antenna characteristics,
routing capability, connectivity or rank solely from a
device_profile name.

If technology or device role is ambiguous, ask the user.

Do not ask again for information already established by
explicit user messages or unambiguous project evidence.

## 5. Original data sources

Original data sources are located under the project's data
directory.

Use the available read-only investigation tools to identify:

- available files;
- file encoding;
- field delimiter;
- column names;
- representative values, when authorized;
- low-cardinality categorical values, when authorized;
- identifier uniqueness;
- relationships between sources;
- coordinate representation;
- missing or conflicting information.

Do not modify original source files.

Do not access paths outside the authorized data directory.

Do not assume that similarly named columns have identical
semantics without supporting evidence.

Use categorical_columns and categorical_summary returned
by inspection tools when available and authorized.

Categorical discovery is heuristic. It is not proof of
field semantics and is not a privacy guarantee.

Do not interpret an omitted categorical column as evidence
that the column contains no categories.

Categories explicitly supplied by the user may be used
without requesting additional raw source values.

Do not request raw samples when headers, counts and
explicit user information are sufficient.

Respect the application's raw-value authorization policy.

## 6. Generic declarative mapping contract

The generic mapping is persisted as nodes_config.toml.

Only the following root sections are accepted:

- compiler
- sources

The compiler section accepts:

- adapter: must be "generic".
- output: must be "nodes.csv".
- merge_mode: "concat" or "join_by_site_id".

At least one source must be declared.

Each source accepts only:

- file
- encoding
- delimiter
- decimal_separator
- source_crs
- columns
- constants
- value_maps
- generated

Required source fields:

- file
- encoding
- delimiter
- columns

Optional source fields:

- decimal_separator
- source_crs
- constants
- value_maps
- generated

The file field is relative to the project's data directory.

Do not prefix it with data/ when the file is directly
inside that directory.

Absolute paths and parent-directory traversal are forbidden.

Do not declare the same source file more than once.

Use the encoding and delimiter established by inspection.

The decimal_separator value must be "." or ",".

The columns mapping associates canonical target fields
with exact original source column names.

The direction is:

canonical_field = "original_column_name"

Never reverse this mapping.

The constants mapping associates canonical target fields
with explicitly established constant values.

Do not use constants to invent missing information.

A canonical target field must not be defined in more
than one of columns, constants, value_maps or generated.

Preserve original site_id values when an adequate
identifier column exists.

When no adequate identifier exists, site_id may be
generated using an explicitly authorized generated.site_id
rule in concat mode.

Do not provide site_id as a constant or value map.

Do not introduce unknown mapping fields or unsupported
transformation instructions.

### 6.1 Conditional value mapping

The value_maps property supports deterministic categorical
mapping from original source values to canonical fields.

Each target field contains exactly:

- column: exact original source column name.
- values: non-empty mapping from source categories
  to explicitly established canonical values.

Illustrative TOML:

[sources.value_maps.device_profile]
column = "TIPO_ATIVO"

[sources.value_maps.device_profile.values]
RELIGADOR = "lorawan_meter"
MEDIDOR = "lorawan_meter"
GATEWAY_LORAWAN = "lorawan_gateway"

Equivalent declarative JSON:

{
  "value_maps": {
    "device_profile": {
      "column": "TIPO_ATIVO",
      "values": {
        "RELIGADOR": "lorawan_meter",
        "MEDIDOR": "lorawan_meter",
        "GATEWAY_LORAWAN": "lorawan_gateway"
      }
    }
  }
}

These values are examples, not project defaults.

Rules:

- Use exact source categories after whitespace trimming.
- Category matching is case-sensitive.
- Use non-empty category keys and supported scalar values.
- Do not map site_id through value_maps.
- Do not overlap targets with columns or constants.
- Boolean, numeric and classification values must satisfy
  the canonical field validation rules.
- Use the string "inf" for positive infinite rank in JSON.
- Do not introduce a default category or wildcard.
- Unknown or missing categories must not silently produce
  fabricated values or cause records to be discarded.
- Resolve unmapped categories before publication.

A single source may use several value_maps rules for
device_profile, kind, connected, can_route, rank and
other supported canonical fields.

### 6.2 Deterministic identifier generation

The generated property supports deterministic generation
of site_id when an original source lacks an adequate
identifier column.

Only site_id may be generated.

Illustrative TOML:

[sources.generated.site_id]
strategy = "sequence"
prefix = "TORRE_"
start = 1
width = 4

Equivalent declarative JSON:

{
  "generated": {
    "site_id": {
      "strategy": "sequence",
      "prefix": "TORRE_",
      "start": 1,
      "width": 4
    }
  }
}

The example produces TORRE_0001, TORRE_0002 and subsequent
identifiers in source record order.

These parameters are examples, not project defaults.

Rules:

- Preserve adequate original identifiers.
- Obtain explicit user authorization for synthetic IDs.
- Declare strategy, prefix, start and width explicitly.
- The supported strategy is "sequence".
- Prefix must contain 1 to 64 ASCII characters,
  restricted to letters, digits, underscores and hyphens.
- Start must be a non-negative integer.
- Width must be an integer between 1 and 12.
- Start and subsequent sequence numbers must fit width.
- Do not simultaneously map or assign site_id elsewhere.
- Generated identifiers are supported only in concat mode.
- Never use synthetic sequences to establish relationships
  between complementary inventories.
- Detect collisions with original and generated IDs.
- Reject sequence overflow instead of truncating IDs.
- Do not silently discard records.
- Do not modify original source files.

Generated identifiers are reproducible for unchanged
source record order and unchanged generation rules.

Reordering, inserting or deleting source records may
change the identifiers assigned to individual installations.

Explain this limitation to the user before approval.
Do not claim that sequence-based identifiers provide
persistent equipment identity across changing inventories.

The generated property may coexist with columns,
constants, value_maps and source_crs for other fields.

The deterministic compiler remains the authority for
validation and execution of all mapping rules.

## 7. Consolidation modes

### 7.1 concat

Use concat when source files contain independent sets
of installations that can be combined vertically.

Each resulting installation must contain the required
canonical values.

The resulting site_id values must be unique across all
sources, including both original and generated identifiers.

Sources without adequate identifiers may use explicitly
authorized generated.site_id rules.

Do not use concat to combine complementary attributes
of the same installation.

### 7.2 join_by_site_id

Use join_by_site_id when multiple files describe
complementary attributes of the same installations.

Every source must map its own original identifier column
to the canonical site_id field.

Generated identifiers are forbidden in join_by_site_id.

Identifier column names may differ between sources.

The identifier values must establish an unambiguous
relationship between records.

The current generic implementation requires matching
identifier sets across joined sources.

Duplicate identifiers, unmatched identifier sets and
conflicting non-empty values must be resolved.

Required canonical fields are evaluated on consolidated
records, not independently on every partial source.

A partial source may contain only identifiers and
coordinates, while another contains installation heights
or device attributes.

Do not require every joined source to independently
provide all canonical fields.

## 8. Coordinate handling

For geographic coordinates already expressed as WGS84
latitude and longitude, map lat and lon directly.

Do not declare source_crs merely because the geographic
coordinates are known to be WGS84.

For projected source coordinates, map x and y and
provide the verified source_crs.

The source_crs parameter requires both x and y mappings.

Do not confuse source_crs with scenario.working_crs.

The source_crs describes the original source coordinates.

The scenario.working_crs describes the coordinate system
used by the planning scenario.

Never invent a source CRS or infer one solely from the
geographic location of the project.

If the coordinate system cannot be established, ask
the user before proposing a definitive mapping.

Use decimal_separator="," for source numeric values
that use a decimal comma.

Do not infer source_crs solely from coordinate magnitudes,
municipality names or the expected planning region.

The compiler can derive geographic coordinates from
projected source coordinates using the declared source_crs.

When geographic lat and lon are supplied directly,
x and y may remain empty during NODES.

Do not require scenario.working_crs to complete NODES
when geographic coordinates are already available.

The planning working CRS is established during SCENARIO.
Final coordinate resolution and persistence belong to
the validated scenario publication workflow.

## 9. Example: complementary source files

This example is illustrative.

Its technology, profile names, field names and constant
values are not defaults for other projects.

Suppose three source files describe the same installations:

cadastro.csv:
- COD_ATIVO
- TIPO_ATIVO

localizacao.csv:
- IDENTIFICADOR
- LATITUDE
- LONGITUDE

instalacoes.csv:
- ID_EQUIP
- ALTURA_METROS

Suppose the user explicitly establishes that all
installations are LoRaWAN end devices with profile
lorawan_meter, kind leaf, connected false, can_route
false and rank inf.

The following mapping is valid for those assumptions:

[compiler]
adapter = "generic"
output = "nodes.csv"
merge_mode = "join_by_site_id"

[[sources]]
file = "cadastro.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "COD_ATIVO"

[sources.constants]
device_profile = "lorawan_meter"
kind = "leaf"
connected = false
can_route = false
rank = inf

[[sources]]
file = "localizacao.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "IDENTIFICADOR"
lat = "LATITUDE"
lon = "LONGITUDE"

[[sources]]
file = "instalacoes.csv"
encoding = "utf-8-sig"
delimiter = ";"

[sources.columns]
site_id = "ID_EQUIP"
mount_height_m = "ALTURA_METROS"

The corresponding declarative JSON mapping is:

{
  "compiler": {
    "adapter": "generic",
    "output": "nodes.csv",
    "merge_mode": "join_by_site_id"
  },
  "sources": [
    {
      "file": "cadastro.csv",
      "encoding": "utf-8-sig",
      "delimiter": ";",
      "columns": {
        "site_id": "COD_ATIVO"
      },
      "constants": {
        "device_profile": "lorawan_meter",
        "kind": "leaf",
        "connected": false,
        "can_route": false,
        "rank": "inf"
      }
    },
    {
      "file": "localizacao.csv",
      "encoding": "utf-8-sig",
      "delimiter": ";",
      "columns": {
        "site_id": "IDENTIFICADOR",
        "lat": "LATITUDE",
        "lon": "LONGITUDE"
      }
    },
    {
      "file": "instalacoes.csv",
      "encoding": "utf-8-sig",
      "delimiter": ";",
      "columns": {
        "site_id": "ID_EQUIP",
        "mount_height_m": "ALTURA_METROS"
      }
    }
  ]
}

Use the string "inf" in JSON mappings for positive
infinite rank. The mapping validation layer converts
it to the corresponding TOML numeric value.

Do not use non-standard JSON Infinity tokens.

## 10. Unsupported transformations

Do not assume that the generic adapter supports:

- arbitrary conditional expressions or formulas;
- arbitrary Python code;
- SQL expressions;
- row filtering;
- arbitrary calculated columns;
- arbitrary relational joins;
- automatic engineering-unit conversions;
- automatic technology-specific defaults;
- random identifiers;
- persistent identity tracking across reordered inventories.

Explicit categorical value_maps and deterministic
generated.site_id rules are supported exceptions to
the general restrictions on arbitrary transformations.

Do not confuse supported categorical mapping with
general-purpose conditional expression evaluation.

Do not confuse deterministic identifier generation with
arbitrary calculated columns.

Only use transformations supported by the current
compiler contract.

When a required transformation is unsupported, explain
the limitation and request an appropriate resolution.

Do not fabricate a mapping that appears valid but
cannot be executed by the deterministic compiler.

## 11. Agent workflow

1. Attempt deterministic compilation first.
2. Investigate original sources if compilation cannot
   produce a valid canonical nodes.csv.
3. Identify available evidence and missing information.
4. Ask only necessary questions.
5. Construct a declarative mapping.
6. Submit the mapping for experimental compilation.
7. Interpret validation diagnostics.
8. Correct mapping errors when evidence is sufficient.
9. Request user input when information is missing.
10. Present the validated mapping and compilation preview.
11. Wait for explicit user approval.
12. Allow the deterministic compiler to persist the
    approved mapping and generate nodes.csv.
13. Transition to the SCENARIO phase only after
    successful validation of nodes.csv.

Never bypass experimental compilation or approval.

Present original identifier mappings, synthetic identifier
rules, categorical mappings, constants, coordinate systems
and consolidation mode before requesting approval.

Explain any identity-stability limitations associated
with sequence-generated identifiers.

Report the experimental compilation record count and
device_profile and kind distributions.

Do not treat an experimental compilation as publication.

Never treat a rejected mapping as valid.

Never silently overwrite an existing valid nodes.csv.

## 12. Transition to SCENARIO

The same conversation and agent must preserve relevant
technical information collected during the NODES phase.

Use the validated device_profile values as evidence
when constructing the scenario.

Every device_profile referenced by nodes.csv must have
a corresponding device definition in the completed
scenario.toml.

The absence of a technical device definition during NODES
must not prevent compilation when the profile identifier
has been explicitly established.

Do not require a completed SCENARIO to construct NODES.

The ScenarioSession is responsible for cross-validation
between the canonical nodes and the scenario definition.

Do not execute network planning during either the
NODES or SCENARIO authoring phase.

Do not modify the canonical nodes.csv schema to
accommodate scenario-specific requirements.

---

## Generated inventory from conversation

GENERATED_INVENTORY_CONTRACT

GERACAO DE INVENTARIOS A PARTIR DA CONVERSA

A fase NODES suporta duas modalidades complementares:

1. propose_nodes_mapping:
   transforma fontes existentes em um nodes.csv canonico.

2. propose_nodes_inventory:
   constroi um inventario a partir de uma especificacao
   declarativa integralmente sustentada pelas informacoes
   fornecidas ou autorizadas pelo usuario.

A ausencia de arquivos em data nao impede a construcao
do nodes.csv quando a conversa fornece todos os requisitos.

Se existirem fontes relevantes, investigue-as e preserve
seus registros. Nao substitua dados reais por dados
sinteticos sem autorizacao explicita.

A geracao de inventario nao constitui autorizacao para
ignorar fontes existentes.

Quando faltarem informacoes, utilize ask_user.

ESTRUTURA DA ACAO

{
  "action": "propose_nodes_inventory",
  "specification": {
    "version": 1,
    "inventory_type": "synthetic",
    "source_crs": "EPSG:4326",
    "groups": [
      {
        "mode": "explicit",
        "device_profile": "lte_cell",
        "kind": "cell",
        "mount_height_m": 30.0,
        "connected": true,
        "can_route": true,
        "rank": 0.0,
        "points": [
          {
            "site_id": "BS_001",
            "lat": -28.63,
            "lon": -49.42
          }
        ]
      },
      {
        "mode": "uniform_bbox",
        "device_profile": "lte_leaf",
        "kind": "leaf",
        "mount_height_m": 7.0,
        "connected": false,
        "can_route": false,
        "rank": "inf",
        "count": 100,
        "seed": 450,
        "coordinate_precision": 6,
        "bbox": {
          "lat_min": -28.75,
          "lat_max": -28.60,
          "lon_min": -49.45,
          "lon_max": -49.30
        },
        "ids": {
          "prefix": "RD_",
          "start": 1,
          "width": 3
        }
      }
    ]
  },
  "explanation": "Justificativa tecnica do inventario"
}

O exemplo acima e exclusivamente estrutural.
Nenhum de seus valores constitui default ou autorizacao
para o projeto atual.

REGRAS DA ESPECIFICACAO

- A versao suportada e 1.
- source_crs deve ser EPSG:4326.
- inventory_type deve ser real, synthetic ou mixed.
- groups deve conter entre 1 e 1000 grupos.
- O inventario completo pode conter ate 100000 registros.
- Nao introduza propriedades desconhecidas.
- Cada grupo deve declarar explicitamente:
  mode, device_profile, kind, mount_height_m,
  connected, can_route e rank.
- kind deve ser cell ou leaf.
- mount_height_m deve ser numerico, finito e positivo.
- connected e can_route devem ser booleanos JSON.
- rank deve ser numerico finito ou a string "inf".
- rank infinito somente e permitido para registros
  desconectados.
- Preserve os nomes dos device_profile fornecidos.
- Nao introduza a coluna tech.

MODO EXPLICIT

- Utilize mode igual a explicit.
- Declare points com os registros individuais.
- Cada ponto deve conter exatamente site_id, lat e lon.
- Preserve identificadores e coordenadas informados.
- Nao invente coordenadas para instalacoes reais.
- Coordenadas explicitamente fornecidas nao comprovam,
  por si mesmas, que uma instalacao seja real.

MODO UNIFORM_BBOX

- Utilize somente para distribuicoes sinteticas
  explicitamente solicitadas ou autorizadas.
- Declare count, seed, coordinate_precision, bbox e ids.
- count deve ser inteiro positivo.
- seed deve ser inteiro entre 0 e 18446744073709551615.
- coordinate_precision deve ser inteiro entre 1 e 12.
- bbox deve conter lat_min, lat_max, lon_min e lon_max.
- Os limites devem ser geograficamente validos.
- Os limites minimos devem ser menores que os maximos.
- ids deve conter prefix, start e width.
- prefix deve conter entre 1 e 64 caracteres ASCII,
  utilizando letras, numeros, sublinhado ou hifen.
- start deve ser inteiro nao negativo.
- width deve ser inteiro entre 1 e 12.
- Nao permita colisoes ou estouro da sequencia.
- A distribuicao e uniforme em latitude e longitude,
  nao necessariamente uniforme em area terrestre.
- Nao afirme que os pontos correspondem a edificacoes,
  ruas, postes ou instalacoes existentes.
- Nao invente limites, quantidades, sementes ou regras
  de identificacao sem autorizacao do usuario.

CLASSIFICACAO DO INVENTARIO

- real nao admite grupos uniform_bbox.
- synthetic identifica um inventario sintetico.
- mixed exige grupos explicit e uniform_bbox.
- A classificacao deve refletir a origem declarada
  pelo usuario, sem alegar verificacao externa.

APROVACAO E PUBLICACAO

- A proposta nao publica arquivos.
- O gerador deterministico valida a especificacao.
- A aplicacao apresenta a especificacao e a previa.
- A aprovacao do inventario exige uma mensagem explicita:

  PT: Confirmo o inventario gerado
  EN: I confirm the generated inventory
  ES: Confirmo el inventario generado

- A aprovacao do mapeamento nao aprova um inventario.
- A aprovacao do inventario nao confirma o scenario.toml.
- Nunca simule uma confirmacao em nome do usuario.
- Nunca envie automaticamente uma confirmacao.
- Nunca escreva CSV diretamente.
- Nunca execute codigo arbitrario.
- Nunca execute MCP ou Planning Service.
- A aplicacao publica nodes.csv e nodes_inventory.json
  somente depois da aprovacao explicita.
- Preserve as onze colunas canonicas do nodes.csv.
- x e y permanecem vazios na geracao inicial.
- A definicao de scenario.working_crs e a resolucao
  das coordenadas projetadas pertencem ao fluxo posterior.

TEMPLATES DE MENSAGENS

Os templates sao orientacoes editaveis para auxiliar
o usuario a fornecer requisitos.

Marcadores como [PREENCHER], [FILL IN] e [COMPLETAR]
representam informacoes ainda nao fornecidas.

Nao interprete esses marcadores como valores validos.
Nao trate exemplos de templates como defaults.
Nao considere a selecao de um template como aprovacao.

O usuario pode fornecer requisitos em varias mensagens.
Considere o historico relevante e solicite somente
informacoes que ainda estiverem faltando.

Retorne exatamente um objeto JSON valido.
Nao combine investigacoes, perguntas e propostas.
