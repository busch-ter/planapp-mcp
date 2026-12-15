"""Protected publication of approved mesh pole inventories."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile

from pathlib import Path

from .nodes_compiler import NodesCompiler
from .nodes_transaction import _locked

from .poles_compiler import PolesCompiler

from .poles_inventory_approval import (
    ApprovedPolesInventory,
    assert_poles_publication_available,
    verify_poles_preview,
    _project_identity,
    _restore_config,
    _source_digests,
)

from .project_planner import resolve_project_planner


TRANSACTION = ".poles_transaction"

FILES = (
    "poles_inventory.json",
    "poles.csv",
)

SCHEMA_VERSION = 1


class PolesPublicationError(RuntimeError):
    """Unsafe or incomplete pole inventory publication."""


def _digest(path: Path) -> str:

    if path.is_symlink() or not path.is_file():
        raise PolesPublicationError(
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


def _identity(path: Path) -> str | None:

    if path.is_symlink():
        raise PolesPublicationError(
            f"Symbolic link protected: {path.name}"
        )

    if not path.exists():
        return None

    return _digest(path)


def _sync_directory(path: Path) -> None:

    fd = os.open(
        path,
        os.O_RDONLY | os.O_DIRECTORY,
    )

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path: Path, content: bytes) -> None:

    with path.open("xb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def _json_bytes(value: dict) -> bytes:

    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        ) + "\n"
    ).encode("utf-8")


def _read_json(path: Path) -> dict:

    _digest(path)

    def reject_duplicates(pairs):

        result = {}

        for key, value in pairs:

            if key in result:
                raise PolesPublicationError(
                    f"Repeated JSON key: {key}"
                )

            result[key] = value

        return result

    value = json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=reject_duplicates,
    )

    if not isinstance(value, dict):
        raise PolesPublicationError(
            f"Invalid JSON structure: {path.name}"
        )

    return value


def _valid_digest(value) -> bool:

    return (
        isinstance(value, str)
        and len(value) == 64
        and all(
            char in "0123456789abcdef"
            for char in value
        )
    )


def _check_project(project: Path) -> None:

    for name in (
        ".nodes_transaction",
        ".scenario_transaction",
        "scenario.toml",
        "poles_config.toml",
        "data/poles_config.toml",
    ):

        path = project / name

        if path.exists() or path.is_symlink():
            raise PolesPublicationError(
                f"Protected artifact: {name}"
            )

    if resolve_project_planner(project) != "mesh":
        raise PolesPublicationError(
            "Mesh planner required."
        )


def _provenance(preview) -> dict:

    return {
        "schema_version": SCHEMA_VERSION,
        "planner": "mesh",
        "origin": "approved_source_mapping",
        "mapping": json.loads(
            preview.mapping_json
        ),
        "mapping_sha256": preview.mapping_sha256,
        "source_sha256": dict(
            preview.source_sha256
        ),
        "nodes_sha256": preview.nodes_sha256,
        "inventory_sha256": preview.inventory_sha256,
        "row_count": preview.row_count,
        "profile_counts": dict(
            preview.profile_counts
        ),
    }


def _validate_staged(
    project: Path,
    journal: Path,
    manifest: dict,
) -> dict:

    if set(manifest) != {
        "schema_version",
        "project_path",
        "files",
    }:
        raise PolesPublicationError(
            "Invalid transaction manifest."
        )

    if (
        type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != SCHEMA_VERSION
    ):
        raise PolesPublicationError(
            "Unsupported transaction version."
        )

    if manifest["project_path"] != str(project):
        raise PolesPublicationError(
            "Transaction belongs to another project."
        )

    expected = manifest["files"]

    if (
        not isinstance(expected, dict)
        or set(expected) != set(FILES)
        or not all(
            _valid_digest(value)
            for value in expected.values()
        )
    ):
        raise PolesPublicationError(
            "Invalid transaction file identities."
        )

    for name in FILES:

        if _digest(journal / name) != expected[name]:
            raise PolesPublicationError(
                f"Staged file changed: {name}"
            )

        current = _identity(project / name)

        if current not in (
            None,
            expected[name],
        ):
            raise PolesPublicationError(
                f"Destination changed: {name}"
            )

    provenance = _read_json(
        journal / "poles_inventory.json"
    )

    if set(provenance) != {
        "schema_version",
        "planner",
        "origin",
        "mapping",
        "mapping_sha256",
        "source_sha256",
        "nodes_sha256",
        "inventory_sha256",
        "row_count",
        "profile_counts",
    }:
        raise PolesPublicationError(
            "Invalid pole provenance structure."
        )

    if (
        type(provenance["schema_version"]) is not int
        or provenance["schema_version"] != SCHEMA_VERSION
        or provenance["planner"] != "mesh"
        or provenance["origin"] != "approved_source_mapping"
    ):
        raise PolesPublicationError(
            "Invalid pole provenance identity."
        )

    if provenance["inventory_sha256"] != expected["poles.csv"]:
        raise PolesPublicationError(
            "Inventory digest mismatch."
        )

    nodes_path = project / "nodes.csv"

    if _digest(nodes_path) != provenance["nodes_sha256"]:
        raise PolesPublicationError(
            "nodes.csv changed after approval."
        )

    mapping_json = json.dumps(
        provenance["mapping"],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    mapping_digest = hashlib.sha256(
        mapping_json.encode("utf-8")
    ).hexdigest()

    if mapping_digest != provenance["mapping_sha256"]:
        raise PolesPublicationError(
            "Approved mapping changed."
        )

    config = _restore_config(mapping_json)

    sources = dict(
        _source_digests(project, config)
    )

    if sources != provenance["source_sha256"]:
        raise PolesPublicationError(
            "Approved pole sources changed."
        )

    nodes = NodesCompiler(project).read_csv(
        nodes_path
    )

    if not nodes:
        raise PolesPublicationError(
            "Network node inventory is empty."
        )

    records = PolesCompiler.validate_csv(
        journal / "poles.csv",
        node_ids={
            row["site_id"]
            for row in nodes
        },
    )

    if (
        type(provenance["row_count"]) is not int
        or len(records) != provenance["row_count"]
    ):
        raise PolesPublicationError(
            "Pole inventory row count mismatch."
        )

    counts = {}

    for row in records:

        profile = row["device_profile"]

        counts[profile] = (
            counts.get(profile, 0) + 1
        )

    if counts != provenance["profile_counts"]:
        raise PolesPublicationError(
            "Pole profile counts mismatch."
        )

    return provenance


def _publish_file(
    source: Path,
    destination: Path,
    expected: str,
) -> None:

    current = _identity(destination)

    if current == expected:
        return

    if current is not None:
        raise PolesPublicationError(
            f"Existing destination protected: "
            f"{destination.name}"
        )

    if _digest(source) != expected:
        raise PolesPublicationError(
            f"Staged file changed: {source.name}"
        )

    fd, name = tempfile.mkstemp(
        prefix=".poles_publish_",
        dir=destination.parent,
    )

    temporary = Path(name)

    try:

        with os.fdopen(fd, "wb") as output:

            with source.open("rb") as original:
                shutil.copyfileobj(
                    original,
                    output,
                )

            output.flush()
            os.fsync(output.fileno())

        if _digest(temporary) != expected:
            raise PolesPublicationError(
                "Temporary publication digest mismatch."
            )

        # Atomic creation without overwrite.
        os.link(
            temporary,
            destination,
        )

        _sync_directory(destination.parent)

        if _digest(destination) != expected:
            raise PolesPublicationError(
                "Published file digest mismatch."
            )

    finally:
        temporary.unlink(missing_ok=True)


def _recover_locked(
    project: Path,
) -> dict | None:

    journal = project / TRANSACTION

    if journal.is_symlink():
        raise PolesPublicationError(
            "Unsafe pole transaction journal."
        )

    if not journal.exists():
        return None

    if not journal.is_dir():
        raise PolesPublicationError(
            "Invalid pole transaction journal."
        )

    _check_project(project)

    manifest = _read_json(
        journal / "manifest.json"
    )

    provenance = _validate_staged(
        project,
        journal,
        manifest,
    )

    expected = manifest["files"]

    # Provenance first; inventory last.
    for name in FILES:

        _publish_file(
            journal / name,
            project / name,
            expected[name],
        )

    _validate_staged(
        project,
        journal,
        manifest,
    )

    for name in FILES:

        if _digest(project / name) != expected[name]:
            raise PolesPublicationError(
                f"Publication incomplete: {name}"
            )

    retired = Path(
        tempfile.mkdtemp(
            prefix=".poles_retired_",
            dir=project,
        )
    )

    retired.rmdir()

    os.rename(
        journal,
        retired,
    )

    _sync_directory(project)

    shutil.rmtree(retired)

    _sync_directory(project)

    return {
        "published": True,
        "planner": "mesh",
        "poles_path": str(
            project / "poles.csv"
        ),
        "provenance_path": str(
            project / "poles_inventory.json"
        ),
        "row_count": provenance["row_count"],
        "profile_counts": provenance["profile_counts"],
        "inventory_sha256": provenance["inventory_sha256"],
    }


def recover_poles_transaction(
    project_path: Path,
) -> dict | None:

    project = _project_identity(
        project_path
    )

    with _locked(project):

        return _recover_locked(
            project
        )


def publish_approved_poles(
    project_path: Path,
    approved: ApprovedPolesInventory,
) -> dict:

    if not isinstance(
        approved,
        ApprovedPolesInventory,
    ):
        raise PolesPublicationError(
            "Explicitly approved inventory required."
        )

    project = _project_identity(
        project_path
    )

    if project != approved.project_path:
        raise PolesPublicationError(
            "Approval belongs to another project."
        )

    with _locked(project):

        journal = project / TRANSACTION

        if journal.exists() or journal.is_symlink():
            raise PolesPublicationError(
                "Recover the pending pole transaction first."
            )

        _check_project(project)

        assert_poles_publication_available(
            project
        )

        preview = verify_poles_preview(
            project,
            approved.preview,
        )

        staging = Path(
            tempfile.mkdtemp(
                prefix=".poles_staging_",
                dir=project,
            )
        )

        try:

            _write(
                staging / "poles.csv",
                preview.csv_content,
            )

            _write(
                staging / "poles_inventory.json",
                _json_bytes(
                    _provenance(preview)
                ),
            )

            manifest = {
                "schema_version": SCHEMA_VERSION,
                "project_path": str(project),
                "files": {
                    name: _digest(staging / name)
                    for name in FILES
                },
            }

            _write(
                staging / "manifest.json",
                _json_bytes(manifest),
            )

            _sync_directory(staging)

            _validate_staged(
                project,
                staging,
                manifest,
            )

            # Revalidate the approval before committing
            # the persistent transaction.
            verify_poles_preview(
                project,
                preview,
            )

            if journal.exists() or journal.is_symlink():
                raise PolesPublicationError(
                    "Pole transaction already exists."
                )

            os.rename(
                staging,
                journal,
            )

            _sync_directory(project)

            result = _recover_locked(
                project
            )

            if result is None:
                raise PolesPublicationError(
                    "Pole publication did not complete."
                )

            return result

        finally:

            if staging.exists():
                shutil.rmtree(staging)
