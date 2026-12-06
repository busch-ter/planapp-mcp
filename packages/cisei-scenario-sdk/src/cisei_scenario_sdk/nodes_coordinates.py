"""Deterministic coordinate resolution for planning inventories."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError


class NodesCoordinatesError(ValueError):
    """Invalid or inconsistent inventory coordinates."""


def _missing(value: Any) -> bool:
    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def _number(value: Any, field: str, site_id: str) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError("boolean coordinate")

        result = float(value)

    except (TypeError, ValueError, OverflowError) as exc:
        raise NodesCoordinatesError(
            f"Site {site_id}: invalid {field}"
        ) from exc

    if not math.isfinite(result):
        raise NodesCoordinatesError(
            f"Site {site_id}: non-finite {field}"
        )

    return result


def _transformer(working_crs: str) -> Transformer:
    if not isinstance(working_crs, str) or not working_crs.strip():
        raise NodesCoordinatesError(
            "An explicit working_crs is required"
        )

    try:
        crs = CRS.from_user_input(working_crs)

        if not crs.is_projected:
            raise NodesCoordinatesError(
                "working_crs must be a projected CRS"
            )

        axes = crs.axis_info

        if len(axes) != 2 or any(
            axis.unit_conversion_factor is None
            or not math.isclose(
                axis.unit_conversion_factor,
                1.0,
                rel_tol=0.0,
                abs_tol=1e-12,
            )
            for axis in axes
        ):
            raise NodesCoordinatesError(
                "working_crs must use two metric axes"
            )

        return Transformer.from_crs(
            "EPSG:4326",
            crs,
            always_xy=True,
        )

    except ProjError as exc:
        raise NodesCoordinatesError(
            f"Invalid working_crs: {working_crs}"
        ) from exc


def resolve_coordinates(
    records: Iterable[Mapping[str, Any]],
    working_crs: str,
    *,
    tolerance_m: float = 1.0,
) -> list[dict[str, Any]]:
    """Return resolved copies without mutating input records.

    Geographic coordinates must be present and valid.

    Missing projected coordinates are calculated from WGS84.

    Existing projected coordinates are preserved when consistent
    with the explicitly supplied working CRS.

    Partial or inconsistent projected coordinates are rejected.
    """

    tolerance = _number(
        tolerance_m,
        "tolerance_m",
        "<configuration>",
    )

    if tolerance < 0:
        raise NodesCoordinatesError(
            "tolerance_m must be non-negative"
        )

    transformer = _transformer(working_crs)

    resolved = []

    for record in records:
        row = dict(record)

        site_id = str(row.get("site_id", "<unknown>"))

        for field in ("lat", "lon", "x", "y"):
            if field not in row:
                raise NodesCoordinatesError(
                    f"Site {site_id}: missing column {field}"
                )

        lat = _number(row["lat"], "lat", site_id)
        lon = _number(row["lon"], "lon", site_id)

        if not -90 <= lat <= 90:
            raise NodesCoordinatesError(
                f"Site {site_id}: latitude out of range"
            )

        if not -180 <= lon <= 180:
            raise NodesCoordinatesError(
                f"Site {site_id}: longitude out of range"
            )

        try:
            expected_x, expected_y = transformer.transform(
                lon,
                lat,
                errcheck=True,
            )

        except ProjError as exc:
            raise NodesCoordinatesError(
                f"Site {site_id}: coordinate transformation failed"
            ) from exc

        expected_x = _number(
            expected_x, "projected x", site_id
        )

        expected_y = _number(
            expected_y, "projected y", site_id
        )

        missing_x = _missing(row["x"])
        missing_y = _missing(row["y"])

        if missing_x != missing_y:
            raise NodesCoordinatesError(
                f"Site {site_id}: x and y must be supplied together"
            )

        if missing_x and missing_y:
            row["x"] = f"{expected_x:.8f}"
            row["y"] = f"{expected_y:.8f}"

        else:
            x = _number(row["x"], "x", site_id)
            y = _number(row["y"], "y", site_id)

            if (
                abs(x - expected_x) > tolerance
                or abs(y - expected_y) > tolerance
            ):
                raise NodesCoordinatesError(
                    f"Site {site_id}: projected coordinates "
                    f"are inconsistent with {working_crs}"
                )

        resolved.append(row)

    return resolved



def persist_coordinates(
    nodes_path,
    working_crs: str,
    *,
    expected_sha256: str,
    tolerance_m: float = 1.0,
) -> dict[str, Any]:
    """Complete missing projected coordinates in a canonical CSV.

    Preserve existing field values, column order and row order.
    Refuse unexpected inventory changes and symbolic links.
    Publish the completed inventory through atomic replacement.
    """

    import csv
    import hashlib
    import io
    import os
    import stat
    import tempfile
    from pathlib import Path

    columns = (
        "site_id",
        "device_profile",
        "kind",
        "lat",
        "lon",
        "x",
        "y",
        "mount_height_m",
        "connected",
        "can_route",
        "rank",
    )

    path = Path(nodes_path)

    if path.name != "nodes.csv":
        raise NodesCoordinatesError(
            "Only the canonical nodes.csv may be updated"
        )

    if (
        path.is_symlink()
        or path.parent.is_symlink()
        or not path.is_file()
    ):
        raise NodesCoordinatesError(
            "Invalid canonical inventory path"
        )

    original = path.read_bytes()

    before_sha256 = hashlib.sha256(original).hexdigest()

    if before_sha256 != expected_sha256:
        raise NodesCoordinatesError(
            "Inventory changed before coordinate resolution"
        )

    mode = stat.S_IMODE(path.stat().st_mode)

    encoding = (
        "utf-8-sig"
        if original.startswith(b"\xef\xbb\xbf")
        else "utf-8"
    )

    try:
        stream = io.StringIO(
            original.decode(encoding),
            newline="",
        )

        reader = csv.DictReader(stream, strict=True)

        if tuple(reader.fieldnames or ()) != columns:
            raise NodesCoordinatesError(
                "Unexpected canonical inventory columns"
            )

        rows = list(reader)

    except (UnicodeError, csv.Error) as exc:
        raise NodesCoordinatesError(
            "Cannot read canonical inventory"
        ) from exc

    if not rows:
        raise NodesCoordinatesError(
            "Canonical inventory is empty"
        )

    seen = set()

    for row in rows:
        if None in row or any(
            row[field] is None for field in columns
        ):
            raise NodesCoordinatesError(
                "Invalid canonical inventory row"
            )

        site_id = row["site_id"]

        if not site_id.strip() or site_id in seen:
            raise NodesCoordinatesError(
                "Missing or duplicate site_id"
            )

        seen.add(site_id)

    resolved = resolve_coordinates(
        rows,
        working_crs,
        tolerance_m=tolerance_m,
    )

    changed = sum(
        before["x"] != after["x"]
        or before["y"] != after["y"]
        for before, after in zip(rows, resolved)
    )

    result = {
        "working_crs": working_crs,
        "rows_checked": len(rows),
        "rows_updated": changed,
        "before_sha256": before_sha256,
        "after_sha256": before_sha256,
        "coordinates_persisted": True,
    }

    if changed == 0:
        return result

    # Verify that coordinate resolution changed only x and y.
    for before, after in zip(rows, resolved):
        if tuple(after) != columns:
            raise NodesCoordinatesError(
                "Coordinate resolution changed the schema"
            )

        for field in columns:
            if field not in ("x", "y"):
                if before[field] != after[field]:
                    raise NodesCoordinatesError(
                        f"Unexpected change to {field}"
                    )

    output = io.StringIO(newline="")

    writer = csv.DictWriter(
        output,
        fieldnames=columns,
        lineterminator=(
            "\r\n" if b"\r\n" in original else "\n"
        ),
    )

    writer.writeheader()
    writer.writerows(resolved)

    payload = output.getvalue().encode(encoding)

    # Validate the serialized CSV before replacing the inventory.
    try:
        verification = csv.DictReader(
            io.StringIO(
                payload.decode(encoding),
                newline="",
            ),
            strict=True,
        )

        if tuple(verification.fieldnames or ()) != columns:
            raise NodesCoordinatesError(
                "Serialized inventory has invalid columns"
            )

        verified_rows = list(verification)

    except (UnicodeError, csv.Error) as exc:
        raise NodesCoordinatesError(
            "Serialized inventory cannot be read"
        ) from exc

    if len(verified_rows) != len(resolved):
        raise NodesCoordinatesError(
            "Serialized inventory changed the row count"
        )

    if verified_rows != resolved:
        raise NodesCoordinatesError(
            "Serialized inventory changed field values"
        )

    after_sha256 = hashlib.sha256(payload).hexdigest()

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".nodes_coordinates.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)

            os.fchmod(handle.fileno(), mode)

            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

        if path.is_symlink() or not path.is_file():
            raise NodesCoordinatesError(
                "Inventory path changed before publication"
            )

        if path.read_bytes() != original:
            raise NodesCoordinatesError(
                "Inventory changed before publication"
            )

        os.replace(temporary, path)

        directory_fd = os.open(
            path.parent,
            os.O_RDONLY | os.O_DIRECTORY,
        )

        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    result["after_sha256"] = after_sha256

    return result
