"""Recoverable publication of a confirmed scenario and its inventory."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import tomllib

from pathlib import Path

from .nodes_transaction import (
    TRANSACTION as NODES_TRANSACTION,
    NodesTransactionError,
    _digest,
    _locked,
    _sync_directory,
    _sync_file,
)

from .nodes_coordinates import resolve_coordinates


TRANSACTION = ".scenario_transaction"

FILES = (
    "nodes.csv",
    "scenario.toml",
)

MESH_FILES = (
    "nodes.csv",
    "poles.csv",
    "scenario.toml",
)


class ScenarioTransactionError(RuntimeError):
    """Scenario publication or recovery cannot safely proceed."""


def _present(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _identity(path: Path):
    if not _present(path):
        return None

    return _digest(path)


def _valid_digest(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[0-9a-f]{64}", value)
        is not None
    )


def _unique_keys(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest key")

        result[key] = value

    return result


def _require_project(project: Path):
    if project.is_symlink() or not project.is_dir():
        raise ScenarioTransactionError(
            "Invalid project directory"
        )

    if _present(project / ".poles_transaction"):
        raise ScenarioTransactionError(
            "Pending pole transaction requires recovery."
        )

    if _present(project / NODES_TRANSACTION):
        raise ScenarioTransactionError(
            "Pending inventory mapping transaction"
        )


def _transaction_files(version):
    if type(version) is not int:
        raise ScenarioTransactionError(
            "Invalid transaction version"
        )

    if version == 1:
        return FILES

    if version == 2:
        return MESH_FILES

    raise ScenarioTransactionError(
        "Unsupported transaction version"
    )


def _scenario_files(directory: Path):
    path = directory / "scenario.toml"

    if path.is_symlink() or not path.is_file():
        raise ScenarioTransactionError(
            "Invalid scenario file"
        )

    with path.open("rb") as handle:
        parsed = tomllib.load(handle)

    return MESH_FILES if "mesh" in parsed else FILES


def _load_manifest(transaction: Path):
    path = transaction / "manifest.json"

    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid manifest file")

        if path.stat().st_size > 1024 * 1024:
            raise ValueError("Manifest exceeds size limit")

        manifest = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_keys,
        )

        if not isinstance(manifest, dict):
            raise ValueError("Invalid manifest")

        if set(manifest) != {
            "version",
            "approved",
            "before",
            "after",
        }:
            raise ValueError("Invalid manifest fields")

        if (
            type(manifest["version"]) is not int
            or manifest["version"] not in (1, 2)
            or manifest["approved"] is not True
        ):
            raise ValueError("Invalid approval or version")

        before = manifest["before"]
        after = manifest["after"]

        files = _transaction_files(
            manifest["version"]
        )

        for section in (before, after):
            if (
                not isinstance(section, dict)
                or set(section) != set(files)
            ):
                raise ValueError("Invalid file identities")

        if not _valid_digest(before["nodes.csv"]):
            raise ValueError("Invalid original inventory")

        if (
            before["scenario.toml"] is not None
            and not _valid_digest(
                before["scenario.toml"]
            )
        ):
            raise ValueError("Invalid original scenario")

        if "poles.csv" in files:
            original_poles = before["poles.csv"]

            if original_poles is not None:
                if not _valid_digest(original_poles):
                    raise ValueError(
                        "Invalid original poles inventory"
                    )

                if original_poles != after["poles.csv"]:
                    raise ValueError(
                        "Existing poles inventory protected"
                    )

        if not all(
            _valid_digest(value)
            for value in after.values()
        ):
            raise ValueError("Invalid staged identities")

        return manifest

    except (
        OSError,
        ValueError,
        TypeError,
        UnicodeError,
        RecursionError,
    ) as exc:
        raise ScenarioTransactionError(
            "Invalid scenario transaction manifest. "
            "Recovery data preserved."
        ) from exc


def _validate_pair(directory: Path):
    from .nodes_compiler import NodesCompiler

    scenario = directory / "scenario.toml"
    inventory = directory / "nodes.csv"

    for path in (scenario, inventory):
        if path.is_symlink() or not path.is_file():
            raise ScenarioTransactionError(
                f"Invalid staged file: {path.name}"
            )

    with scenario.open("rb") as handle:
        parsed = tomllib.load(handle)

    instances = parsed.get("instances", {})

    expected = {
        "source": "nodes.csv",
        "format": "csv",
        "profile_column": "device_profile",
    }

    if not isinstance(instances, dict) or any(
        instances.get(key) != value
        for key, value in expected.items()
    ):
        raise ScenarioTransactionError(
            "Invalid canonical inventory reference"
        )

    working_crs = parsed.get(
        "scenario", {}
    ).get("working_crs")

    rows = NodesCompiler(directory).read_csv(
        inventory
    )

    if not rows:
        raise ScenarioTransactionError(
            "Empty inventory"
        )

    resolved = resolve_coordinates(
        rows,
        working_crs,
    )

    if resolved != rows:
        raise ScenarioTransactionError(
            "Inventory contains unresolved coordinates"
        )

    devices = parsed.get("devices", {})

    if not isinstance(devices, dict):
        raise ScenarioTransactionError(
            "Invalid device definitions"
        )

    missing = {
        row["device_profile"]
        for row in rows
        if row["device_profile"] not in devices
    }

    if missing:
        raise ScenarioTransactionError(
            "Undefined device profiles: "
            + ", ".join(sorted(missing))
        )

    if "mesh" in parsed:
        from .mesh_config import validate_mesh_config
        from .poles_compiler import PolesCompiler

        mesh_missing, mesh_errors = validate_mesh_config(
            parsed
        )

        if mesh_missing or mesh_errors:
            raise ScenarioTransactionError(
                "Invalid mesh configuration: "
                + "; ".join(
                    [*mesh_missing, *mesh_errors]
                )
            )

        PolesCompiler.validate_csv(
            directory / "poles.csv",
            node_ids={
                row["site_id"]
                for row in rows
            },
            device_profiles=set(devices),
        )

    return len(rows)


def _check_destinations(
    project: Path,
    manifest: dict,
):
    for name in _transaction_files(
        manifest["version"]
    ):
        current = _identity(project / name)

        before = manifest["before"][name]
        after = manifest["after"][name]

        if current not in (before, after):
            raise ScenarioTransactionError(
                f"Destination changed externally: {name}"
            )


def _publish(
    source: Path,
    destination: Path,
    before,
    after: str,
):
    if _digest(source) != after:
        raise ScenarioTransactionError(
            "Staged file changed"
        )

    current = _identity(destination)

    if current == after:
        _sync_directory(destination.parent)
        return

    if current != before:
        raise ScenarioTransactionError(
            f"Unexpected destination: {destination.name}"
        )

    fd, name = tempfile.mkstemp(
        prefix=f".{destination.name}.scenario_publish.",
        suffix=".tmp",
        dir=destination.parent,
    )

    temporary = Path(name)

    try:
        with os.fdopen(fd, "wb") as output:
            with source.open("rb") as input_stream:
                shutil.copyfileobj(
                    input_stream,
                    output,
                    length=1024 * 1024,
                )

            os.fchmod(
                output.fileno(),
                source.stat().st_mode & 0o777,
            )

            output.flush()
            os.fsync(output.fileno())

        if _digest(temporary) != after:
            raise ScenarioTransactionError(
                "Publication copy changed"
            )

        if _identity(destination) != before:
            raise ScenarioTransactionError(
                "Destination changed during publication"
            )

        if before is None:
            os.link(temporary, destination)
        else:
            os.replace(temporary, destination)

        _sync_directory(destination.parent)

        if _digest(destination) != after:
            raise ScenarioTransactionError(
                "Published file changed"
            )

    finally:
        temporary.unlink(missing_ok=True)


def recover_locked(project_path) -> bool:
    """Recover while the caller holds the shared project lock."""

    project = Path(project_path)

    _require_project(project)

    transaction = project / TRANSACTION

    if not _present(transaction):
        return False

    if (
        transaction.is_symlink()
        or not transaction.is_dir()
    ):
        raise ScenarioTransactionError(
            "Invalid scenario transaction directory"
        )

    manifest = _load_manifest(transaction)

    files = _transaction_files(
        manifest["version"]
    )

    if _scenario_files(transaction) != files:
        raise ScenarioTransactionError(
            "Manifest and scenario file set mismatch"
        )

    for name in files:
        if _digest(
            transaction / name
        ) != manifest["after"][name]:
            raise ScenarioTransactionError(
                f"Corrupted staged file: {name}"
            )

    _validate_pair(transaction)

    # Check both destinations before publishing either.
    _check_destinations(project, manifest)

    for name in files:
        _publish(
            transaction / name,
            project / name,
            manifest["before"][name],
            manifest["after"][name],
        )

    for name in files:
        if _digest(
            project / name
        ) != manifest["after"][name]:
            raise ScenarioTransactionError(
                f"Incomplete publication: {name}"
            )

    _validate_pair(project)

    # Retire the journal atomically before cleanup.
    retired = Path(
        tempfile.mkdtemp(
            prefix=".scenario_completed.",
            dir=project,
        )
    )

    retired.rmdir()

    os.rename(transaction, retired)

    _sync_directory(project)

    shutil.rmtree(retired)

    _sync_directory(project)

    return True


def recover_scenario_transaction(project_path) -> bool:
    """Acquire the shared lock and recover a pending transaction."""

    project = Path(project_path)

    _require_project(project)

    with _locked(project):
        return recover_locked(project)


def commit_locked(
    project_path,
    staging_path,
    *,
    expected_before: dict,
    expected_after: dict,
    overwrite: bool,
):
    """Publish an approved and validated staged pair.

    The caller must hold the shared project lock.
    The caller must have completed local and SDK validation.
    """

    project = Path(project_path)
    staging = Path(staging_path)

    _require_project(project)

    transaction = project / TRANSACTION

    if _present(transaction):
        raise ScenarioTransactionError(
            "Pending scenario transaction"
        )

    if (
        staging.is_symlink()
        or not staging.is_dir()
        or staging.parent.resolve() != project.resolve()
        or not staging.name.startswith(".scenario_staging.")
    ):
        raise ScenarioTransactionError(
            "Invalid scenario staging directory"
        )

    files = _scenario_files(staging)

    version = 2 if files == MESH_FILES else 1

    if set(expected_before) != set(files):
        raise ScenarioTransactionError(
            "Invalid original file identities"
        )

    if set(expected_after) != set(files):
        raise ScenarioTransactionError(
            "Invalid validated file identities"
        )

    if not _valid_digest(
        expected_before["nodes.csv"]
    ):
        raise ScenarioTransactionError(
            "Original inventory identity required"
        )

    if "poles.csv" in files:
        original_poles = expected_before["poles.csv"]

        if original_poles is not None:
            if not _valid_digest(original_poles):
                raise ScenarioTransactionError(
                    "Invalid original poles identity"
                )

            if original_poles != expected_after["poles.csv"]:
                raise ScenarioTransactionError(
                    "Existing poles inventory protected"
                )

    original_scenario = expected_before["scenario.toml"]

    if (
        original_scenario is not None
        and not _valid_digest(original_scenario)
    ):
        raise ScenarioTransactionError(
            "Invalid original scenario identity"
        )

    if original_scenario is not None and not overwrite:
        raise FileExistsError(
            project / "scenario.toml"
        )

    for name in files:
        if _identity(
            project / name
        ) != expected_before[name]:
            raise ScenarioTransactionError(
                f"Original file changed: {name}"
            )

        if not _valid_digest(expected_after[name]):
            raise ScenarioTransactionError(
                f"Invalid staged identity: {name}"
            )

        if _digest(
            staging / name
        ) != expected_after[name]:
            raise ScenarioTransactionError(
                f"Validated file changed: {name}"
            )

    _validate_pair(staging)

    manifest = {
        "version": version,
        "approved": True,
        "before": dict(expected_before),
        "after": dict(expected_after),
    }

    manifest_path = staging / "manifest.json"

    with manifest_path.open(
        "x",
        encoding="utf-8",
    ) as handle:
        json.dump(
            manifest,
            handle,
            ensure_ascii=False,
            sort_keys=True,
        )

        handle.flush()
        os.fsync(handle.fileno())

    for name in files:
        _sync_file(staging / name)

    _sync_directory(staging)

    # Check identities again before registering the journal.
    for name in files:
        if _identity(
            project / name
        ) != expected_before[name]:
            raise ScenarioTransactionError(
                f"Original file changed: {name}"
            )

        if _digest(
            staging / name
        ) != expected_after[name]:
            raise ScenarioTransactionError(
                f"Staged file changed: {name}"
            )

    os.rename(staging, transaction)

    _sync_directory(project)

    # After registration, recovery data must survive failures.
    recover_locked(project)

    return manifest
