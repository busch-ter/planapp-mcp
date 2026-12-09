"""Explicit approval of deterministic inventory proposals.

Approval is bound to the project, specification and generated
inventory. This module does not publish files or invoke an LLM.
"""

from __future__ import annotations

import json
import unicodedata

from dataclasses import dataclass
from pathlib import Path

from .nodes_inventory_generator import (
    InventoryPreview,
    generate_inventory,
)


class InventoryApprovalError(ValueError):
    """Missing, invalid or stale inventory approval."""


APPROVAL_COMMANDS = {
    "pt": "Confirmo o inventário gerado",
    "en": "I confirm the generated inventory",
    "es": "Confirmo el inventario generado",
}


def _normalize(message: str) -> str:
    normalized = unicodedata.normalize(
        "NFKD",
        message,
    )

    normalized = "".join(
        char
        for char in normalized
        if not unicodedata.combining(char)
    )

    normalized = normalized.casefold().strip()

    normalized = normalized.removesuffix(".")

    return " ".join(normalized.split())


def is_explicit_inventory_confirmation(
    message: str,
) -> bool:
    """Recognize only complete explicit approval commands."""

    if not isinstance(message, str):
        return False

    if any(
        char in message
        for char in (
            "?",
            "¿",
            '"',
            "'",
            "“",
            "”",
            "‘",
            "’",
            "«",
            "»",
            "`",
        )
    ):
        return False

    return _normalize(message) in {
        _normalize(command)
        for command in APPROVAL_COMMANDS.values()
    }


@dataclass(frozen=True)
class PendingInventory:
    """Immutable proposal awaiting explicit user approval."""

    project_path: Path
    preview: InventoryPreview


@dataclass(frozen=True)
class ApprovedInventory:
    """Inventory validated against an explicit approval."""

    project_path: Path
    preview: InventoryPreview


def _project_identity(project_path: Path) -> Path:
    path = Path(project_path)

    if path.is_symlink():
        raise InventoryApprovalError(
            "Project directory cannot be a symbolic link"
        )

    path = path.resolve(strict=True)

    if not path.is_dir():
        raise InventoryApprovalError(
            "Invalid project directory"
        )

    return path


def assert_publication_available(
    project_path: Path,
) -> None:
    """Reject existing outputs and unsafe source directories."""

    project = _project_identity(project_path)

    data_path = project / "data"

    if data_path.is_symlink():
        raise InventoryApprovalError(
            "Unsafe data directory"
        )

    if data_path.exists() and not data_path.is_dir():
        raise InventoryApprovalError(
            "Invalid data directory"
        )

    protected = (
        project / "nodes.csv",
        project / "nodes_config.toml",
        project / "nodes_inventory.json",
        project / "scenario.toml",
        data_path / "nodes_config.toml",
    )

    for path in protected:
        if path.exists() or path.is_symlink():
            raise InventoryApprovalError(
                f"Existing output protected: {path.name}"
            )


def prepare_inventory_proposal(
    project_path: Path,
    specification: dict,
) -> PendingInventory:
    """Generate a proposal without modifying project files."""

    project = _project_identity(project_path)

    assert_publication_available(project)

    preview = generate_inventory(specification)

    return PendingInventory(
        project_path=project,
        preview=preview,
    )


def verify_inventory_preview(
    preview: InventoryPreview,
) -> InventoryPreview:
    """Regenerate and verify the entire immutable preview."""

    if not isinstance(preview, InventoryPreview):
        raise InventoryApprovalError(
            "Invalid inventory preview"
        )

    specification = json.loads(
        preview.specification_json
    )

    regenerated = generate_inventory(specification)

    if regenerated != preview:
        raise InventoryApprovalError(
            "Inventory preview changed after generation"
        )

    return regenerated


def approve_inventory(
    project_path: Path,
    proposal: PendingInventory | None,
    user_message: str,
) -> ApprovedInventory:
    """Validate explicit approval against a pending proposal."""

    if not is_explicit_inventory_confirmation(
        user_message
    ):
        raise InventoryApprovalError(
            "Explicit inventory confirmation required"
        )

    if not isinstance(proposal, PendingInventory):
        raise InventoryApprovalError(
            "No pending inventory proposal"
        )

    project = _project_identity(project_path)

    if project != proposal.project_path:
        raise InventoryApprovalError(
            "Inventory belongs to a different project"
        )

    assert_publication_available(project)

    preview = verify_inventory_preview(
        proposal.preview
    )

    return ApprovedInventory(
        project_path=project,
        preview=preview,
    )
