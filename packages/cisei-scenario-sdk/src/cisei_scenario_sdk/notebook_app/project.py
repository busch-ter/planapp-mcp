import re
from pathlib import Path
from cisei_scenario_sdk.nodes_compiler import NodesCompiler
from .state import BuilderState
from .provenance import update_preparation_report


def create_state(
    name: str,
    workspace: Path,
    code_root: Path,
    *,
    preferred_technology: str | None = None,
    preferred_planner: str | None = None,
) -> BuilderState:
    name = str(name).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) or ".." in name:
        raise ValueError("Nome de projeto inválido.")
    from cisei_scenario_sdk.project_examples import selected_technologies

    selected_technologies(preferred_technology)

    from ..project_planner import (
        validate_planner,
        resolve_project_planner,
        resolve_project_technology,
        save_project_preferences,
    )

    validate_planner(preferred_planner)

    workspace = Path(workspace)
    project_root = workspace / "projects" / name
    data_root = project_root / "data"
    data_root.mkdir(parents=True, exist_ok=True)

    if (
        preferred_planner is not None
        or preferred_technology is not None
    ):
        save_project_preferences(
            project_root,
            planner=preferred_planner,
            preferred_technology=preferred_technology,
        )

    planner = resolve_project_planner(
        project_root,
        requested=preferred_planner,
    )

    technology = resolve_project_technology(
        project_root,
        requested=preferred_technology,
    )

    return BuilderState(workspace, Path(code_root), name, project_root, data_root,
                        project_root / "nodes.csv", project_root / "scenario.toml",
                        NodesCompiler(project_root),
                        preferred_technology=technology,
                        preferred_planner=planner)


def prepare_nodes(state: BuilderState, *, translator=None) -> bool:
    from ..i18n import Translator

    t = translator if translator is not None else Translator()

    state.nodes_ready = False
    state.preparation_report = None
    if not state.nodes_path.is_file() and not state.compiler.inspect_sources():
        print(t("operation.insufficient_sources"), state.data_root)
        return False
    try:
        state.nodes_path = state.compiler.prepare_output(overwrite_existing=False)
        if state.compiler.last_report is None:
            raise RuntimeError(t("operation.no_compiler_report"))
        update_preparation_report(
            state, state.compiler.last_report
        )
        state.nodes_ready = state.nodes_path.is_file()
        print(t("operation.nodes_preparation"))
        import json
        print(json.dumps(state.preparation_report, indent=2, ensure_ascii=False))
        print(t("operation.file"), state.nodes_path)
        return state.nodes_ready
    except Exception as exc:
        print(t("operation.nodes_not_prepared", error=f"{type(exc).__name__}: {exc}"))
        for path in state.compiler.inspect_sources():
            print(" -", path)
        return False


def save_uploads(state, entries, *, overwrite=False, translator=None):
    from ..i18n import Translator

    t = translator if translator is not None else Translator()

    # Preflight de todos os arquivos antes de escrever qualquer um.
    pending = []
    for item in entries:
        raw_name = str(item.get("name") or "").strip()
        filename = Path(raw_name).name
        if not filename or filename in {".", ".."} or filename != raw_name or "\\" in raw_name:
            raise ValueError(t("operation.invalid_upload_name", name=raw_name))
        content = item.get("content", b"")
        if hasattr(content, "tobytes"):
            content = content.tobytes()
        elif not isinstance(content, bytes):
            content = bytes(content)
        target = state.data_root / filename
        if target.exists():
            if target.read_bytes() == content:
                print(t("operation.identical_file"), filename)
                continue
            if not overwrite:
                raise FileExistsError(t("operation.upload_conflict", filename=filename))
        pending.append((target, content))
    for target, content in pending:
        target.write_bytes(content)
        print(t("operation.source_saved", filename=target.name, size=len(content)))


def uploaded_entries(value):
    if isinstance(value, dict):
        return [dict(metadata, name=metadata.get("name", filename)) for filename, metadata in value.items()]
    if isinstance(value, (tuple, list)):
        return [dict(item) for item in value]
    return []
