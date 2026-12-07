"""Adaptador declarativo para fontes genericas de nodes.csv."""

from __future__ import annotations

import csv
import math

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pyproj import CRS, Transformer


class GenericSourceError(ValueError):
    """Configuracao ou dados insuficientes/inconsistentes."""

    def __init__(self, message, *, diagnostic=None):
        super().__init__(message)
        self.diagnostic = (
            dict(diagnostic)
            if diagnostic is not None
            else {}
        )


CANONICAL_COLUMNS = frozenset({
    "site_id",
    "device_profile",
    "kind",
    "lat",
    "lon",
    "x",
    "y",
    "mount_height_m",
    "connected",
    "can_route",
    "rank",
})


@dataclass(frozen=True)
class GenericSourceConfig:
    file: str
    encoding: str
    delimiter: str

    columns: dict[str, str]

    constants: dict[str, Any] = field(
        default_factory=dict
    )

    source_crs: str | None = None
    decimal_separator: str = "."

    value_maps: dict[str, Any] = field(
        default_factory=dict
    )

    generated: dict[str, Any] = field(
        default_factory=dict
    )


@dataclass(frozen=True)
class GenericConfig:
    sources: tuple[GenericSourceConfig, ...]
    merge_mode: str = "concat"


def _validate_config(
    config: GenericSourceConfig,
) -> None:

    if not config.file:
        raise GenericSourceError(
            "Arquivo de origem nao informado."
        )

    if not config.encoding:
        raise GenericSourceError(
            "Encoding nao informado."
        )

    if config.delimiter not in (
        ",", ";", "\t", "|"
    ):
        raise GenericSourceError(
            "Delimitador nao suportado."
        )

    if config.decimal_separator not in (
        ".", ","
    ):
        raise GenericSourceError(
            "Separador decimal invalido."
        )

    mapped = set(config.columns)
    constants = set(config.constants)

    unknown = (
        mapped | constants
    ) - CANONICAL_COLUMNS

    if unknown:
        raise GenericSourceError(
            f"Campos desconhecidos: {sorted(unknown)}"
        )

    overlap = mapped & constants

    if overlap:
        raise GenericSourceError(
            f"Campos mapeados e constantes: "
            f"{sorted(overlap)}"
        )

    for target, source in config.columns.items():

        if not isinstance(source, str) or not source.strip():
            raise GenericSourceError(
                f"Mapeamento invalido: {target}"
            )

    for target, value in config.constants.items():

        if not isinstance(
            value, (str, int, float, bool)
        ):
            raise GenericSourceError(
                f"Constante invalida: {target}"
            )

    if not isinstance(config.value_maps, dict):
        raise GenericSourceError(
            "value_maps deve ser uma tabela."
        )

    conditional = set(config.value_maps)

    unknown = conditional - CANONICAL_COLUMNS

    if unknown:
        raise GenericSourceError(
            f"Campos condicionais desconhecidos: "
            f"{sorted(unknown)}"
        )

    if "site_id" in conditional:
        raise GenericSourceError(
            "site_id nao pode ser definido por value_maps."
        )

    overlap = conditional & (mapped | constants)

    if overlap:
        raise GenericSourceError(
            "Campos condicionais tambem definidos "
            f"em columns ou constants: {sorted(overlap)}"
        )

    for target, rule in config.value_maps.items():

        if not isinstance(rule, dict):
            raise GenericSourceError(
                f"Regra condicional invalida: {target}"
            )

        if set(rule) != {"column", "values"}:
            raise GenericSourceError(
                f"value_maps.{target} exige "
                "exatamente column e values."
            )

        column = rule["column"]
        values = rule["values"]

        if (
            not isinstance(column, str)
            or not column.strip()
        ):
            raise GenericSourceError(
                f"Coluna condicional invalida: {target}"
            )

        if not isinstance(values, dict) or not values:
            raise GenericSourceError(
                f"Categorias ausentes: {target}"
            )

        for category, value in values.items():

            if (
                not isinstance(category, str)
                or not category.strip()
                or category != category.strip()
            ):
                raise GenericSourceError(
                    f"Categoria invalida: {target}"
                )

            if not isinstance(
                value, (str, int, float, bool)
            ):
                raise GenericSourceError(
                    f"Valor condicional invalido: {target}"
                )

            if isinstance(value, str) and not value.strip():
                raise GenericSourceError(
                    f"Valor condicional vazio: {target}"
                )

            if target in (
                "lat", "lon", "x", "y",
                "mount_height_m", "rank",
            ):
                _number(
                    value,
                    target,
                    config.decimal_separator,
                )

            elif target in ("connected", "can_route"):
                if str(value).strip().lower() not in (
                    "true", "false"
                ):
                    raise GenericSourceError(
                        f"Valor booleano invalido: {target}"
                    )

            elif target == "kind":
                if str(value).strip().lower() not in (
                    "leaf", "cell"
                ):
                    raise GenericSourceError(
                        "kind condicional invalido."
                    )

            elif target == "device_profile":
                if not isinstance(value, str):
                    raise GenericSourceError(
                        "device_profile deve ser texto."
                    )

    if not isinstance(config.generated, dict):
        raise GenericSourceError(
            "generated deve ser uma tabela."
        )

    generated = set(config.generated)

    if generated - {"site_id"}:
        raise GenericSourceError(
            "Somente site_id pode ser gerado."
        )

    overlap = generated & (
        mapped | constants | conditional
    )

    if overlap:
        raise GenericSourceError(
            "Campos gerados tambem definidos em "
            "columns, constants ou value_maps."
        )

    if "site_id" in generated:

        rule = config.generated["site_id"]

        if not isinstance(rule, dict):
            raise GenericSourceError(
                "generated.site_id deve ser uma tabela."
            )

        if set(rule) != {
            "strategy", "prefix", "start", "width"
        }:
            raise GenericSourceError(
                "generated.site_id exige exatamente "
                "strategy, prefix, start e width."
            )

        if rule["strategy"] != "sequence":
            raise GenericSourceError(
                "Estrategia de geracao nao suportada."
            )

        prefix = rule["prefix"]

        if (
            not isinstance(prefix, str)
            or not prefix
            or len(prefix) > 64
            or not prefix.isascii()
            or not all(
                c.isalnum() or c in "_-"
                for c in prefix
            )
        ):
            raise GenericSourceError(
                "Prefixo de site_id invalido."
            )

        start = rule["start"]
        width = rule["width"]

        if (
            type(start) is not int
            or not 0 <= start <= 999999999999
        ):
            raise GenericSourceError(
                "Inicio da sequencia invalido."
            )

        if (
            type(width) is not int
            or not 1 <= width <= 12
        ):
            raise GenericSourceError(
                "Largura da sequencia invalida."
            )

        if start >= 10 ** width:
            raise GenericSourceError(
                "Inicio excede a largura da sequencia."
            )

    if (
        "site_id" not in mapped
        and "site_id" not in generated
    ):
        raise GenericSourceError(
            "site_id deve ser associado a uma coluna "
            "ou possuir regra explicita de geracao."
        )

    available = (
        mapped | constants | conditional | generated
    )

    if config.source_crs:

        if not {"x", "y"} <= available:
            raise GenericSourceError(
                "source_crs exige x e y."
            )

        if {"lat", "lon"} & available:
            raise GenericSourceError(
                "Coordenadas geograficas e "
                "transformacao CRS ambiguas."
            )


def _resolve_source(
    data_path: Path,
    filename: str,
) -> Path:

    root = data_path.resolve()
    relative = Path(filename)

    if relative.is_absolute():
        raise GenericSourceError(
            "Caminho absoluto nao permitido."
        )

    if ".." in relative.parts:
        raise GenericSourceError(
            "Caminho externo nao permitido."
        )

    candidate = root

    for part in relative.parts:
        candidate = candidate / part

        if candidate.is_symlink():
            raise GenericSourceError(
                f"Link simbolico nao permitido: "
                f"{filename}"
            )

    path = candidate.resolve()

    if not path.is_relative_to(root):
        raise GenericSourceError(
            "Fonte fora do diretorio data."
        )

    if not path.is_file():
        raise FileNotFoundError(path)

    if path.suffix.lower() not in (
        ".csv", ".tsv", ".txt"
    ):
        raise GenericSourceError(
            f"Formato nao suportado: {path.suffix}"
        )

    return path


def _number(
    value: Any,
    field_name: str,
    decimal_separator: str,
) -> float:

    if isinstance(value, bool):
        raise GenericSourceError(
            f"Valor numerico invalido: {field_name}"
        )

    text = str(value).strip()

    if decimal_separator == ",":
        text = text.replace(",", ".")

    try:
        result = float(text)
    except (ValueError, TypeError) as exc:
        raise GenericSourceError(
            f"Valor numerico invalido em "
            f"{field_name}: {value!r}"
        ) from exc

    if not math.isfinite(result):

        if field_name == "rank" and result == math.inf:
            return result

        raise GenericSourceError(
            f"Valor nao finito: {field_name}"
        )

    return result


def _build_transformer(
    config: GenericSourceConfig,
) -> Transformer | None:

    if config.source_crs is None:
        return None

    try:
        source = CRS.from_user_input(
            config.source_crs
        )

        if not source.is_projected:
            raise GenericSourceError(
                "source_crs deve ser projetado."
            )

        return Transformer.from_crs(
            source,
            CRS.from_epsg(4326),
            always_xy=True,
        )

    except GenericSourceError:
        raise

    except Exception as exc:
        raise GenericSourceError(
            f"CRS invalido: {config.source_crs}"
        ) from exc


def _normalize_row(
    row: dict[str, Any],
    config: GenericSourceConfig,
    transformer: Transformer | None,
) -> dict[str, Any]:

    result = {
        key: value.strip()
        if isinstance(value, str)
        else value

        for key, value in row.items()
    }

    for key in (
        "lat",
        "lon",
        "x",
        "y",
        "mount_height_m",
        "rank",
    ):

        if key not in result:
            continue

        if result[key] in ("", None):
            continue

        result[key] = _number(
            result[key],
            key,
            config.decimal_separator,
        )

    if transformer is not None:

        if result.get("x") in ("", None):
            raise GenericSourceError(
                "Coordenada x ausente."
            )

        if result.get("y") in ("", None):
            raise GenericSourceError(
                "Coordenada y ausente."
            )

        lon, lat = transformer.transform(
            result["x"],
            result["y"],
            errcheck=True,
        )

        result["lat"] = _number(
            lat, "lat", "."
        )

        result["lon"] = _number(
            lon, "lon", "."
        )

    return result


def read_generic_source(
    data_path: Path,
    config: GenericSourceConfig,
) -> list[dict[str, Any]]:
    """Le uma fonte sem modificar o arquivo original."""

    _validate_config(config)

    path = _resolve_source(
        data_path,
        config.file,
    )

    transformer = _build_transformer(config)

    rows: list[dict[str, Any]] = []

    with path.open(
        "r",
        encoding=config.encoding,
        newline="",
    ) as stream:

        reader = csv.DictReader(
            stream,
            delimiter=config.delimiter,
            strict=True,
        )

        headers = reader.fieldnames or []

        if not headers:
            raise GenericSourceError(
                f"Fonte sem cabecalho: {config.file}"
            )

        if any(not h.strip() for h in headers):
            raise GenericSourceError(
                f"Cabecalho vazio: {config.file}"
            )

        if len(headers) != len(set(headers)):
            raise GenericSourceError(
                f"Cabecalhos duplicados: {config.file}"
            )

        required_columns = dict(config.columns)

        required_columns.update({
            target: rule["column"]
            for target, rule in config.value_maps.items()
        })

        missing = (
            set(required_columns.values())
            - set(headers)
        )

        if missing:
            raise GenericSourceError(
                f"Colunas ausentes em {config.file}: "
                f"{sorted(missing)}",
                diagnostic={
                    "code": "missing_source_columns",
                    "stage": "source_reading",
                    "missing_column_count": len(missing),
                    "affected_fields": sorted(
                        target
                        for target, original
                        in required_columns.items()
                        if original in missing
                    ),
                    "recoverable": True,
                },
            )

        for original in reader:

            line = reader.line_num

            if (
                None in original
                or any(
                    value is None
                    for value in original.values()
                )
            ):
                raise GenericSourceError(
                    f"{config.file}:{line}: "
                    "quantidade incorreta de campos."
                )

            row = {
                target: original[source]
                for target, source
                in config.columns.items()
            }

            row.update(config.constants)

            if "site_id" in config.generated:

                rule = config.generated["site_id"]
                number = rule["start"] + len(rows)
                width = rule["width"]

                if number >= 10 ** width:
                    raise GenericSourceError(
                        f"{config.file}:{line}: "
                        "sequencia de site_id esgotada.",
                        diagnostic={
                            "code": "site_id_sequence_overflow",
                            "stage": "source_reading",
                            "field": "site_id",
                            "recoverable": True,
                        },
                    )

                row["site_id"] = (
                    f"{rule['prefix']}{number:0{width}d}"
                )

            for target, rule in config.value_maps.items():

                category = original[
                    rule["column"]
                ].strip()

                values = rule["values"]

                if category not in values:
                    raise GenericSourceError(
                        f"{config.file}:{line}: "
                        f"categoria sem mapeamento em "
                        f"{rule['column']!r}: "
                        f"{category!r}; campo={target!r}.",
                        diagnostic={
                            "code": "unmapped_category",
                            "stage": "source_reading",
                            "field": target,
                            "recoverable": True,
                        },
                    )

                row[target] = values[category]

            try:
                row = _normalize_row(
                    row,
                    config,
                    transformer,
                )

            except Exception as exc:
                raise GenericSourceError(
                    f"{config.file}:{line}: {exc}",
                    diagnostic=getattr(
                        exc, "diagnostic", {}
                    ),
                ) from exc

            if not row.get("site_id"):
                raise GenericSourceError(f"{config.file}:{line}: "
                    "site_id ausente.", diagnostic={'code': 'missing_site_id', 'stage': 'source_reading', 'field': 'site_id', 'recoverable': True})

            rows.append(row)

    if not rows:
        raise GenericSourceError(f"Fonte sem registros: {config.file}", diagnostic={'code': 'empty_source', 'stage': 'source_reading', 'affected_rows': 0, 'recoverable': True})

    return rows


def read_generic_sources(
    data_path: Path,
    config: GenericConfig,
) -> list[dict[str, Any]]:
    """Le e consolida fontes conforme configuracao explicita."""

    if not config.sources:
        raise GenericSourceError(
            "Nenhuma fonte configurada."
        )

    if config.merge_mode not in (
        "concat",
        "join_by_site_id",
    ):
        raise GenericSourceError(
            f"Modo de consolidacao invalido: "
            f"{config.merge_mode}"
        )

    if (
        config.merge_mode == "join_by_site_id"
        and any(source.generated for source in config.sources)
    ):
        raise GenericSourceError(
            "Identificadores gerados exigem merge_mode=concat."
        )

    batches = []
    seen: set[Path] = set()

    for source in config.sources:

        path = _resolve_source(
            data_path,
            source.file,
        )

        if path in seen:
            raise GenericSourceError(
                f"Fonte repetida: {source.file}"
            )

        seen.add(path)

        rows = read_generic_source(
            data_path,
            source,
        )

        batches.append(
            (source.file, rows)
        )

    return consolidate_generic_sources(
        batches,
        merge_mode=config.merge_mode,
    )


# ============================================================
# Juncao deterministica de fontes complementares
# ============================================================

def _is_missing(value: Any) -> bool:
    """Identifica ausencia de valor sem descartar zero ou False."""

    return (
        value is None
        or (
            isinstance(value, str)
            and not value.strip()
        )
    )


def _comparable_value(
    field_name: str,
    value: Any,
) -> Any:
    """Normaliza valores exclusivamente para detectar conflitos."""

    if _is_missing(value):
        return None

    if field_name in (
        "lat",
        "lon",
        "x",
        "y",
        "mount_height_m",
        "rank",
    ):
        return _number(
            value,
            field_name,
            ".",
        )

    if field_name in (
        "connected",
        "can_route",
    ):

        if isinstance(value, bool):
            return value

        text = str(value).strip().lower()

        if text == "true":
            return True

        if text == "false":
            return False

        raise GenericSourceError(
            f"Valor booleano invalido em "
            f"{field_name}: {value!r}"
        )

    return str(value).strip()


def merge_generic_sources(
    sources: list[
        tuple[str, list[dict[str, Any]]]
    ],
    *,
    require_same_ids: bool = True,
) -> list[dict[str, Any]]:
    """Consolida fontes exclusivamente pela chave site_id.

    Rejeita chaves duplicadas dentro da mesma fonte.

    Valores ausentes podem ser complementados por outras
    fontes. Valores presentes e divergentes geram erro.

    Por padrao, todas as fontes complementares devem
    representar o mesmo conjunto de identificadores.

    Nao modifica as fontes nem escreve nodes.csv.
    """

    if not sources:
        raise GenericSourceError("Nenhuma fonte para consolidacao.", diagnostic={'code': 'empty_sources', 'stage': 'source_consolidation', 'source_count': 0, 'recoverable': True})

    merged: dict[str, dict[str, Any]] = {}

    provenance: dict[
        tuple[str, str], str
    ] = {}

    inventories: dict[str, set[str]] = {}

    for source_name, rows in sources:

        if source_name in inventories:
            raise GenericSourceError(f"Fonte repetida: {source_name}", diagnostic={'code': 'duplicate_source', 'stage': 'source_consolidation', 'recoverable': True})

        if not rows:
            raise GenericSourceError(f"Fonte vazia: {source_name}", diagnostic={'code': 'empty_source', 'stage': 'source_consolidation', 'affected_rows': 0, 'recoverable': True})

        source_ids: set[str] = set()

        for row in rows:

            raw_id = row.get("site_id")

            if _is_missing(raw_id):
                raise GenericSourceError(f"{source_name}: site_id ausente.", diagnostic={'code': 'missing_site_id', 'stage': 'source_consolidation', 'field': 'site_id', 'recoverable': True})

            site_id = str(raw_id).strip()

            if site_id in source_ids:
                raise GenericSourceError(f"{source_name}: site_id duplicado: "
                    f"{site_id}", diagnostic={'code': 'duplicate_site_id', 'stage': 'source_consolidation', 'field': 'site_id', 'recoverable': True})

            source_ids.add(site_id)

            unknown = (
                set(row) - CANONICAL_COLUMNS
            )

            if unknown:
                raise GenericSourceError(
                    f"{source_name}: campos desconhecidos: "
                    f"{sorted(unknown)}"
                )

            destination = merged.setdefault(
                site_id,
                {"site_id": site_id},
            )

            for field_name, value in row.items():

                if field_name == "site_id":
                    continue

                if _is_missing(value):
                    continue

                comparable = _comparable_value(
                    field_name,
                    value,
                )

                current = destination.get(
                    field_name
                )

                if _is_missing(current):

                    destination[field_name] = value

                    provenance[
                        (site_id, field_name)
                    ] = source_name

                    continue

                previous = _comparable_value(
                    field_name,
                    current,
                )

                if previous != comparable:

                    previous_source = provenance[
                        (site_id, field_name)
                    ]

                    raise GenericSourceError(f"Conflito para site_id={site_id!r}, "
                        f"campo={field_name!r}: "
                        f"{previous_source}={current!r}; "
                        f"{source_name}={value!r}.", diagnostic={'code': 'conflicting_field_values', 'stage': 'source_consolidation', 'field': field_name, 'source_count': 2, 'recoverable': True})

        inventories[source_name] = source_ids

    if require_same_ids:

        reference_name, reference_ids = next(
            iter(inventories.items())
        )

        for source_name, source_ids in (
            inventories.items()
        ):

            missing = reference_ids - source_ids
            extra = source_ids - reference_ids

            if missing or extra:

                raise GenericSourceError("Inventarios complementares "
                    "incompativeis: "
                    f"{reference_name} e {source_name}. "
                    f"IDs ausentes: {len(missing)}; "
                    f"IDs adicionais: {len(extra)}. "
                    f"Exemplos ausentes: "
                    f"{sorted(missing)[:10]}; "
                    f"exemplos adicionais: "
                    f"{sorted(extra)[:10]}.", diagnostic={'code': 'incompatible_inventories', 'stage': 'source_consolidation', 'missing_id_count': len(missing), 'extra_id_count': len(extra), 'reference_row_count': len(reference_ids), 'source_row_count': len(source_ids), 'recoverable': True})

    return [
        merged[site_id]
        for site_id in sorted(merged)
    ]



def consolidate_generic_sources(
    sources: list[
        tuple[str, list[dict[str, Any]]]
    ],
    *,
    merge_mode: str,
) -> list[dict[str, Any]]:
    """Aplica exclusivamente o modo declarado de consolidacao."""

    if merge_mode == "join_by_site_id":

        return merge_generic_sources(
            sources,
            require_same_ids=True,
        )

    if merge_mode == "concat":

        result = []
        seen_ids = set()

        for source_name, rows in sources:

            for row in rows:

                raw_id = row.get("site_id")

                if _is_missing(raw_id):
                    raise GenericSourceError(
                        f"{source_name}: site_id ausente.",
                        diagnostic={
                            "code": "missing_site_id",
                            "stage": "source_consolidation",
                            "field": "site_id",
                            "recoverable": True,
                        },
                    )

                site_id = str(raw_id).strip()

                if site_id in seen_ids:
                    raise GenericSourceError(
                        f"{source_name}: site_id duplicado: "
                        f"{site_id}",
                        diagnostic={
                            "code": "duplicate_site_id",
                            "stage": "source_consolidation",
                            "field": "site_id",
                            "recoverable": True,
                        },
                    )

                seen_ids.add(site_id)
                result.append(row)

        return result

    raise GenericSourceError(f"Modo de consolidacao invalido: {merge_mode}", diagnostic={'code': 'invalid_merge_mode', 'stage': 'source_consolidation', 'recoverable': True})
