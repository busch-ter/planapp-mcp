"""Declarative adapter for candidate mesh infrastructure."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .nodes_source_generic import (
    GenericConfig,
    GenericSourceConfig,
    GenericSourceError,
    read_generic_sources,
)

from .poles_compiler import (
    POLES_COLUMNS,
    PolesCompiler,
    PolesValidationError,
)


ALLOWED_SOURCE_FIELDS = frozenset(POLES_COLUMNS) | {
    "x", "y",
}


class PolesSourceError(PolesValidationError):
    """Invalid pole source configuration or data."""

    def __init__(self, message, *, diagnostic=None):
        super().__init__(message)
        self.diagnostic = dict(diagnostic or {})


@dataclass(frozen=True)
class PolesSourceConfig:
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
class PolesConfig:
    sources: tuple[PolesSourceConfig, ...]
    merge_mode: str = "concat"


def _translate_fields(
    values: dict[str, Any],
    *,
    section: str,
) -> dict[str, Any]:

    if not isinstance(values, dict):
        raise PolesSourceError(
            f"{section} deve ser uma tabela."
        )

    unknown = set(values) - ALLOWED_SOURCE_FIELDS

    if unknown:
        raise PolesSourceError(
            f"Campos nao permitidos em {section}: "
            f"{sorted(unknown, key=str)}."
        )

    return {
        "site_id" if key == "pole_id" else key:
        deepcopy(value)
        for key, value in values.items()
    }


def _translate_source(
    config: PolesSourceConfig,
) -> GenericSourceConfig:

    if not isinstance(config, PolesSourceConfig):
        raise PolesSourceError(
            "Configuracao de fonte invalida."
        )

    columns = _translate_fields(
        config.columns,
        section="columns",
    )

    constants = _translate_fields(
        config.constants,
        section="constants",
    )

    value_maps = _translate_fields(
        config.value_maps,
        section="value_maps",
    )

    generated = _translate_fields(
        config.generated,
        section="generated",
    )

    if set(generated) - {"site_id"}:
        raise PolesSourceError(
            "Somente pole_id pode ser gerado."
        )

    if "site_id" in constants:
        raise PolesSourceError(
            "pole_id nao pode ser uma constante."
        )

    if "site_id" in value_maps:
        raise PolesSourceError(
            "pole_id nao pode ser definido "
            "por value_maps."
        )

    available = (
        set(columns)
        | set(constants)
        | set(value_maps)
        | set(generated)
    )

    if available & {"x", "y"}:
        if not config.source_crs:
            raise PolesSourceError(
                "Coordenadas x/y exigem "
                "source_crs explicito."
            )

        if not {"x", "y"} <= available:
            raise PolesSourceError(
                "Coordenadas projetadas exigem x e y."
            )

    return GenericSourceConfig(
        file=config.file,
        encoding=config.encoding,
        delimiter=config.delimiter,
        columns=columns,
        constants=constants,
        source_crs=config.source_crs,
        decimal_separator=config.decimal_separator,
        value_maps=value_maps,
        generated=generated,
    )


def read_poles_sources(
    data_path: str | Path,
    config: PolesConfig,
    *,
    node_ids=None,
    device_profiles=None,
) -> list[dict[str, Any]]:
    """Compile and validate poles entirely in memory."""

    if not isinstance(config, PolesConfig):
        raise PolesSourceError(
            "Configuracao de postes invalida."
        )

    if not config.sources:
        raise PolesSourceError(
            "Nenhuma fonte de postes configurada."
        )

    merge_modes = {
        "concat": "concat",
        "join_by_pole_id": "join_by_site_id",
    }

    if config.merge_mode not in merge_modes:
        raise PolesSourceError(
            f"Modo de consolidacao invalido: "
            f"{config.merge_mode}."
        )

    data_path = Path(data_path)

    if data_path.is_symlink():
        raise PolesSourceError(
            "Diretorio data nao pode ser link simbolico."
        )

    if not data_path.is_dir():
        raise PolesSourceError(
            "Diretorio data inexistente."
        )

    translated = GenericConfig(
        sources=tuple(
            _translate_source(source)
            for source in config.sources
        ),
        merge_mode=merge_modes[config.merge_mode],
    )

    try:
        rows = read_generic_sources(
            data_path,
            translated,
        )

    except GenericSourceError as exc:

        diagnostic = deepcopy(exc.diagnostic)

        if diagnostic.get("field") == "site_id":
            diagnostic["field"] = "pole_id"

        if diagnostic.get("affected_fields"):
            diagnostic["affected_fields"] = [
                "pole_id" if field == "site_id" else field
                for field in diagnostic["affected_fields"]
            ]

        code_map = {
            "missing_site_id": "missing_pole_id",
            "duplicate_site_id": "duplicate_pole_id",
            "site_id_sequence_overflow":
                "pole_id_sequence_overflow",
        }

        if diagnostic.get("code") in code_map:
            diagnostic["code"] = code_map[
                diagnostic["code"]
            ]

        # Preserve the original exception as the cause.
        raise PolesSourceError(
            str(exc).replace("site_id", "pole_id"),
            diagnostic=diagnostic,
        ) from exc

    except (OSError, UnicodeError, LookupError) as exc:
        raise PolesSourceError(
            "Falha na leitura das fontes de postes."
        ) from exc

    records = []

    for row in rows:
        record = {
            "pole_id" if key == "site_id" else key: value
            for key, value in row.items()
            if key not in {"x", "y"}
        }

        records.append(record)

    return PolesCompiler.validate_records(
        records,
        node_ids=node_ids,
        device_profiles=device_profiles,
    )


__all__ = [
    "PolesSourceError",
    "PolesSourceConfig",
    "PolesConfig",
    "read_poles_sources",
]
