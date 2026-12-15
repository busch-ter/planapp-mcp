"""Explicit approval of candidate mesh infrastructure.

Approval is bound to the project, source files, mapping,
network nodes and compiled pole inventory.

This module does not publish files or invoke an LLM.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json

from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from .nodes_compiler import NodesCompiler

from .nodes_inventory_approval import (
    _normalize,
    _project_identity,
)

from .poles_compiler import (
    POLES_COLUMNS,
    PolesCompiler,
)

from .poles_source_generic import (
    PolesConfig,
    PolesSourceConfig,
    read_poles_sources,
)

from .project_planner import resolve_project_planner


class PolesApprovalError(ValueError):
    """Missing, invalid or stale pole inventory approval."""


POLES_APPROVAL_COMMANDS = {
    "pt": "Confirmo o inventário de postes",
    "en": "I confirm the pole inventory",
    "es": "Confirmo el inventario de postes",
}


def is_explicit_poles_confirmation(
    message: str,
) -> bool:

    if not isinstance(message, str):
        return False

    if any(
        char in message
        for char in (
            "?", "¿", '"', "'", "“", "”",
            "‘", "’", "«", "»", "`",
        )
    ):
        return False

    return _normalize(message) in {
        _normalize(command)
        for command in POLES_APPROVAL_COMMANDS.values()
    }


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _file_digest(path: Path) -> str:

    if path.is_symlink() or not path.is_file():
        raise PolesApprovalError(
            f"Invalid or unsafe file: {path.name}"
        )

    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def _canonical_json(value) -> str:

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


@dataclass(frozen=True)
class PolesInventoryPreview:

    mapping_json: str
    mapping_sha256: str

    source_sha256: tuple[tuple[str, str], ...]

    nodes_sha256: str
    inventory_sha256: str

    csv_content: bytes

    row_count: int
    profile_counts: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class PendingPolesInventory:

    project_path: Path
    preview: PolesInventoryPreview


@dataclass(frozen=True)
class ApprovedPolesInventory:

    project_path: Path
    preview: PolesInventoryPreview


def assert_poles_publication_available(
    project_path: Path,
) -> None:

    project = _project_identity(project_path)

    data = project / "data"

    if data.is_symlink() or not data.is_dir():
        raise PolesApprovalError(
            "Invalid or unsafe data directory."
        )

    protected = (
        project / "poles.csv",
        project / "poles_config.toml",
        project / "poles_inventory.json",
        project / "scenario.toml",
        data / "poles_config.toml",
        project / ".nodes_transaction",
        project / ".scenario_transaction",
        project / ".poles_transaction",
    )

    for path in protected:
        if path.exists() or path.is_symlink():
            raise PolesApprovalError(
                f"Existing output or transaction protected: "
                f"{path.name}"
            )

    if resolve_project_planner(project) != "mesh":
        raise PolesApprovalError(
            "Explicit or persisted mesh planner required."
        )

    nodes = project / "nodes.csv"

    if nodes.is_symlink() or not nodes.is_file():
        raise PolesApprovalError(
            "A valid nodes.csv is required first."
        )


def _mapping_json(config: PolesConfig) -> str:

    if not isinstance(config, PolesConfig):
        raise PolesApprovalError(
            "Invalid pole mapping configuration."
        )

    if not config.sources:
        raise PolesApprovalError(
            "At least one pole source is required."
        )

    if any(
        not isinstance(source, PolesSourceConfig)
        for source in config.sources
    ):
        raise PolesApprovalError(
            "Invalid pole source configuration."
        )

    return _canonical_json(asdict(config))


def _restore_config(
    mapping_json: str,
) -> PolesConfig:

    data = json.loads(mapping_json)

    return PolesConfig(
        sources=tuple(
            PolesSourceConfig(**source)
            for source in data["sources"]
        ),
        merge_mode=data["merge_mode"],
    )


def _source_path(
    data: Path,
    filename: str,
) -> Path:

    if not isinstance(filename, str) or not filename.strip():
        raise PolesApprovalError(
            "Invalid source filename."
        )

    relative = Path(filename)

    if relative.is_absolute() or ".." in relative.parts:
        raise PolesApprovalError(
            f"Unsafe source path: {filename}"
        )

    path = data

    for part in relative.parts:

        path = path / part

        if path.is_symlink():
            raise PolesApprovalError(
                f"Symbolic link in source path: {filename}"
            )

    if not path.is_file():
        raise PolesApprovalError(
            f"Source file not found: {filename}"
        )

    if not path.resolve().is_relative_to(data.resolve()):
        raise PolesApprovalError(
            f"Source outside data directory: {filename}"
        )

    return path


def _source_digests(
    project: Path,
    config: PolesConfig,
) -> tuple[tuple[str, str], ...]:

    data = project / "data"

    if data.is_symlink() or not data.is_dir():
        raise PolesApprovalError(
            "Invalid or unsafe data directory."
        )

    digests = {}

    for source in config.sources:

        path = _source_path(
            data,
            source.file,
        )

        name = path.relative_to(data).as_posix()

        if name in digests:
            raise PolesApprovalError(
                f"Repeated pole source: {name}"
            )

        digests[name] = _file_digest(path)

    return tuple(sorted(digests.items()))


def _csv_content(records) -> bytes:

    stream = io.StringIO(newline="")

    writer = csv.DictWriter(
        stream,
        fieldnames=POLES_COLUMNS,
        lineterminator="\n",
    )

    writer.writeheader()
    writer.writerows(records)

    return stream.getvalue().encode("utf-8")


def _build_preview(
    project: Path,
    config: PolesConfig,
) -> PolesInventoryPreview:

    assert_poles_publication_available(project)

    mapping_json = _mapping_json(config)

    # Work with an independent copy of the mapping.
    config = _restore_config(mapping_json)

    nodes_path = project / "nodes.csv"

    nodes_before = _file_digest(nodes_path)

    sources_before = _source_digests(
        project,
        config,
    )

    nodes = NodesCompiler(project).read_csv(
        nodes_path
    )

    if not nodes:
        raise PolesApprovalError(
            "Network node inventory is empty."
        )

    node_ids = {
        row["site_id"]
        for row in nodes
    }

    records = read_poles_sources(
        project / "data",
        config,
        node_ids=node_ids,
    )

    records = PolesCompiler.validate_records(
        records,
        node_ids=node_ids,
    )

    content = _csv_content(records)

    profiles = Counter(
        row["device_profile"]
        for row in records
    )

    # Detect changes during compilation.
    if _file_digest(nodes_path) != nodes_before:
        raise PolesApprovalError(
            "nodes.csv changed during pole compilation."
        )

    if _source_digests(project, config) != sources_before:
        raise PolesApprovalError(
            "Pole sources changed during compilation."
        )

    assert_poles_publication_available(project)

    return PolesInventoryPreview(
        mapping_json=mapping_json,
        mapping_sha256=_sha256(
            mapping_json.encode("utf-8")
        ),
        source_sha256=sources_before,
        nodes_sha256=nodes_before,
        inventory_sha256=_sha256(content),
        csv_content=content,
        row_count=len(records),
        profile_counts=tuple(
            sorted(profiles.items())
        ),
    )


def prepare_poles_proposal(
    project_path: Path,
    config: PolesConfig,
) -> PendingPolesInventory:

    project = _project_identity(project_path)

    preview = _build_preview(
        project,
        config,
    )

    return PendingPolesInventory(
        project_path=project,
        preview=preview,
    )


def verify_poles_preview(
    project_path: Path,
    preview: PolesInventoryPreview,
) -> PolesInventoryPreview:

    if not isinstance(
        preview,
        PolesInventoryPreview,
    ):
        raise PolesApprovalError(
            "Invalid pole inventory preview."
        )

    project = _project_identity(project_path)

    config = _restore_config(
        preview.mapping_json
    )

    regenerated = _build_preview(
        project,
        config,
    )

    if regenerated != preview:
        raise PolesApprovalError(
            "Pole inventory proposal changed. "
            "Generate and approve a new proposal."
        )

    return regenerated


def approve_poles_inventory(
    project_path: Path,
    proposal: PendingPolesInventory | None,
    user_message: str,
) -> ApprovedPolesInventory:

    if not is_explicit_poles_confirmation(
        user_message
    ):
        raise PolesApprovalError(
            "Explicit pole inventory confirmation required."
        )

    if not isinstance(
        proposal,
        PendingPolesInventory,
    ):
        raise PolesApprovalError(
            "No pending pole inventory proposal."
        )

    project = _project_identity(project_path)

    if project != proposal.project_path:
        raise PolesApprovalError(
            "Pole inventory belongs to a different project."
        )

    preview = verify_poles_preview(
        project,
        proposal.preview,
    )

    return ApprovedPolesInventory(
        project_path=project,
        preview=preview,
    )
