# CISEI Nodes Compilation Specification

## 1. Purpose

The NODES phase produces a valid canonical nodes.csv from
original project data sources and explicit user information.

The agent investigates, interprets and proposes declarative
mappings. The deterministic NodesCompiler transforms,
consolidates, validates and writes the resulting data.

The agent must not generate arbitrary executable transformation
code or invent missing engineering information.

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
- identifier uniqueness;
- relationships between sources;
- coordinate representation;
- missing or conflicting information.

Do not modify original source files.

Do not access paths outside the authorized data directory.

Do not assume that similarly named columns have identical
semantics without supporting evidence.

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

Required source fields:

- file
- encoding
- delimiter
- columns

Optional source fields:

- decimal_separator
- source_crs
- constants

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

Do not map and assign a constant to the same target field.

Every source must map site_id to an original identifier
column. Do not provide site_id as a constant.

Do not introduce unknown mapping fields or unsupported
transformation instructions.

## 7. Consolidation modes

### 7.1 concat

Use concat when source files contain independent sets
of installations that can be combined vertically.

Each resulting installation must contain the required
canonical values.

The resulting site_id values must be unique.

Do not use concat to combine complementary attributes
of the same installation.

### 7.2 join_by_site_id

Use join_by_site_id when multiple files describe
complementary attributes of the same installations.

Every source must map its own identifier column to
the canonical site_id field.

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

- conditional expressions;
- arbitrary Python code;
- SQL expressions;
- value-dependent profile assignment;
- row filtering;
- calculated columns;
- arbitrary relational joins;
- automatic unit conversions;
- automatic technology-specific defaults.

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

Never treat a rejected mapping as valid.

Never silently overwrite an existing valid nodes.csv.

## 12. Transition to SCENARIO

The same conversation and agent must preserve relevant
technical information collected during the NODES phase.

Use the validated device_profile values as evidence
when constructing the scenario.

Every device_profile referenced by nodes.csv must have
a corresponding device definition in scenario.toml.

The ScenarioSession is responsible for cross-validation
between the canonical nodes and the scenario definition.

Do not execute network planning during either the
NODES or SCENARIO authoring phase.

Do not modify the canonical nodes.csv schema to
accommodate scenario-specific requirements.
