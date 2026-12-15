import json
import os
import tomllib
import uuid
import shutil
import tempfile

from pathlib import Path
from types import SimpleNamespace

from ..nodes_compiler import NodesCompiler

from ..nodes_transaction import (
    TRANSACTION as NODES_TRANSACTION,
    _digest,
    _locked,
)

from ..scenario_transaction import (
    TRANSACTION as SCENARIO_TRANSACTION,
    commit_locked,
)

from .agent import chat, conversation_state
from .validation import validate_profiles, validate_sdk_text
from .offline_validation import validate_project
from ..nodes_coordinates import (
    resolve_coordinates,
    persist_coordinates,
)
from .provenance import (
    inventory_digest,
    register_coordinate_resolution,
)


def _coordinate_preview(state, parsed):
    """Resolve coordenadas em memoria, sem modificar nodes.csv."""

    working_crs = parsed.get("scenario", {}).get("working_crs")

    rows = state.compiler.read_csv(state.nodes_path)

    resolved = resolve_coordinates(rows, working_crs)

    changed = sum(
        before["x"] != after["x"]
        or before["y"] != after["y"]
        for before, after in zip(rows, resolved)
    )

    return {
        "working_crs": working_crs,
        "rows_checked": len(rows),
        "rows_already_resolved": len(rows) - changed,
        "rows_to_resolve": changed,
        "coordinates_resolvable": True,
        "coordinates_persisted": changed == 0,
    }


def _validate_local_text(state, text, *, translator=None):
    """Valida TOML em memoria e inventario, sem acessar o SDK."""
    from ..i18n import Translator
    t = translator if translator is not None else Translator()


    if not isinstance(text, str) or not text.strip():
        raise RuntimeError(t("workflow.no_toml"))

    parsed = tomllib.loads(text)

    diagnostic = validate_profiles(state, parsed, translator=t)

    report = validate_project(
        state.project_root,
        toml_text=text,
    )

    if (
        report.get("level1_ok") is True
        and not diagnostic["profiles_without_device_definition"]
    ):
        report = dict(report)

        try:
            report["coordinate_validation"] = _coordinate_preview(
                state, parsed
            )

        except (ValueError, TypeError, RuntimeError) as exc:
            report["level1_ok"] = False
            report["errors"] = [
                *(report.get("errors") or []),
                t("workflow.coordinate_validation") + str(exc),
            ]
            report["coordinate_validation"] = {
                "coordinates_resolvable": False,
                "coordinates_persisted": False,
            }

    return diagnostic, report


def _require_local_approval(diagnostic, report, *, translator=None):
    """Bloqueia operações quando a validação local falhar."""
    from ..i18n import Translator
    t = translator if translator is not None else Translator()


    missing = diagnostic["profiles_without_device_definition"]

    if missing:
        raise ValueError(
            t("workflow.undefined_profiles") + ", ".join(missing)
        )

    if report.get("level1_ok") is not True:
        raise ValueError(
            t("workflow.local_rejected")
            + "; ".join(map(str, report.get("errors", [])))
        )


def confirm(state, *, translator=None):
    from ..i18n import Translator
    t = translator if translator is not None else Translator()

    status = conversation_state(state)

    if status.get("nodes_ready") is not True:
        raise RuntimeError(t("workflow.nodes_pending"))

    if status.get("valid") is not True:
        raise RuntimeError(t("workflow.invalid_scenario"))

    if status.get("complete") is not True:
        raise RuntimeError(t("workflow.incomplete_scenario"))
    report = validate_current(state, translator=t)

    if not report["validation_ok"]:
        details = (
            list(report.get("errors", []))
            + list(report.get("missing", []))
        )

        raise ValueError(
            t("workflow.confirmation_blocked")
            + "; ".join(map(str, details))
        )

    # O clique explicito do usuario autoriza a confirmacao.
    # Nao delegar esta operacao ao LLM.
    state.conversation_session.confirm()

    status = conversation_state(state)

    if not all(
        status.get(key) is True
        for key in (
            "valid",
            "complete",
            "confirmed",
            "nodes_ready",
        )
    ):
        raise RuntimeError(
            t("workflow.confirmation_failed")
        )

    return {
        "action": "confirm",
        "confirmation_succeeded": True,
        "assistant_message": (
            t("workflow.confirmed")
        ),
    }


def generate(state, *, overwrite=False, base_url, workspace, translator=None):
    """Publish a confirmed scenario through a recoverable transaction."""
    from ..i18n import Translator
    t = translator if translator is not None else Translator()


    root = state.nodes_path.parent

    if root.is_symlink() or not root.is_dir():
        raise ValueError(t("workflow.invalid_directory"))

    if (
        state.project_root.resolve() != root.resolve()
        or state.nodes_path != root / "nodes.csv"
        or state.scenario_path != root / "scenario.toml"
    ):
        raise ValueError(t("workflow.inconsistent_paths"))

    with _locked(root):

        pending = root / ".poles_transaction"
        if pending.exists() or pending.is_symlink():
            raise RuntimeError(
                t("workflow.pending_inventory_transaction")
            )

        pending = root / NODES_TRANSACTION

        if pending.exists() or pending.is_symlink():
            raise RuntimeError(
                t("workflow.pending_inventory_transaction")
            )

        pending = root / SCENARIO_TRANSACTION

        if pending.exists() or pending.is_symlink():
            raise RuntimeError(
                t("workflow.pending_scenario_transaction")
            )

        return _generate_locked(
            state,
            overwrite=overwrite,
            base_url=base_url,
            workspace=workspace,
         translator=t)


def _generate_locked(
    state, *, overwrite=False, base_url, workspace
, translator=None):
    from ..i18n import Translator
    t = translator if translator is not None else Translator()

    status = conversation_state(state)

    if status.get("nodes_ready") is not True:
        raise RuntimeError(t("workflow.inventory_pending"))

    if status.get("phase") != "SCENARIO":
        raise RuntimeError(t("workflow.scenario_required"))

    for key in ("valid", "complete", "confirmed"):
        if status.get(key) is not True:
            raise RuntimeError(
                t("workflow.generation_blocked", key=key)
            )

    root = state.nodes_path.parent

    if state.scenario_path.is_symlink():
        raise ValueError(t("workflow.protected_symlink"))

    if state.scenario_path.exists() and not overwrite:
        raise FileExistsError(state.scenario_path)

    mesh_session = None
    mesh_approval = None

    # Identifica a modalidade pelo TOML, preservando
    # o contrato de geracao dos cenarios convencionais.
    text = state.agent.scenario.generate_toml()
    parsed = tomllib.loads(text)

    if "mesh" in parsed:
        mesh_session = state.conversation_session

        # O TOML preliminar nao autoriza a publicacao.
        # Para mesh, a geracao protegida e obrigatoria.
        text = state.conversation_session.generate_toml()

        mesh_session._assert_mesh_confirmation(text)

        mesh_approval = dict(
            mesh_session._mesh_confirmation
        )

        parsed = tomllib.loads(text)

        if "mesh" not in parsed:
            raise RuntimeError(
                "Configuracao mesh alterada durante a geracao."
            )

    working_crs = parsed.get(
        "scenario", {}
    ).get("working_crs")

    if parsed.get("instances", {}).get("source") != "nodes.csv":
        raise ValueError(
            t("workflow.canonical_source_required")
        )

    before_digest = inventory_digest(state.nodes_path)

    if before_digest is None:
        raise ValueError(t("workflow.invalid_inventory"))

    expected_before = {
        "nodes.csv": before_digest,
        "scenario.toml": (
            _digest(state.scenario_path)
            if state.scenario_path.exists()
            else None
        ),
    }

    if mesh_approval is not None:
        if before_digest != mesh_approval["nodes.csv"]:
            raise RuntimeError(
                "nodes.csv diferente do inventario confirmado."
            )

        poles_path = root / "poles.csv"

        if _digest(poles_path) != mesh_approval["poles.csv"]:
            raise RuntimeError(
                "poles.csv diferente do inventario confirmado."
            )

        expected_before["poles.csv"] = (
            mesh_approval["poles.csv"]
        )

    # Validate the current project without modifying it.
    state.compiler.read_csv(state.nodes_path)

    diagnostic, report = _validate_local_text(
        state,
        text,
     translator=t)

    print(t("workflow.local_validation"))
    print(json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
    ))

    _require_local_approval(diagnostic, report, translator=t)

    if inventory_digest(state.nodes_path) != before_digest:
        raise RuntimeError(
            t("workflow.inventory_changed_validation")
        )

    staging = Path(
        tempfile.mkdtemp(
            prefix=".scenario_staging.",
            dir=root,
        )
    )

    try:
        staged_nodes = staging / "nodes.csv"
        staged_scenario = staging / "scenario.toml"

        # Work exclusively on a private copy.
        shutil.copy2(
            state.nodes_path,
            staged_nodes,
        )

        if _digest(staged_nodes) != before_digest:
            raise RuntimeError(
                t("workflow.inventory_changed_copy")
            )

        if mesh_approval is not None:
            staged_poles = staging / "poles.csv"

            shutil.copy2(
                poles_path,
                staged_poles,
            )

            if (
                _digest(staged_poles)
                != mesh_approval["poles.csv"]
            ):
                raise RuntimeError(
                    "poles.csv alterado durante a copia."
                )

        resolution = persist_coordinates(
            staged_nodes,
            working_crs,
            expected_sha256=before_digest,
        )

        with staged_scenario.open(
            "x",
            encoding="utf-8",
        ) as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())

        if expected_before["scenario.toml"] is not None:
            os.chmod(
                staged_scenario,
                state.scenario_path.stat().st_mode & 0o777,
            )

        staged_state = SimpleNamespace(
            project_root=staging,
            nodes_path=staged_nodes,
            scenario_path=staged_scenario,
            compiler=NodesCompiler(staging),
        )

        rows = staged_state.compiler.read_csv(
            staged_nodes
        )

        if len(rows) != resolution["rows_checked"]:
            raise RuntimeError(
                t("workflow.record_count_changed")
            )

        if resolve_coordinates(rows, working_crs) != rows:
            raise RuntimeError(
                t("workflow.unresolved_inventory")
            )

        expected_after = {
            "nodes.csv": _digest(staged_nodes),
            "scenario.toml": _digest(staged_scenario),
        }

        if mesh_approval is not None:
            expected_after["poles.csv"] = _digest(
                staged_poles
            )

            if (
                expected_after["poles.csv"]
                != mesh_approval["poles.csv"]
            ):
                raise RuntimeError(
                    "Inventario de postes preparado diverge "
                    "do inventario confirmado."
                )

            if (
                expected_after["scenario.toml"]
                != mesh_approval["scenario.toml"]
            ):
                raise RuntimeError(
                    "TOML preparado diverge "
                    "da especificacao confirmada."
                )

        if (
            expected_after["nodes.csv"]
            != resolution["after_sha256"]
        ):
            raise RuntimeError(
                t("workflow.staged_hash_mismatch")
            )

        # Validate the exact staged inventory locally.
        diagnostic, report = _validate_local_text(
            staged_state,
            text,
         translator=t)

        print(t("workflow.resolved_validation"))
        print(json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ))

        _require_local_approval(
            diagnostic,
            report,
         translator=t)

        # Validate the resolved inventory through the SDK.
        sdk = validate_sdk_text(
            staged_state,
            text,
            base_url=base_url,
            workspace=workspace,
         translator=t)

        print(t("workflow.sdk_validation"))
        print(json.dumps(
            sdk,
            indent=2,
            ensure_ascii=False,
            default=str,
        ))

        if not sdk["sdk_ok"]:
            raise ValueError(
                t("workflow.sdk_rejected")
                + "; ".join(
                    map(
                        str,
                        sdk.get("validation_errors", []),
                    )
                )
            )

        if mesh_approval is not None:
            mesh_session._assert_mesh_confirmation(text)

            if (
                mesh_session._mesh_confirmation
                != mesh_approval
            ):
                raise RuntimeError(
                    "Confirmacao mesh alterada "
                    "durante a preparacao."
                )

        # Register and publish the validated artifacts.
        commit_locked(
            root,
            staging,
            expected_before=expected_before,
            expected_after=expected_after,
            overwrite=overwrite,
        )

        if (
            inventory_digest(state.nodes_path)
            != resolution["after_sha256"]
        ):
            raise RuntimeError(
                t("workflow.published_inventory_mismatch")
            )

        if mesh_approval is not None:
            mesh_session._accept_mesh_publication(
                approval=mesh_approval,
                published=expected_after,
            )

        register_coordinate_resolution(
            state,
            resolution,
        )

        print(t("workflow.coordinate_resolution"))
        print(json.dumps(
            resolution,
            indent=2,
            ensure_ascii=False,
        ))

    finally:
        # Once registered, staging has been renamed to
        # .scenario_transaction. Never remove that journal.
        if staging.exists():
            shutil.rmtree(staging)

    print(t("workflow.toml_saved"), state.scenario_path)

    return text


def validate_current(state, *, translator=None):
    """Valida o cenário em memória, sem confirmar ou gravar TOML."""
    from ..i18n import Translator
    t = translator if translator is not None else Translator()


    status = conversation_state(state)

    if status.get("nodes_ready") is not True:
        raise RuntimeError(
            t("workflow.validate_nodes_first")
        )

    if status.get("phase") != "SCENARIO":
        raise RuntimeError(
            t("workflow.wrong_phase")
        )

    rows = state.compiler.read_csv(state.nodes_path)

    diagnostic = validate_profiles(state, translator=t)

    missing_profiles = diagnostic[
        "profiles_without_device_definition"
    ]

    errors = list(status.get("errors") or [])
    warnings = list(status.get("warnings") or [])
    missing = list(status.get("missing") or [])

    if missing_profiles:
        errors.append(
            t("workflow.undefined_profiles") + ", ".join(missing_profiles)
        )

    complete = (
        status.get("valid") is True
        and status.get("complete") is True
        and not errors
        and not missing
    )

    level1_report = None

    if complete:
        try:
            # Preview in memory only. Final generation still
            # requires explicit confirmation through the agent.
            text = state.conversation_session.builder.generate_toml(
                require_confirmation=False,
            )

            diagnostic, level1_report = _validate_local_text(
                state,
                text,
             translator=t)

            missing_profiles = diagnostic[
                "profiles_without_device_definition"
            ]

            if missing_profiles:
                errors.append(
                    t("workflow.undefined_profiles")
                    + ", ".join(missing_profiles)
                )

            errors.extend(level1_report.get("errors") or [])
            warnings.extend(level1_report.get("warnings") or [])

        except (ValueError, RuntimeError, TypeError) as exc:
            errors.append(
                f"{type(exc).__name__}: {exc}"
            )

    approved = (
        complete
        and level1_report is not None
        and level1_report.get("level1_ok") is True
        and not missing_profiles
        and not errors
        and not missing
    )

    return {
        "action": "validate_current",
        "validation_ok": approved,
        "valid": status.get("valid") is True,
        "complete": status.get("complete") is True,
        "confirmed": status.get("confirmed") is True,
        "validated_nodes": len(rows),
        "missing": missing,
        "errors": list(dict.fromkeys(errors)),
        "warnings": list(dict.fromkeys(warnings)),
        "profiles_without_device_definition": missing_profiles,
        "level1_ok": (
            level1_report.get("level1_ok")
            if level1_report is not None
            else None
        ),
        "level1_report": level1_report,
        "engine_validation": "not_run",
        "planning_authorized": False,
    }
