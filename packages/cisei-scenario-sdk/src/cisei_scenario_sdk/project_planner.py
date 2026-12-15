"""Persistencia da modalidade de planejamento do projeto.

Metadados internos do Scenario SDK, independentes da
tecnologia de radio e do contrato TOML do Planning SDK.
"""

from __future__ import annotations

import json
import os
import tempfile
import tomllib

from pathlib import Path

from .nodes_transaction import _locked


PLANNERS = frozenset({"cell", "graph", "mesh"})
METADATA_FILE = ".cisei_project.json"
SCHEMA_VERSION = 1


class ProjectPlannerError(ValueError):
    """Modalidade de planejamento invalida ou conflitante."""


def validate_planner(
    planner: str | None,
) -> str | None:

    if planner is None:
        return None

    if not isinstance(planner, str) or planner not in PLANNERS:
        raise ProjectPlannerError(
            f"Modalidade de planejamento invalida: {planner!r}."
        )

    return planner


def _project_root(project_path: str | Path) -> Path:

    root = Path(project_path)

    if root.is_symlink() or not root.is_dir():
        raise ProjectPlannerError(
            f"Diretorio de projeto invalido: {root}"
        )

    return root.resolve()


def _safe_optional_file(path: Path) -> bool:

    if path.is_symlink():
        raise ProjectPlannerError(
            f"Link simbolico nao permitido: {path.name}"
        )

    if not path.exists():
        return False

    if not path.is_file():
        raise ProjectPlannerError(
            f"Arquivo invalido: {path.name}"
        )

    return True


def _reject_duplicate_keys(pairs):

    result = {}

    for key, value in pairs:
        if key in result:
            raise ProjectPlannerError(
                f"Chave duplicada nos metadados: {key}"
            )

        result[key] = value

    return result


def load_project_planner(
    project_path: str | Path,
) -> str | None:

    root = _project_root(project_path)
    path = root / METADATA_FILE

    if not _safe_optional_file(path):
        return None

    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(
                handle,
                object_pairs_hook=_reject_duplicate_keys,
            )

    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProjectPlannerError(
            f"Metadados do projeto invalidos: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ProjectPlannerError(
            "Metadados do projeto devem ser um objeto JSON."
        )

    if set(data) != {"schema_version", "planner"}:
        raise ProjectPlannerError(
            "Estrutura dos metadados do projeto invalida."
        )

    version = data["schema_version"]

    if type(version) is not int or version != SCHEMA_VERSION:
        raise ProjectPlannerError(
            f"Versao de metadados nao suportada: {version!r}"
        )

    planner = validate_planner(data["planner"])

    if planner is None:
        raise ProjectPlannerError(
            "Modalidade persistida nao pode ser nula."
        )

    return planner


def _published_scenario_is_mesh(
    root: Path,
) -> bool | None:

    path = root / "scenario.toml"

    if not _safe_optional_file(path):
        return None

    try:
        with path.open("rb") as handle:
            scenario = tomllib.load(handle)

    except (OSError, ValueError) as exc:
        raise ProjectPlannerError(
            f"scenario.toml invalido: {exc}"
        ) from exc

    if "mesh" not in scenario:
        return False

    if not isinstance(scenario["mesh"], dict):
        raise ProjectPlannerError(
            "Secao mesh invalida no scenario.toml."
        )

    return True


def resolve_project_planner(
    project_path: str | Path,
    *,
    requested: str | None = None,
) -> str | None:

    root = _project_root(project_path)

    requested = validate_planner(requested)
    persisted = load_project_planner(root)
    published_mesh = _published_scenario_is_mesh(root)

    if (
        requested is not None
        and persisted is not None
        and requested != persisted
    ):
        raise ProjectPlannerError(
            "Modalidade solicitada diverge da persistida: "
            f"{requested!r} != {persisted!r}."
        )

    selected = persisted or requested

    if published_mesh is True:

        if selected is not None and selected != "mesh":
            raise ProjectPlannerError(
                "Modalidade diverge da secao mesh publicada."
            )

        return "mesh"

    if published_mesh is False and selected == "mesh":
        raise ProjectPlannerError(
            "Modalidade mesh diverge do scenario.toml "
            "convencional publicado."
        )

    # Um TOML convencional nao distingue necessariamente
    # Cell de Graph. Nao inferir essa modalidade.

    return selected


def _sync_directory(root: Path) -> None:

    fd = os.open(
        root,
        os.O_RDONLY | os.O_DIRECTORY,
    )

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_project_planner(
    project_path: str | Path,
    planner: str,
) -> Path:

    root = _project_root(project_path)

    planner = validate_planner(planner)

    if planner is None:
        raise ProjectPlannerError(
            "Informe explicitamente a modalidade."
        )

    target = root / METADATA_FILE

    with _locked(root):

        for name in (
            ".nodes_transaction",
            ".scenario_transaction",
            ".poles_transaction",
        ):
            pending = root / name

            if pending.exists() or pending.is_symlink():
                raise ProjectPlannerError(
                    f"Transacao pendente: {name}"
                )

        resolved = resolve_project_planner(
            root,
            requested=planner,
        )

        if resolved != planner:
            raise ProjectPlannerError(
                "Modalidade de planejamento divergente."
            )

        existing = load_project_planner(root)

        if existing == planner:
            return target

        payload = {
            "schema_version": SCHEMA_VERSION,
            "planner": planner,
        }

        fd, name = tempfile.mkstemp(
            prefix=".cisei_project_",
            suffix=".tmp",
            dir=root,
        )

        temporary = Path(name)

        try:
            with os.fdopen(
                fd, "w", encoding="utf-8"
            ) as handle:

                json.dump(
                    payload,
                    handle,
                    indent=2,
                    ensure_ascii=False,
                )

                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())

            # Publicacao atomica sem sobrescrita.
            os.link(temporary, target)

            _sync_directory(root)

        finally:
            temporary.unlink(missing_ok=True)

        return target
