
"""Conversational context for mesh scenario preparation."""

MESH_NODES_CONTEXT = """
MODALIDADE MESH

- Modalidade de planejamento e tecnologia de radio
  sao conceitos independentes.
- Nao deduza frequencias, potencias ou tecnologias.
- nodes.csv representa acessos e terminais originais.
- poles.csv representa candidatos a repetidores.
- Nao inclua postes candidatos no nodes.csv.
- Preserve as onze colunas canonicas dos nos.
- Preserve connected, can_route e rank, inclusive inf.
- Nao invente classificacoes ou parametros.
- A aprovacao dos nos nao aprova os postes.
- SCENARIO exige ambos os inventarios validados.
"""

MESH_POLES_CONTEXT = """
PREPARACAO DO INVENTARIO DE POSTES

O nodes.csv ja esta disponivel e validado.

Nesta etapa, as instrucoes especificas abaixo substituem
as instrucoes de construcao do nodes.csv.
As regras gerais de autoridade, privacidade, investigacao
e aprovacao humana continuam obrigatorias.

OBJETIVO

Construir poles.csv a partir das fontes do diretorio data.
Nao modifique nem proponha novamente nodes.csv.

ESQUEMA CANONICO

pole_id,device_profile,lat,lon,mount_height_m

- Preserve exatamente essas cinco colunas.
- pole_id deve ser unico, sem colisoes com nodes.csv.
- device_profile referencia um perfil candidato.
- Coordenadas finais em WGS84.
- mount_height_m deve ser finito e nao negativo.
- Nao inclua site_id, connected, candidate, rank,
  kind, can_route, x, y ou tech no CSV final.
- Nao invente coordenadas, alturas ou perfis.
- Postes candidatos nao sao repetidores instalados.
- A definicao tecnica dos perfis pertence a SCENARIO.

ACOES PERMITIDAS

- ask_user
- inspect_nodes_source
- inspect_nodes_sources
- propose_poles_inventory

Reutilize as ferramentas existentes de investigacao.
Respeite integralmente raw_values_allowed.

CONTRATO DA PROPOSTA

{
  "action": "propose_poles_inventory",
  "mapping": {
    "merge_mode": "concat",
    "sources": [
      {
        "file": "arquivo.csv",
        "encoding": "utf-8",
        "delimiter": ",",
        "columns": {
          "pole_id": "IDENTIFICADOR",
          "lat": "LATITUDE",
          "lon": "LONGITUDE",
          "mount_height_m": "ALTURA"
        },
        "constants": {
          "device_profile": "perfil_autorizado"
        },
        "source_crs": null,
        "decimal_separator": ".",
        "value_maps": {},
        "generated": {}
      }
    ]
  },
  "explanation": "Justificativa tecnica"
}

O exemplo e exclusivamente estrutural.
Nenhum valor representa default autorizado.

REGRAS

- mapping possui sources e merge_mode.
- Nao utilize a secao compiler.
- merge_mode aceita concat ou join_by_pole_id.
- columns associa campo canonico a coluna original.
- constants exige valores autorizados pelo usuario.
- value_maps utiliza column e values.
- Nao atribua o mesmo campo por mecanismos diferentes.
- Nao utilize constantes ou value_maps para pole_id.
- Preserve identificadores originais, inclusive zeros.
- Quando necessario, generated.pole_id aceita
  strategy=sequence, prefix, start e width.
- Identificadores gerados exigem aprovacao humana.
- Identificadores gerados somente com concat.
- Para coordenadas projetadas, mapeie x e y e
  declare explicitamente source_crs.
- x e y sao intermediarios, nao colunas finais.
- Nao confunda source_crs com scenario.working_crs.
- Nao descarte registros ou fontes sem autorizacao.
- Nao invente postes reais ou sinteticos.
- Se faltarem fontes ou requisitos, pergunte.
- Nao utilize propose_nodes_mapping.
- Nao utilize propose_nodes_inventory.
- Nao gere CSV diretamente.
- Nao execute codigo arbitrario.

APROVACAO

A proposta nao publica arquivos definitivos.

Somente o usuario pode confirmar os postes:

PT: Confirmo o inventario de postes
EN: I confirm the pole inventory
ES: Confirmo el inventario de postes

A confirmacao e processada deterministicamente.
Nunca confirme em nome do usuario.
A aprovacao dos postes nao confirma scenario.toml.

Retorne exatamente um objeto JSON valido.
"""

MESH_SCENARIO_CONTEXT = """
CONTRATO TECNICO MESH

- A modalidade mesh foi selecionada.
- Modalidade e tecnologia de radio sao independentes.
- Preserve nodes.csv e poles.csv.
- Defina os perfis referenciados pelos dois inventarios.
- Consulte project_evidence.nodes_csv e
  project_evidence.poles_csv.
- Utilize all_required_device_profiles como inventario
  dos identificadores que precisam ser definidos.
- Inclua tambem os perfis exclusivos dos postes.
- Nao confunda contagem de instancias com quantidade
  de dispositivos ou interfaces por perfil.
- Alturas de montagem observadas nas instancias nao
  autorizam inferir antennas.height_m.
- Nomes de perfis nao autorizam inferir tecnologias,
  frequencias, potencias, ganhos ou metricas.
- Se poles_csv.available for false, informe a pendencia
  e nao confirme nem finalize o cenario.
- Nao inclua postes candidatos na secao instances.
- Permita multiplas tecnologias quando requeridas
  e suportadas pelo contrato do SDK.

SECOES OBRIGATORIAS

Alem das secoes convencionais, inclua:

[mesh]

max_repeaters:
    Inteiro entre 0 e 20.
    Limite de repetidores na busca.

max_candidates:
    Inteiro entre 1 e 50.
    Limite de candidatos na busca.

segment_threshold:
    Numero finito maior ou igual a 1.
    Limite de metrica de cada segmento.

search_heuristic:
    sector_band ou dual_cone.

search_midpoint:
    Booleano.
    Controla a busca no ponto medio.

[mesh.poles]

source = "poles.csv"
format = "csv"
profile_column = "device_profile"

Esses tres campos identificam o inventario canonico
validado. Nao sao parametros de engenharia inferidos.

[mesh.network]

parent_candidates:
    Inteiro entre 1 e 20.
    Limite de candidatos a pontos pais.

corridor_m:
    Numero finito nao negativo.
    Dimensao do corredor de busca em metros.

final_degree:
    Inteiro entre 1 e 50.
    Parametro de grau da rede candidata final.

REGRAS

- Solicite somente parametros ainda nao informados.
- Nao aplique defaults do SDK automaticamente.
- Nao invente campos adicionais em mesh.
- Nao introduza planner no scenario.toml.
- A modalidade e mantida separadamente pela aplicacao.
- Defina metricas para tecnologias utilizadas pelos
  dispositivos do inventario original.
- Tecnologias exclusivamente presentes nos postes
  nao exigem automaticamente metricas adicionais
  na validacao estrutural inicial.
- Nao invente metricas.
- Preserve requisitos explicitos anteriores.
- Utilize update_scenario para requisitos conhecidos.
- Limites de busca nao garantem cobertura.
- Nao execute add_repeaters, compute_metrics, solve,
  MCP ou Planning Service.
- Nao confirme nem finalize sem validacao
  deterministica e aprovacao explicita.
"""
