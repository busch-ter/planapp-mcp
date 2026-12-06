import json
import os
import tomllib
import uuid
from .agent import chat, conversation_state
from .validation import validate_profiles, validate_sdk_text
from .offline_validation import validate_project


def _validate_local_text(state, text):
    """Valida TOML em memoria e inventario, sem acessar o SDK."""

    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("ScenarioBuilder não retornou TOML.")

    parsed = tomllib.loads(text)

    diagnostic = validate_profiles(state, parsed)

    report = validate_project(
        state.project_root,
        toml_text=text,
    )

    return diagnostic, report


def _require_local_approval(diagnostic, report):
    """Bloqueia operações quando a validação local falhar."""

    missing = diagnostic["profiles_without_device_definition"]

    if missing:
        raise ValueError(
            "Perfis sem definição: " + ", ".join(missing)
        )

    if report.get("level1_ok") is not True:
        raise ValueError(
            "Validação local reprovada: "
            + "; ".join(map(str, report.get("errors", [])))
        )


def confirm(state):
    status = conversation_state(state)

    if status.get("nodes_ready") is not True:
        raise RuntimeError("nodes.csv ainda não está pronto.")

    if status.get("valid") is not True:
        raise RuntimeError("Cenário inválido.")

    if status.get("complete") is not True:
        raise RuntimeError("Cenário incompleto.")
    report = validate_current(state)

    if not report["validation_ok"]:
        details = (
            list(report.get("errors", []))
            + list(report.get("missing", []))
        )

        raise ValueError(
            "Confirmação bloqueada pela validação local: "
            + "; ".join(map(str, details))
        )

    result = chat(state, "Confirmo o cenário.")

    # A resposta do agente nao substitui o estado da sessao.
    status = conversation_state(state)

    if (
        isinstance(result, dict)
        and result.get("action") == "confirm"
        and (
            status.get("valid") is not True
            or status.get("complete") is not True
            or status.get("confirmed") is not True
            or status.get("nodes_ready") is False
        )
    ):
        result = dict(result)
        result["confirmation_succeeded"] = False

    return result


def generate(state, *, overwrite=False, base_url, workspace):
    status = conversation_state(state)

    if status.get("nodes_ready") is not True:
        raise RuntimeError("nodes.csv ainda não está pronto.")

    if status.get("phase") != "SCENARIO":
        raise RuntimeError("O agente ainda não está na fase SCENARIO.")

    for key in ("valid", "complete", "confirmed"):
        if status.get(key) is not True:
            raise RuntimeError(f"Geração bloqueada: {key} não está verdadeiro.")
    if state.scenario_path.exists() and not overwrite:
        raise FileExistsError(f"{state.scenario_path} já existe; habilite substituição explicitamente.")
    text = state.agent.scenario.generate_toml()

    state.compiler.read_csv(state.nodes_path)

    diagnostic, report = _validate_local_text(state, text)

    print("=== VALIDAÇÃO LOCAL ===")
    print(json.dumps(report, indent=2, ensure_ascii=False))

    _require_local_approval(diagnostic, report)
    sdk = validate_sdk_text(state, text, base_url=base_url, workspace=workspace)
    print("=== VALIDAÇÃO DO SDK ===")
    print(json.dumps(sdk, indent=2, ensure_ascii=False, default=str))
    if not sdk["sdk_ok"]:
        raise ValueError("Validação do SDK reprovada: " + "; ".join(map(str, sdk.get("validation_errors", []))))
    # Arquivo temporário exclusivo, sem tocar no original até a validação terminar.
    tmp = state.scenario_path.with_name(f".scenario.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("x", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if not overwrite and state.scenario_path.exists():
            raise FileExistsError(state.scenario_path)
        tmp.replace(state.scenario_path)
    finally:
        tmp.unlink(missing_ok=True)
    print("scenario.toml salvo:", state.scenario_path)
    return text


def validate_current(state):
    """Valida o cenário em memória, sem confirmar ou gravar TOML."""

    status = conversation_state(state)

    if status.get("nodes_ready") is not True:
        raise RuntimeError(
            "Construa e valide nodes.csv antes de validar o cenário."
        )

    if status.get("phase") != "SCENARIO":
        raise RuntimeError(
            "O agente ainda não está na fase SCENARIO."
        )

    rows = state.compiler.read_csv(state.nodes_path)

    diagnostic = validate_profiles(state)

    missing_profiles = diagnostic[
        "profiles_without_device_definition"
    ]

    errors = list(status.get("errors") or [])
    warnings = list(status.get("warnings") or [])
    missing = list(status.get("missing") or [])

    if missing_profiles:
        errors.append(
            "Perfis sem definição: " + ", ".join(missing_profiles)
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
            text = state.agent.scenario.generate_toml(
                require_confirmation=False,
            )

            diagnostic, level1_report = _validate_local_text(
                state,
                text,
            )

            missing_profiles = diagnostic[
                "profiles_without_device_definition"
            ]

            if missing_profiles:
                errors.append(
                    "Perfis sem definição: "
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
