import json
import re
import tomllib
import uuid
from pathlib import Path
from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from cisei_scenario_sdk.mesh_config import validate_mesh_config
from cisei_scenario_sdk.poles_compiler import PolesCompiler
from cisei_scenario_sdk.scenario_validation import validate_with_planning_sdk


def validate_profiles(state, scenario_data=None, *, translator=None):
    from ..i18n import Translator
    t = translator if translator is not None else Translator()

    rows = state.compiler.read_csv(state.nodes_path)
    if scenario_data is None:
        scenario_data = state.conversation_session.builder.spec
    if not isinstance(scenario_data, dict):
        raise ValueError(t("validation.invalid_spec"))
    instances = scenario_data.get("instances", {})
    expected = {"source": "nodes.csv", "format": "csv", "profile_column": "device_profile"}
    if not isinstance(instances, dict) or any(instances.get(k) != v for k, v in expected.items()):
        raise ValueError(t("validation.invalid_instances"))
    profiles = sorted({str(row.get("device_profile", "")).strip() for row in rows if str(row.get("device_profile", "")).strip()})
    devices = scenario_data.get("devices", {})
    if not isinstance(devices, dict):
        raise ValueError(t("validation.invalid_devices"))
    missing = [p for p in profiles if p not in devices]
    return {"rows": len(rows), "profiles_csv": profiles, "devices_defined": sorted(devices),
            "profiles_without_device_definition": missing,
            "warning": t("validation.profile_warning") if missing else None}


def validate_mesh_sdk_local(state, scenario_path):
    """Valida os artefatos mesh sem chamadas ao Planning Service."""

    errors = []
    summary = {}
    cleanup_ok = True

    try:
        from cisei_planning_sdk.local_io import (
            load_scenario_bundle,
            load_poles_bundle,
        )

        root = Path(state.project_root).resolve()
        scenario_path = Path(scenario_path)

        if (
            scenario_path.is_symlink()
            or not scenario_path.is_file()
            or scenario_path.resolve().parent != root
        ):
            raise ValueError(
                "TOML mesh fora do diretorio de validacao."
            )

        spec = tomllib.loads(
            scenario_path.read_text(encoding="utf-8")
        )

        if "mesh" not in spec:
            raise ValueError("Configuracao mesh ausente.")

        missing, invalid = validate_mesh_config(spec)

        if missing or invalid:
            raise ValueError(
                "; ".join([*missing, *invalid])
            )

        nodes_path = root / "nodes.csv"
        poles_path = root / "poles.csv"

        if Path(state.nodes_path).resolve() != nodes_path:
            raise ValueError(
                "Inventario de nos fora do staging."
            )

        for artifact in (nodes_path, poles_path):
            if artifact.is_symlink() or not artifact.is_file():
                raise ValueError(
                    f"Inventario invalido: {artifact.name}"
                )

        profiles = validate_profiles(state, spec)

        if profiles["profiles_without_device_definition"]:
            raise ValueError(
                "Perfis de nos sem definicao: "
                + ", ".join(
                    profiles["profiles_without_device_definition"]
                )
            )

        rows = state.compiler.read_csv(nodes_path)

        if not rows:
            raise ValueError("Inventario de nos vazio.")

        poles = PolesCompiler.validate_csv(
            poles_path,
            node_ids={row["site_id"] for row in rows},
            device_profiles=set(spec["devices"]),
        )

        required_techs = set()

        for profile in {row["device_profile"] for row in rows}:
            device = spec["devices"][profile]

            for interface_id in device["interfaces"]:
                interface = spec["interfaces"][interface_id]
                required_techs.add(interface["tech"])

        missing_metrics = sorted(
            required_techs.difference(spec["metrics"])
        )

        if missing_metrics:
            raise ValueError(
                "Metricas obrigatorias ausentes: "
                + ", ".join(
                    f"metrics.{tech}"
                    for tech in missing_metrics
                )
            )

        bundle = load_scenario_bundle(scenario_path)

        if not isinstance(bundle, dict):
            raise ValueError(
                "load_scenario_bundle retornou objeto invalido."
            )

        sdk_poles = load_poles_bundle(scenario_path)

        if not isinstance(sdk_poles, list) or not sdk_poles:
            raise ValueError(
                "load_poles_bundle retornou inventario invalido."
            )

        expected_ids = {pole["pole_id"] for pole in poles}
        loaded_ids = {pole["pole_id"] for pole in sdk_poles}

        if (
            len(sdk_poles) != len(poles)
            or loaded_ids != expected_ids
        ):
            raise ValueError(
                "Inventario carregado pelo SDK diverge "
                "do inventario validado."
            )

        summary = {
            "planner": "mesh",
            "nodes": len(rows),
            "poles": len(poles),
            "technologies": sorted(required_techs),
            "validation_mode": "local",
        }

    except Exception as exc:
        errors.append(
            f"{type(exc).__name__}: {exc}"
        )

    return {
        "sdk_ok": not errors,
        "validation_errors": errors,
        "summary": summary,
        "validation_id": None,
        "cleanup_ok": cleanup_ok,
        "cleanup_error": None,
        "validation_mode": "local",
        "remote_validation": False,
    }


def validate_sdk_text(state, toml_text, *, base_url, workspace, translator=None):
    from ..i18n import Translator
    t = translator if translator is not None else Translator()

    temp = state.project_root / f".sdk_validation_{uuid.uuid4().hex}.toml"
    try:
        temp.write_text(toml_text, encoding="utf-8")

        spec = tomllib.loads(toml_text)

        if "mesh" in spec:
            return validate_mesh_sdk_local(state, temp)

        result = validate_with_planning_sdk(
            project_path=state.project_root, scenario_path=temp,
            base_url=base_url, workspace=str(workspace), planner="cell", timeout=120.0)
        if not result["cleanup_ok"]:
            result["sdk_ok"] = False
            result.setdefault("validation_errors", []).append(
                t("validation.cleanup_failed") + str(result.get("cleanup_error")))
        return result
    finally:
        temp.unlink(missing_ok=True)


def validate_existing(name, projects_root, *, base_url, workspace, translator=None):
    from ..i18n import Translator
    t = translator if translator is not None else Translator()

    from cisei_planning_sdk.project import PlanningProject
    from cisei_planning_sdk.client import PlanningClient
    import inspect
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) or ".." in name:
        raise ValueError(t("validation.invalid_project_name"))
    project = (Path(projects_root) / name).resolve()
    if project.parent != Path(projects_root).resolve() or not project.is_dir():
        raise FileNotFoundError(project)
    nodes, toml = project / "nodes.csv", project / "scenario.toml"
    if not nodes.is_file() or not toml.is_file():
        raise FileNotFoundError(t("validation.missing_files"))
    rows = NodesCompiler(project).read_csv(nodes)
    spec = tomllib.loads(toml.read_text(encoding="utf-8"))
    instances = spec.get("instances", {})
    expected = {"source": "nodes.csv", "format": "csv", "profile_column": "device_profile"}
    if not isinstance(instances, dict) or any(instances.get(k) != v for k, v in expected.items()):
        raise ValueError(t("validation.incompatible_instances"))
    profiles = sorted({str(r.get("device_profile", "")).strip() for r in rows})
    missing = [p for p in profiles if not p or p not in spec.get("devices", {})]
    if missing:
        raise ValueError(t("validation.undefined_devices") + ", ".join(missing))
    client = PlanningClient(base_url=base_url, workspace=str(workspace), auto_register=True, timeout=120.0)
    signature = inspect.signature(PlanningProject).parameters
    if "path" in signature:
        client.project = PlanningProject(path=project)
    elif "root" in signature:
        client.project = PlanningProject(root=project)
    else:
        raise RuntimeError(t("validation.unknown_signature"))
    validation_id = f"validation_{name}_{uuid.uuid4().hex}"
    session = client.define_scenario(name=validation_id, scenario=toml, planner="cell")
    errors = list(session.validation_errors or [])
    return {"projeto": name, "nodes": len(rows), "perfis": profiles, "toml": str(toml),
            "sdk_ok": bool(session.ok) and not errors, "validation_errors": errors,
            "summary": session.summary, "validation_id": validation_id,
            "observacao": t("validation.remote_id_notice")}
