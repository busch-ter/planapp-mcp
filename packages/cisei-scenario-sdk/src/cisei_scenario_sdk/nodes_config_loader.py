"""Carregador estrito do nodes_config.toml de cada projeto; sem execução de Python."""
from __future__ import annotations
import tomllib
from pathlib import Path
from cisei_scenario_sdk.nodes_source_copel import CopelConfig, NodeRule


def load_nodes_config(path: str | Path) -> CopelConfig:
    path = Path(path)
    with path.open('rb') as f:
        d = tomllib.load(f)
    compiler = d.get('compiler', {})
    if compiler.get('adapter') != 'copel':
        raise ValueError(f'{path.name}: adapter não suportado: {compiler.get("adapter")!r}')
    if compiler.get('output', 'nodes.csv') != 'nodes.csv':
        raise ValueError('A saída canônica obrigatória é nodes.csv')
    for key in ('source_crs', 'allow_synthetic_site_ids', 'use_structure_height_as_mount_height', 'substation_zero_height_m'):
        if key not in compiler:
            raise ValueError(f'{path.name}: falta [compiler].{key}')
    def rule(section, *, automation=False):
        values = d.get(section, {})
        keys = ('device_profile', 'kind', 'connected', 'can_route') + (('mount_height_m',) if automation else ())
        missing = [k for k in keys if k not in values or values[k] == 'PREENCHER']
        if missing:
            raise ValueError(f'{path.name}: faltam campos em [{section}]: {", ".join(missing)}')
        if not isinstance(values['connected'], bool) or not isinstance(values['can_route'], bool):
            raise ValueError(f'{path.name}: [{section}] flags devem ser booleanos')
        return NodeRule(**{k: values[k] for k in keys})
    sub = rule('substations')
    tower = rule('external_towers')
    auto = rule('automation', automation=True)
    types = d.get('automation', {}).get('types')
    if not isinstance(types, list) or not types or not all(isinstance(x, str) and x.strip() for x in types):
        raise ValueError(f'{path.name}: [automation].types deve ser uma lista de tipos')
    return CopelConfig(
        source_crs=compiler['source_crs'],
        substation_rule=sub,
        external_tower_rule=tower,
        automation_rules={typ: auto for typ in types},
        substation_zero_height_m=compiler['substation_zero_height_m'],
        use_structure_height_as_mount_height=compiler['use_structure_height_as_mount_height'],
        allow_synthetic_site_ids=compiler['allow_synthetic_site_ids'],
    )


# ============================================================
# Adaptador generico de fontes declarativas
# ============================================================

def load_generic_config(config_path):
    """Carrega a configuracao declarativa do adaptador generico.

    Nao modifica arquivos, nao executa codigo e nao atribui
    parametros tecnicos ausentes.

    Retorna GenericConfig para uso pelo NodesCompiler.
    """

    from pathlib import Path

    import tomlkit

    from .nodes_source_generic import (
        GenericConfig,
        GenericSourceConfig,
        GenericSourceError,
        _validate_config,
    )

    path = Path(config_path)

    if not path.is_file():
        raise FileNotFoundError(path)

    try:
        document = tomlkit.parse(
            path.read_text(encoding="utf-8")
        ).unwrap()

    except (ValueError, UnicodeError) as exc:
        raise GenericSourceError(
            f"Configuracao TOML invalida: {path}"
        ) from exc

    allowed_root = {
        "compiler",
        "sources",
    }

    unknown_root = set(document) - allowed_root

    if unknown_root:
        raise GenericSourceError(
            "Secoes desconhecidas: "
            f"{sorted(unknown_root)}"
        )

    compiler = document.get("compiler")

    if not isinstance(compiler, dict):
        raise GenericSourceError(
            "Secao [compiler] obrigatoria."
        )

    allowed_compiler = {
        "adapter",
        "output",
        "merge_mode",
    }

    unknown_compiler = (
        set(compiler) - allowed_compiler
    )

    if unknown_compiler:
        raise GenericSourceError(
            "Parametros desconhecidos em compiler: "
            f"{sorted(unknown_compiler)}"
        )

    if compiler.get("adapter") != "generic":
        raise GenericSourceError(
            "compiler.adapter deve ser generic."
        )

    if compiler.get("output") != "nodes.csv":
        raise GenericSourceError(
            "compiler.output deve ser nodes.csv."
        )

    merge_mode = compiler.get(
        "merge_mode", "concat"
    )

    if merge_mode not in (
        "concat",
        "join_by_site_id",
    ):
        raise GenericSourceError(
            "compiler.merge_mode deve ser "
            "concat ou join_by_site_id."
        )

    raw_sources = document.get("sources")

    if (
        not isinstance(raw_sources, list)
        or not raw_sources
    ):
        raise GenericSourceError(
            "Informe pelo menos uma tabela [[sources]]."
        )

    allowed_source = {
        "file",
        "encoding",
        "delimiter",
        "decimal_separator",
        "source_crs",
        "columns",
        "constants",
        "value_maps",
        "generated",
    }

    required_source = {
        "file",
        "encoding",
        "delimiter",
        "columns",
    }

    sources = []

    seen_files = set()

    for index, raw in enumerate(
        raw_sources, start=1
    ):

        prefix = f"sources[{index}]"

        if not isinstance(raw, dict):
            raise GenericSourceError(
                f"{prefix}: tabela invalida."
            )

        unknown = set(raw) - allowed_source

        if unknown:
            raise GenericSourceError(
                f"{prefix}: parametros desconhecidos: "
                f"{sorted(unknown)}"
            )

        missing = required_source - set(raw)

        if missing:
            raise GenericSourceError(
                f"{prefix}: parametros obrigatorios "
                f"ausentes: {sorted(missing)}"
            )

        for field_name in (
            "file",
            "encoding",
            "delimiter",
        ):

            value = raw[field_name]

            if (
                not isinstance(value, str)
                or not value.strip()
            ):
                raise GenericSourceError(
                    f"{prefix}.{field_name}: "
                    "texto nao vazio obrigatorio."
                )

        filename = raw["file"]

        relative = Path(filename)

        if (
            relative.is_absolute()
            or ".." in relative.parts
        ):
            raise GenericSourceError(
                f"{prefix}.file: caminho externo "
                "nao permitido."
            )

        normalized_file = relative.as_posix()

        if normalized_file in seen_files:
            raise GenericSourceError(
                f"{prefix}: fonte repetida: "
                f"{filename}"
            )

        seen_files.add(normalized_file)

        columns = raw["columns"]

        if (
            not isinstance(columns, dict)
            or not columns
        ):
            raise GenericSourceError(
                f"{prefix}.columns: "
                "mapeamento obrigatorio."
            )

        constants = raw.get("constants", {})

        if not isinstance(constants, dict):
            raise GenericSourceError(
                f"{prefix}.constants: "
                "tabela invalida."
            )

        value_maps = raw.get("value_maps", {})

        if not isinstance(value_maps, dict):
            raise GenericSourceError(
                f"{prefix}.value_maps: tabela invalida."
            )

        generated = raw.get("generated", {})

        if not isinstance(generated, dict):
            raise GenericSourceError(
                f"{prefix}.generated: tabela invalida."
            )

        if generated and merge_mode != "concat":
            raise GenericSourceError(
                f"{prefix}: identificadores gerados "
                "exigem merge_mode=concat."
            )

        source_crs = raw.get("source_crs")

        if source_crs is not None:

            if (
                not isinstance(source_crs, str)
                or not source_crs.strip()
            ):
                raise GenericSourceError(
                    f"{prefix}.source_crs: "
                    "CRS invalido."
                )

        decimal_separator = raw.get(
            "decimal_separator", "."
        )

        if decimal_separator not in (".", ","):
            raise GenericSourceError(
                f"{prefix}.decimal_separator: "
                "separador decimal invalido."
            )

        source = GenericSourceConfig(
            file=filename,
            encoding=raw["encoding"],
            delimiter=raw["delimiter"],
            columns=dict(columns),
            constants=dict(constants),
            value_maps=dict(value_maps),
            generated=dict(generated),
            source_crs=source_crs,
            decimal_separator=decimal_separator,
        )

        try:
            _validate_config(source)

        except GenericSourceError as exc:
            raise GenericSourceError(
                f"{prefix}: {exc}"
            ) from exc

        sources.append(source)

    return GenericConfig(
        sources=tuple(sources),
        merge_mode=merge_mode,
    )
