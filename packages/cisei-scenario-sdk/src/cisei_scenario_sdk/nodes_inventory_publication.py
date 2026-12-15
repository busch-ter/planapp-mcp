"""Protected publication of approved generated inventories.

The canonical CSV is published last.

Existing files are never replaced. Original source files
are never modified.

This module does not invoke an LLM or execute planning.
"""

from __future__ import annotations

import csv
import fcntl
import hashlib
import io
import json
import os
import stat
import tempfile

from dataclasses import dataclass
from pathlib import Path

from .nodes_compiler import NodesCompiler

from .nodes_inventory_approval import (
    ApprovedInventory,
    assert_publication_available,
    verify_inventory_preview,
)

from .nodes_inventory_generator import (
    GENERATOR_VERSION,
)


class InventoryPublicationError(RuntimeError):
    """Inventory publication failed or was blocked."""


@dataclass(frozen=True)
class PublishedInventory:
    nodes_path: Path
    provenance_path: Path
    row_count: int
    nodes_sha256: str
    specification_sha256: str
    inventory_sha256: str


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _csv_content(preview) -> bytes:
    stream = io.StringIO(newline="")

    writer = csv.writer(
        stream,
        lineterminator="\n",
    )

    writer.writerow(NodesCompiler.COLUMNS)
    writer.writerows(preview.rows)

    return stream.getvalue().encode("utf-8")


def _provenance_content(
    preview,
    nodes_sha256: str,
) -> bytes:
    document = {
        "format": "cisei-generated-inventory",
        "version": 1,
        "generator_version": GENERATOR_VERSION,
        "source": "conversation",
        "specification": json.loads(
            preview.specification_json
        ),
        "specification_sha256": (
            preview.specification_sha256
        ),
        "inventory_sha256": (
            preview.inventory_sha256
        ),
        "nodes_sha256": nodes_sha256,
        "row_count": preview.row_count,
        "profile_counts": dict(
            preview.profile_counts
        ),
        "kind_counts": dict(
            preview.kind_counts
        ),
    }

    return (
        json.dumps(
            document,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _stage_file(
    project: Path,
    content: bytes,
) -> Path:
    fd, name = tempfile.mkstemp(
        prefix=".inventory-stage-",
        dir=project,
    )

    path = Path(name)

    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())

        return path

    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _sync_directory(project: Path) -> None:
    fd = os.open(
        project,
        os.O_RDONLY | os.O_DIRECTORY,
    )

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _same_inode(
    first: Path,
    second: Path,
) -> bool:
    try:
        a = first.lstat()
        b = second.lstat()
    except FileNotFoundError:
        return False

    return (
        stat.S_ISREG(a.st_mode)
        and stat.S_ISREG(b.st_mode)
        and a.st_dev == b.st_dev
        and a.st_ino == b.st_ino
    )


def _remove_owned_output(
    staged: Path,
    destination: Path,
) -> None:
    # Never remove an unrelated destination.
    if _same_inode(staged, destination):
        destination.unlink()


def publish_approved_inventory(
    approved: ApprovedInventory,
) -> PublishedInventory:
    """Publish an inventory previously approved by the user.

    The application must enforce explicit user approval
    and consume its pending proposal.

    This function verifies content integrity and protects
    filesystem publication. It is not an authentication
    boundary against arbitrary Python callers.
    """

    if not isinstance(
        approved,
        ApprovedInventory,
    ):
        raise InventoryPublicationError(
            "Approved inventory required"
        )

    project = approved.project_path

    if (
        project.is_symlink()
        or not project.is_dir()
        or project.resolve(strict=True) != project
    ):
        raise InventoryPublicationError(
            "Invalid project identity"
        )

    preview = verify_inventory_preview(
        approved.preview
    )

    nodes_content = _csv_content(preview)
    nodes_sha256 = _sha256(nodes_content)

    provenance_content = _provenance_content(
        preview,
        nodes_sha256,
    )

    nodes_path = project / "nodes.csv"

    provenance_path = (
        project / "nodes_inventory.json"
    )

    from .nodes_transaction import LOCK, TRANSACTION

    lock_path = project / LOCK

    lock_fd = os.open(
        lock_path,
        os.O_CREAT
        | os.O_RDWR
        | os.O_NOFOLLOW
        | os.O_NONBLOCK,
        0o600,
    )

    staged = []
    published = []

    try:
        lock_stat = os.fstat(lock_fd)

        if not stat.S_ISREG(lock_stat.st_mode):
            raise InventoryPublicationError(
                "Invalid publication lock"
            )

        fcntl.flock(
            lock_fd,
            fcntl.LOCK_EX | fcntl.LOCK_NB,
        )

        poles_pending = project / ".poles_transaction"
        if poles_pending.exists() or poles_pending.is_symlink():
            raise InventoryPublicationError(
                "Pending pole transaction requires recovery."
            )

        pending_transaction = project / TRANSACTION

        if (
            pending_transaction.exists()
            or pending_transaction.is_symlink()
        ):
            raise InventoryPublicationError(
                "Pending source transaction requires recovery"
            )

        assert_publication_available(project)

        staged_nodes = _stage_file(
            project,
            nodes_content,
        )

        staged.append(staged_nodes)

        staged_provenance = _stage_file(
            project,
            provenance_content,
        )

        staged.append(staged_provenance)

        # Recheck before publishing anything.
        assert_publication_available(project)

        # Publish provenance first.
        # os.link fails if the destination exists.
        os.link(
            staged_provenance,
            provenance_path,
        )

        published.append(
            (staged_provenance, provenance_path)
        )

        _sync_directory(project)

        # Publish the canonical inventory last.
        os.link(
            staged_nodes,
            nodes_path,
        )

        published.append(
            (staged_nodes, nodes_path)
        )

        _sync_directory(project)

        if not _same_inode(
            staged_nodes,
            nodes_path,
        ):
            raise InventoryPublicationError(
                "Published CSV identity changed"
            )

        if not _same_inode(
            staged_provenance,
            provenance_path,
        ):
            raise InventoryPublicationError(
                "Published provenance identity changed"
            )

        if (
            _sha256(nodes_path.read_bytes())
            != nodes_sha256
        ):
            raise InventoryPublicationError(
                "Published CSV checksum mismatch"
            )

        if (
            provenance_path.read_bytes()
            != provenance_content
        ):
            raise InventoryPublicationError(
                "Published provenance mismatch"
            )

        return PublishedInventory(
            nodes_path=nodes_path,
            provenance_path=provenance_path,
            row_count=preview.row_count,
            nodes_sha256=nodes_sha256,
            specification_sha256=(
                preview.specification_sha256
            ),
            inventory_sha256=(
                preview.inventory_sha256
            ),
        )

    except BaseException:
        # Roll back only outputs created by this call.
        for source, destination in reversed(
            published
        ):
            _remove_owned_output(
                source,
                destination,
            )

        if published:
            _sync_directory(project)

        raise

    finally:
        try:
            for path in staged:
                path.unlink(missing_ok=True)

            if staged:
                _sync_directory(project)

        finally:
            os.close(lock_fd)


@dataclass(frozen=True)
class InventoryPublicationState:
    """Read-only diagnosis of generated inventory publication."""

    status: str
    detail: str
    row_count: int | None = None


def inspect_inventory_publication(
    project_path: Path,
) -> InventoryPublicationState:
    """Inspect publication integrity without modifying files.

    Projected coordinates may be populated later by ScenarioSession.
    Such changes are distinguished from other inventory modifications.

    This diagnostic does not authorize recovery or publication.
    """

    from .nodes_inventory_generator import generate_inventory

    project = Path(project_path)

    if project.is_symlink() or not project.is_dir():
        return InventoryPublicationState(
            "unsafe",
            "Invalid project directory",
        )

    nodes = project / "nodes.csv"
    provenance = project / "nodes_inventory.json"

    for path in (nodes, provenance):
        if path.is_symlink():
            return InventoryPublicationState(
                "unsafe",
                f"Symbolic link: {path.name}",
            )

        if path.exists() and not path.is_file():
            return InventoryPublicationState(
                "unsafe",
                f"Not a regular file: {path.name}",
            )

    if not provenance.exists():
        if nodes.exists():
            return InventoryPublicationState(
                "external_inventory",
                "Existing CSV without generated provenance",
            )

        return InventoryPublicationState(
            "absent",
            "No generated inventory publication",
        )

    try:
        document = json.loads(
            provenance.read_text(encoding="utf-8")
        )

        if not isinstance(document, dict):
            raise ValueError("Invalid provenance object")

        preview = generate_inventory(
            document["specification"]
        )

        expected_csv = _csv_content(preview)

        expected_sha256 = _sha256(expected_csv)

        expected_document = json.loads(
            _provenance_content(
                preview,
                expected_sha256,
            )
        )

        if document != expected_document:
            raise ValueError(
                "Provenance does not match regenerated inventory"
            )

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
    ):
        return InventoryPublicationState(
            "invalid_provenance",
            "Provenance validation failed",
        )

    if not nodes.exists():
        return InventoryPublicationState(
            "incomplete",
            "Valid provenance exists without canonical CSV",
            preview.row_count,
        )

    try:
        content = nodes.read_bytes()

        if _sha256(content) == expected_sha256:
            return InventoryPublicationState(
                "complete",
                "Published inventory matches provenance",
                preview.row_count,
            )

        with nodes.open(
            encoding="utf-8",
            newline="",
        ) as stream:
            reader = csv.DictReader(stream)

            if tuple(reader.fieldnames or ()) != (
                NodesCompiler.COLUMNS
            ):
                raise ValueError("Canonical columns changed")

            rows = list(reader)

        validated = NodesCompiler.validate_rows(rows)

        if len(validated) != preview.row_count:
            raise ValueError("Inventory record count changed")

        original = preview.records()

        for current, expected in zip(
            validated,
            original,
        ):
            for column in NodesCompiler.COLUMNS:
                if column in {"x", "y"}:
                    continue

                if current[column] != expected[column]:
                    raise ValueError(
                        "Inventory attributes changed"
                    )

        return InventoryPublicationState(
            "canonical_equivalent",
            "Canonical attributes match; CSV bytes differ",
            preview.row_count,
        )

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        csv.Error,
    ):
        return InventoryPublicationState(
            "modified_inventory",
            "CSV no longer matches generated inventory",
        )
