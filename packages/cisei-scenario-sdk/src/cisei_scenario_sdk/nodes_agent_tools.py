"""Ferramentas deterministicas de investigacao de fontes.

Nao executa planejamento, MCP ou chamadas a LLM.
Nao modifica arquivos do projeto.
"""

from __future__ import annotations

import csv

from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class NodesAgentToolsError(ValueError):
    """Erro na investigacao das fontes."""


class NodesAgentTools:

    SUPPORTED_SUFFIXES = {
        ".csv",
        ".tsv",
        ".txt",
    }

    SUPPORTED_ENCODINGS = {
        "utf-8",
        "utf-8-sig",
        "cp1252",
        "latin-1",
    }

    SUPPORTED_DELIMITERS = {
        ",",
        ";",
        "\t",
        "|",
    }

    MAX_FILES = 250
    MAX_SAMPLE_ROWS = 20
    MAX_SAMPLE_CHARS = 500
    MAX_PROFILE_VALUES = 20

    MAX_CATEGORY_CHARS = 80
    MAX_CATEGORY_COLUMNS = 20
    MAX_SCAN_ROWS = 1_000_000
    MAX_COLUMNS = 512

    def __init__(
        self,
        project_path: str | Path,
    ) -> None:

        self.project_path = Path(
            project_path
        ).resolve()

        self.data_path = (
            self.project_path / "data"
        )

    def _data_root(self) -> Path:

        if self.data_path.is_symlink():

            raise NodesAgentToolsError(
                "O diretorio data nao pode ser "
                "um link simbolico."
            )

        if not self.data_path.is_dir():

            raise FileNotFoundError(
                self.data_path
            )

        return self.data_path.resolve()

    def _resolve_source(
        self,
        filename: str,
    ) -> Path:

        root = self._data_root()

        relative = Path(filename)

        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not relative.parts
        ):

            raise NodesAgentToolsError(
                "Caminho de fonte invalido."
            )

        current = root

        for part in relative.parts:

            current = current / part

            if current.is_symlink():

                raise NodesAgentToolsError(
                    "Links simbolicos nao sao "
                    "permitidos."
                )

        path = current.resolve()

        if not path.is_relative_to(root):

            raise NodesAgentToolsError(
                "Fonte fora do diretorio data."
            )

        if not path.is_file():

            raise FileNotFoundError(path)

        if (
            path.suffix.lower()
            not in self.SUPPORTED_SUFFIXES
        ):

            raise NodesAgentToolsError(
                f"Formato ainda nao suportado: "
                f"{path.suffix}"
            )

        return path

    def _relative(
        self,
        path: Path,
    ) -> str:

        return path.relative_to(
            self._data_root()
        ).as_posix()

    def _preview(
        self,
        value: str,
    ) -> str:

        if len(value) <= self.MAX_SAMPLE_CHARS:
            return value

        return (
            value[:self.MAX_SAMPLE_CHARS]
            + "..."
        )

    def list_sources(
        self,
    ) -> dict[str, Any]:
        """Inventaria fontes sem alterar seu conteudo."""

        root = self._data_root()

        sources = []
        truncated = False

        for path in sorted(root.rglob("*")):

            relative = path.relative_to(root)

            if ".ipynb_checkpoints" in relative.parts:
                continue

            if any(
                (root.joinpath(*relative.parts[:i]))
                .is_symlink()
                for i in range(
                    1,
                    len(relative.parts) + 1,
                )
            ):
                continue

            if not path.is_file():
                continue

            if len(sources) >= self.MAX_FILES:

                truncated = True
                break

            sources.append({
                "file": relative.as_posix(),
                "size_bytes": path.stat().st_size,
                "format": path.suffix.lower(),
                "supported": (
                    path.suffix.lower()
                    in self.SUPPORTED_SUFFIXES
                ),
            })

        return {
            "sources": sources,
            "count": len(sources),
            "truncated": truncated,
        }

    def _detect_format(
        self,
        path: Path,
        *,
        encoding: str | None = None,
        delimiter: str | None = None,
    ) -> tuple[str, str]:

        if (
            encoding is not None
            and encoding
            not in self.SUPPORTED_ENCODINGS
        ):

            raise NodesAgentToolsError(
                f"Codificacao nao suportada: "
                f"{encoding}"
            )

        if (
            delimiter is not None
            and delimiter
            not in self.SUPPORTED_DELIMITERS
        ):

            raise NodesAgentToolsError(
                "Delimitador nao suportado."
            )

        candidates = (
            [encoding]
            if encoding is not None
            else [
                "utf-8-sig",
                "cp1252",
                "latin-1",
            ]
        )

        selected = None
        sample = None

        for candidate in candidates:

            try:

                with path.open(
                    "r",
                    encoding=candidate,
                    newline="",
                    errors="strict",
                ) as stream:

                    sample = stream.read(65536)

                selected = candidate
                break

            except UnicodeError:

                continue

        if selected is None:

            raise NodesAgentToolsError(
                "Nao foi possivel decodificar "
                "a amostra da fonte."
            )

        if not sample or not sample.strip():

            raise NodesAgentToolsError(
                "Fonte vazia."
            )

        if delimiter is None:

            try:

                dialect = csv.Sniffer().sniff(
                    sample,
                    delimiters=",;\t|",
                )

                delimiter = dialect.delimiter

            except csv.Error as exc:

                raise NodesAgentToolsError(
                    "Delimitador nao identificado. "
                    "Informe-o explicitamente."
                ) from exc

        return selected, delimiter

    @contextmanager
    def _open_table(
        self,
        filename: str,
        *,
        encoding: str | None = None,
        delimiter: str | None = None,
    ):

        path = self._resolve_source(
            filename
        )

        encoding, delimiter = (
            self._detect_format(
                path,
                encoding=encoding,
                delimiter=delimiter,
            )
        )

        with path.open(
            "r",
            encoding=encoding,
            newline="",
            errors="strict",
        ) as stream:

            reader = csv.DictReader(
                stream,
                delimiter=delimiter,
                strict=True,
            )

            headers = reader.fieldnames

            if (
                not headers
                or any(
                    not name.strip()
                    for name in headers
                )
            ):

                raise NodesAgentToolsError(
                    "Cabecalho vazio ou invalido."
                )

            if len(headers) > self.MAX_COLUMNS:

                raise NodesAgentToolsError(
                    "Limite de colunas excedido."
                )

            if len(headers) != len(set(headers)):

                raise NodesAgentToolsError(
                    "Cabecalho com colunas "
                    "duplicadas."
                )

            yield (
                reader,
                {
                    "file": self._relative(path),
                    "encoding": encoding,
                    "delimiter": delimiter,
                    "columns": list(headers),
                    "size_bytes": path.stat().st_size,
                },
            )

    def _iter_rows(
        self,
        reader,
    ):

        for index, row in enumerate(
            reader,
            start=1,
        ):

            if index > self.MAX_SCAN_ROWS:

                raise NodesAgentToolsError(
                    "Limite de registros excedido. "
                    "Analise integral nao concluida."
                )

            if (
                None in row
                or any(
                    value is None
                    for value in row.values()
                )
            ):

                raise NodesAgentToolsError(
                    f"Registro {index}: quantidade "
                    "de campos incompativel "
                    "com o cabecalho."
                )

            yield index, row

    @staticmethod
    def _is_numeric_category(value: str) -> bool:
        """Identifica valores numericos sem converter identificadores."""

        candidate = value.strip()

        try:
            float(candidate.replace(",", "."))
            return True
        except (ValueError, OverflowError):
            return False

    def inspect_source(
        self,
        filename: str,
        *,
        encoding: str | None = None,
        delimiter: str | None = None,
        include_categories: bool = False,
    ) -> dict[str, Any]:
        """Inspeciona estrutura e, opcionalmente, categorias.

        O resumo categorico e deterministico, limitado e somente leitura.
        A divulgacao ao LLM depende da politica de autorizacao externa.
        """

        if not isinstance(include_categories, bool):
            raise NodesAgentToolsError(
                "include_categories deve ser booleano."
            )

        with self._open_table(
            filename,
            encoding=encoding,
            delimiter=delimiter,
        ) as (reader, metadata):

            count = 0

            candidates = (
                {
                    name: Counter()
                    for name in metadata["columns"]
                }
                if include_categories
                else {}
            )

            missing = {
                name: 0
                for name in candidates
            }

            for _, row in self._iter_rows(reader):

                count += 1

                if not include_categories:
                    continue

                for name in tuple(candidates):

                    value = row[name].strip()

                    if not value:
                        missing[name] += 1
                        continue

                    if (
                        len(value) > self.MAX_CATEGORY_CHARS
                        or self._is_numeric_category(value)
                        or not all(
                            char.isprintable()
                            for char in value
                        )
                    ):
                        del candidates[name]
                        continue

                    counts = candidates[name]

                    if (
                        value not in counts
                        and len(counts)
                        >= self.MAX_PROFILE_VALUES
                    ):
                        del candidates[name]
                        continue

                    counts[value] += 1

            result = {
                **metadata,
                "row_count": count,
                "scan_complete": True,
            }

            if not include_categories:
                return result

            categorical = {}

            for name, counts in candidates.items():

                nonempty = sum(counts.values())

                if not nonempty:
                    continue

                # Nao divulgar automaticamente colunas
                # compostas exclusivamente por valores unicos.
                if len(counts) == nonempty:
                    continue

                categorical[name] = {
                    "distinct_count": len(counts),
                    "missing_count": missing[name],
                    "nonempty_count": nonempty,
                    "complete": True,
                    "values": dict(sorted(counts.items())),
                }

            eligible_count = len(categorical)

            selected = dict(
                list(categorical.items())[
                    :self.MAX_CATEGORY_COLUMNS
                ]
            )

            result["categorical_columns"] = selected

            result["categorical_summary"] = {
                "heuristic": True,
                "scan_complete": True,
                "eligible_column_count": eligible_count,
                "included_column_count": len(selected),
                "omitted_column_count": (
                    len(metadata["columns"]) - len(selected)
                ),
                "truncated": (
                    eligible_count > len(selected)
                ),
                "max_distinct_values": (
                    self.MAX_PROFILE_VALUES
                ),
                "max_value_chars": (
                    self.MAX_CATEGORY_CHARS
                ),
                "max_columns": (
                    self.MAX_CATEGORY_COLUMNS
                ),
            }

            return result

    def sample_rows(
        self,
        filename: str,
        *,
        columns: list[str] | None = None,
        limit: int = 5,
        encoding: str | None = None,
        delimiter: str | None = None,
    ) -> dict[str, Any]:
        """Retorna amostra limitada dos registros."""

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= self.MAX_SAMPLE_ROWS
        ):

            raise NodesAgentToolsError(
                "Quantidade de amostras invalida."
            )

        with self._open_table(
            filename,
            encoding=encoding,
            delimiter=delimiter,
        ) as (reader, metadata):

            selected = (
                metadata["columns"]
                if columns is None
                else columns
            )

            if (
                not isinstance(selected, list)
                or not selected
                or not all(
                    isinstance(name, str)
                    for name in selected
                )
            ):

                raise NodesAgentToolsError(
                    "Selecao de colunas invalida."
                )

            unknown = (
                set(selected)
                - set(metadata["columns"])
            )

            if unknown:

                raise NodesAgentToolsError(
                    f"Colunas inexistentes: "
                    f"{sorted(unknown)}"
                )

            samples = []
            truncated = False

            for index, row in self._iter_rows(reader):

                if len(samples) >= limit:

                    truncated = True
                    break

                samples.append({
                    "record": index,
                    "values": {
                        name: self._preview(row[name])
                        for name in selected
                    },
                })

            return {
                **metadata,
                "samples": samples,
                "truncated": truncated,
            }

    def profile_column(
        self,
        filename: str,
        column: str,
        *,
        encoding: str | None = None,
        delimiter: str | None = None,
    ) -> dict[str, Any]:
        """Investiga lacunas, cardinalidade e frequencias."""

        with self._open_table(
            filename,
            encoding=encoding,
            delimiter=delimiter,
        ) as (reader, metadata):

            if column not in metadata["columns"]:

                raise NodesAgentToolsError(
                    f"Coluna inexistente: {column}"
                )

            counts = Counter()
            total = 0
            missing = 0

            for _, row in self._iter_rows(reader):

                total += 1

                value = row[column].strip()

                if not value:

                    missing += 1
                    continue

                counts[value] += 1

            nonempty = total - missing

            duplicate_rows = sum(
                count - 1
                for count in counts.values()
                if count > 1
            )

            return {
                **metadata,
                "column": column,
                "row_count": total,
                "missing_count": missing,
                "nonempty_count": nonempty,
                "distinct_count": len(counts),
                "duplicate_rows": duplicate_rows,
                "is_unique_nonempty": (
                    nonempty > 0
                    and len(counts) == nonempty
                ),
                "is_candidate_key": (
                    total > 0
                    and missing == 0
                    and len(counts) == total
                ),
                "frequent_values": [
                    {
                        "value": self._preview(value),
                        "count": count,
                    }
                    for value, count
                    in counts.most_common(
                        self.MAX_PROFILE_VALUES
                    )
                ],
                "scan_complete": True,
            }

    def _key_inventory(
        self,
        filename: str,
        column: str,
        *,
        encoding: str | None = None,
        delimiter: str | None = None,
    ):

        with self._open_table(
            filename,
            encoding=encoding,
            delimiter=delimiter,
        ) as (reader, metadata):

            if column not in metadata["columns"]:

                raise NodesAgentToolsError(
                    f"Coluna inexistente: {column}"
                )

            counts = Counter()
            missing = 0

            for _, row in self._iter_rows(reader):

                value = row[column].strip()

                if not value:

                    missing += 1
                    continue

                counts[value] += 1

            return counts, missing

    def inspect_relationship(
        self,
        left_file: str,
        left_column: str,
        right_file: str,
        right_column: str,
        *,
        left_encoding: str | None = None,
        left_delimiter: str | None = None,
        right_encoding: str | None = None,
        right_delimiter: str | None = None,
    ) -> dict[str, Any]:
        """Compara inventarios por igualdade textual de chaves."""

        left, left_missing = self._key_inventory(
            left_file,
            left_column,
            encoding=left_encoding,
            delimiter=left_delimiter,
        )

        right, right_missing = self._key_inventory(
            right_file,
            right_column,
            encoding=right_encoding,
            delimiter=right_delimiter,
        )

        left_ids = set(left)
        right_ids = set(right)

        shared = left_ids & right_ids

        left_only = left_ids - right_ids
        right_only = right_ids - left_ids

        left_duplicates = sum(
            count - 1
            for count in left.values()
            if count > 1
        )

        right_duplicates = sum(
            count - 1
            for count in right.values()
            if count > 1
        )

        if not shared:

            cardinality = "no_overlap"

        else:

            left_many = any(
                left[key] > 1
                for key in shared
            )

            right_many = any(
                right[key] > 1
                for key in shared
            )

            if left_many and right_many:
                cardinality = "many_to_many"

            elif left_many:
                cardinality = "many_to_one"

            elif right_many:
                cardinality = "one_to_many"

            else:
                cardinality = "one_to_one"

        compatible = (
            bool(shared)
            and not left_only
            and not right_only
            and not left_missing
            and not right_missing
            and not left_duplicates
            and not right_duplicates
        )

        return {
            "left_file": left_file,
            "left_column": left_column,
            "right_file": right_file,
            "right_column": right_column,
            "left_distinct_keys": len(left_ids),
            "right_distinct_keys": len(right_ids),
            "shared_keys": len(shared),
            "left_only_count": len(left_only),
            "right_only_count": len(right_only),
            "left_missing_count": left_missing,
            "right_missing_count": right_missing,
            "left_duplicate_rows": left_duplicates,
            "right_duplicate_rows": right_duplicates,
            "cardinality": cardinality,
            "left_coverage": (
                len(shared) / len(left_ids)
                if left_ids else None
            ),
            "right_coverage": (
                len(shared) / len(right_ids)
                if right_ids else None
            ),
            "left_only_examples": [
                self._preview(value)
                for value in sorted(left_only)[:10]
            ],
            "right_only_examples": [
                self._preview(value)
                for value in sorted(right_only)[:10]
            ],
            "strict_join_compatible": compatible,
            "scan_complete": True,
        }
