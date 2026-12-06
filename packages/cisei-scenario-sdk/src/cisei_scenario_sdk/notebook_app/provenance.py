"""Session-local provenance for the canonical inventory."""

from pathlib import Path
from ..nodes_compiler import inventory_sha256


def inventory_digest(path):
    path = Path(path)

    if path.is_symlink() or not path.is_file():
        return None

    return inventory_sha256(path)


def update_preparation_report(state, report):
    """Preserve known provenance only for identical inventory bytes."""

    digest = inventory_digest(state.nodes_path)

    previous_digest = getattr(
        state, "inventory_sha256", None
    )

    previous_origin = getattr(
        state, "inventory_provenance", None
    )

    if digest is None or digest != previous_digest:
        previous_origin = None

    state.inventory_sha256 = digest

    if report is None:
        state.inventory_provenance = previous_origin
        state.preparation_report = None
        return None

    repeated_report = (
        getattr(state, "_last_compilation_report", None)
        is report
    )

    state._last_compilation_report = report

    current = report.as_dict()

    strategy = current.get("strategy")

    written = current.get("rows_written", 0)

    output = current.get("output_path")

    matching_output = (
        output is not None
        and Path(output).resolve()
        == Path(state.nodes_path).resolve()
    )

    report_matches_inventory = (
        digest is not None
        and matching_output
        and current.get("inventory_sha256") == digest
    )

    current["report_matches_inventory"] = (
        report_matches_inventory
    )

    if (
        report_matches_inventory
        and written > 0
        and strategy != "validated_existing"
    ):
        previous_origin = {
            "inventory_origin": "deterministic_compilation",
            "original_strategy": strategy,
            "original_selected_sources": list(
                current.get("selected_sources", [])
            ),
            "original_rows_written": written,
        }

        if strategy == "ai_approved_mapping":
            previous_origin["inventory_origin"] = (
                "ai_assisted_compilation"
            )

        if strategy == "provided_records":
            previous_origin["inventory_origin"] = (
                "provided_records"
            )

    if previous_origin is None:
        previous_origin = {
            "inventory_origin": "unknown",
            "original_strategy": None,
            "original_selected_sources": [],
            "original_rows_written": None,
        }

    state.inventory_provenance = dict(previous_origin)

    if not report_matches_inventory:
        current["reported_strategy"] = strategy
        current["strategy"] = "stale_or_unverified_report"
        current["rows_written"] = 0
        current["rows_validated"] = None
        current["selected_sources"] = []

    if (
        repeated_report
        and report_matches_inventory
        and written > 0
    ):
        current["strategy"] = "validated_existing"
        current["rows_written"] = 0
        current["selected_sources"] = ["nodes.csv"]

    current.update(previous_origin)

    current["inventory_sha256"] = digest

    current["assessment_note"] = (
        "As avaliacoes das fontes referem-se ao "
        "reconhecimento generico de colunas canonicas. "
        "Uma fonte nao utilizavel por esse mecanismo "
        "pode ser valida para um adaptador especializado."
    )

    state.preparation_report = current

    return current
