"""Shared protection for planning project access."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from .nodes_transaction import (
    TRANSACTION as NODES_TRANSACTION,
    _locked,
    _digest,
)

from .scenario_transaction import (
    TRANSACTION as SCENARIO_TRANSACTION,
    _validate_pair,
)


class PlanningGuardError(RuntimeError):
    """Project is not ready for planning."""


def require_planning_ready(project_path):
    """Validate canonical files without modifying the project."""

    project = Path(project_path)

    if project.is_symlink() or not project.is_dir():
        raise PlanningGuardError(
            "Diretorio de projeto invalido."
        )

    for name in (
        NODES_TRANSACTION,
        SCENARIO_TRANSACTION,
    ):
        pending = project / name

        if pending.exists() or pending.is_symlink():
            raise PlanningGuardError(
                "Existe uma transacao pendente. "
                "Abra o projeto no ScenarioBuilder "
                "para recuperar a transacao."
            )

    identities = {}

    for name in ("nodes.csv", "scenario.toml"):
        path = project / name

        if path.is_symlink() or not path.is_file():
            raise PlanningGuardError(
                f"Arquivo canonico ausente ou invalido: {name}"
            )

        identities[name] = _digest(path)

    try:
        count = _validate_pair(project)

    except Exception as exc:
        raise PlanningGuardError(
            "Projeto nao autorizado para planejamento. "
            "Valide, confirme e gere o cenario "
            f"no ScenarioBuilder. Detalhe: {exc}"
        ) from exc

    for name, expected in identities.items():
        if _digest(project / name) != expected:
            raise PlanningGuardError(
                f"Arquivo alterado durante a validacao: {name}"
            )

    return {
        "project": str(project),
        "rows_checked": count,
        "coordinates_persisted": True,
        "planning_ready": True,
        "files": identities,
    }


@contextmanager
def planning_access(project_path):
    """Hold the shared project lock during planning access."""

    project = Path(project_path)

    if project.is_symlink() or not project.is_dir():
        raise PlanningGuardError(
            "Diretorio de projeto invalido."
        )

    with _locked(project):
        report = require_planning_ready(project)

        yield report
