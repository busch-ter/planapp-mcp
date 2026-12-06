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



def register_coordinate_resolution(state, resolution):
    """Register a verified coordinate-only inventory transformation.

    Preserve known compilation provenance only when the previous
    inventory digest matches the transformation input.
    """

    before = resolution["before_sha256"]
    after = resolution["after_sha256"]

    rows_checked = resolution["rows_checked"]
    rows_updated = resolution["rows_updated"]

    working_crs = resolution["working_crs"]

    if resolution.get("coordinates_persisted") is not True:
        raise ValueError(
            "Coordinate resolution was not persisted"
        )

    if not isinstance(working_crs, str) or not working_crs.strip():
        raise ValueError(
            "Missing coordinate resolution CRS"
        )

    if (
        type(rows_checked) is not int
        or type(rows_updated) is not int
        or rows_checked <= 0
        or not 0 <= rows_updated <= rows_checked
    ):
        raise ValueError(
            "Invalid coordinate resolution counts"
        )

    for digest in (before, after):
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            raise ValueError(
                "Invalid coordinate resolution digest"
            )

    if (rows_updated == 0) != (before == after):
        raise ValueError(
            "Inconsistent coordinate resolution digests"
        )

    current_digest = inventory_digest(state.nodes_path)

    if current_digest != after:
        raise ValueError(
            "Inventory does not match coordinate resolution"
        )

    previous_digest = getattr(
        state, "inventory_sha256", None
    )

    previous_origin = getattr(
        state, "inventory_provenance", None
    )

    origin_verified = (
        previous_digest == before
        and isinstance(previous_origin, dict)
    )

    if origin_verified:
        origin = dict(previous_origin)
    else:
        origin = {
            "inventory_origin": "unknown",
            "original_strategy": None,
            "original_selected_sources": [],
            "original_rows_written": None,
        }

    previous_report = getattr(
        state, "preparation_report", None
    )

    report_verified = (
        origin_verified
        and isinstance(previous_report, dict)
        and previous_report.get("inventory_sha256") == before
        and previous_report.get("report_matches_inventory") is True
    )

    report = (
        dict(previous_report)
        if report_verified
        else {}
    )

    coordinate_resolution = {
        "working_crs": working_crs,
        "rows_checked": rows_checked,
        "rows_updated": rows_updated,
        "before_sha256": before,
        "after_sha256": after,
        "coordinates_persisted": True,
    }

    previous_resolution = origin.get(
        "coordinate_resolution"
    )

    # Preserve the last actual transformation on a no-op.
    if (
        rows_updated == 0
        and isinstance(previous_resolution, dict)
        and previous_resolution.get("after_sha256") == after
        and previous_resolution.get("working_crs") == working_crs
    ):
        coordinate_resolution = dict(previous_resolution)

    origin["coordinate_resolution"] = coordinate_resolution

    report.update(origin)

    report.update({
        "output_path": str(state.nodes_path),
        "strategy": (
            "coordinate_resolution"
            if rows_updated
            else "validated_existing"
        ),
        "selected_sources": ["nodes.csv"],
        "rows_written": rows_updated,
        "rows_validated": rows_checked,
        "inventory_sha256": after,
        "report_matches_inventory": True,
        "coordinate_validation": {
            "working_crs": working_crs,
            "rows_checked": rows_checked,
            "rows_to_resolve": 0,
            "rows_already_resolved": rows_checked,
            "coordinates_resolvable": True,
            "coordinates_persisted": True,
        },
    })

    state.inventory_sha256 = after
    state.inventory_provenance = origin
    state.preparation_report = report

    return report
