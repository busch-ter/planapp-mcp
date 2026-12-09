"""Deterministic inventory generation from declarative specifications.

This module performs no filesystem writes, network requests,
LLM calls, scenario confirmation or planning execution.

Canonical validation remains the responsibility of NodesCompiler.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re

from collections import Counter
from dataclasses import dataclass
from typing import Any

from .nodes_compiler import NodesCompiler


MAX_ROWS = 100_000
MAX_GROUPS = 1_000

GENERATOR_VERSION = 1


class InventoryGenerationError(ValueError):
    """Invalid or incomplete inventory specification."""


@dataclass(frozen=True)
class InventoryPreview:
    specification_json: str
    specification_sha256: str
    inventory_sha256: str
    rows: tuple[tuple[str, ...], ...]
    profile_counts: tuple[tuple[str, int], ...]
    kind_counts: tuple[tuple[str, int], ...]

    @property
    def row_count(self) -> int:
        return len(self.rows)

    def records(self) -> list[dict[str, str]]:
        return [
            dict(zip(NodesCompiler.COLUMNS, row))
            for row in self.rows
        ]

    def summary(self) -> dict[str, Any]:
        return {
            "generator_version": GENERATOR_VERSION,
            "rows": self.row_count,
            "profile_counts": dict(self.profile_counts),
            "kind_counts": dict(self.kind_counts),
            "specification_sha256": self.specification_sha256,
            "inventory_sha256": self.inventory_sha256,
        }


def _require_keys(
    value: Any,
    expected: set[str],
    label: str,
) -> None:
    if not isinstance(value, dict):
        raise InventoryGenerationError(
            f"{label}: expected an object"
        )

    if set(value) != expected:
        raise InventoryGenerationError(
            f"{label}: missing={sorted(expected - set(value))}; "
            f"unexpected={sorted(str(k) for k in set(value) - expected)}"
        )


def _text(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or len(value) > 256
        or any(ord(char) < 32 for char in value)
    ):
        raise InventoryGenerationError(
            f"{label}: invalid text"
        )

    return value


def _integer(
    value: Any,
    label: str,
    minimum: int,
    maximum: int,
) -> int:
    if (
        type(value) is not int
        or not minimum <= value <= maximum
    ):
        raise InventoryGenerationError(
            f"{label}: expected integer in "
            f"[{minimum}, {maximum}]"
        )

    return value


def _number(value: Any, label: str) -> float:
    if type(value) not in (int, float):
        raise InventoryGenerationError(
            f"{label}: expected a number"
        )

    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise InventoryGenerationError(
            f"{label}: invalid number"
        ) from exc

    if not math.isfinite(number):
        raise InventoryGenerationError(
            f"{label}: expected finite number"
        )

    return number


def _boolean(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise InventoryGenerationError(
            f"{label}: expected boolean"
        )

    return value


def _coordinates(
    lat: Any,
    lon: Any,
) -> tuple[float, float]:
    lat = _number(lat, "lat")
    lon = _number(lon, "lon")

    if not -90 <= lat <= 90:
        raise InventoryGenerationError(
            "Latitude outside valid range"
        )

    if not -180 <= lon <= 180:
        raise InventoryGenerationError(
            "Longitude outside valid range"
        )

    return lat, lon


def _attributes(group: dict) -> dict:
    profile = _text(
        group["device_profile"],
        "device_profile",
    )

    kind = _text(group["kind"], "kind")

    if kind not in NodesCompiler.KINDS:
        raise InventoryGenerationError(
            "Invalid canonical kind"
        )

    height = _number(
        group["mount_height_m"],
        "mount_height_m",
    )

    if height <= 0:
        raise InventoryGenerationError(
            "mount_height_m must be positive"
        )

    connected = _boolean(
        group["connected"],
        "connected",
    )

    can_route = _boolean(
        group["can_route"],
        "can_route",
    )

    rank = group["rank"]

    if isinstance(rank, str) and rank == "inf":
        if connected:
            raise InventoryGenerationError(
                "Infinite rank requires disconnected node"
            )
    else:
        rank = _number(rank, "rank")

    return {
        "device_profile": profile,
        "kind": kind,
        "mount_height_m": height,
        "connected": connected,
        "can_route": can_route,
        "rank": rank,
    }


def _record(
    site_id: str,
    lat: float,
    lon: float,
    attributes: dict,
) -> dict:
    return {
        "site_id": site_id,
        "device_profile": attributes["device_profile"],
        "kind": attributes["kind"],
        "lat": lat,
        "lon": lon,
        "x": "",
        "y": "",
        "mount_height_m": attributes["mount_height_m"],
        "connected": attributes["connected"],
        "can_route": attributes["can_route"],
        "rank": attributes["rank"],
    }


def _explicit(
    group: dict,
    attributes: dict,
    remaining: int,
) -> list[dict]:
    points = group["points"]

    if (
        not isinstance(points, list)
        or not points
        or len(points) > remaining
    ):
        raise InventoryGenerationError(
            "Invalid explicit point count"
        )

    records = []

    for point in points:
        _require_keys(
            point,
            {"site_id", "lat", "lon"},
            "point",
        )

        site_id = _text(
            point["site_id"],
            "site_id",
        )

        lat, lon = _coordinates(
            point["lat"],
            point["lon"],
        )

        records.append(
            _record(
                site_id,
                lat,
                lon,
                attributes,
            )
        )

    return records


def _uniform_bbox(
    group: dict,
    attributes: dict,
    remaining: int,
) -> list[dict]:
    count = _integer(
        group["count"],
        "count",
        1,
        remaining,
    )

    seed = _integer(
        group["seed"],
        "seed",
        0,
        2**64 - 1,
    )

    precision = _integer(
        group["coordinate_precision"],
        "coordinate_precision",
        1,
        12,
    )

    bbox = group["bbox"]

    _require_keys(
        bbox,
        {
            "lat_min",
            "lat_max",
            "lon_min",
            "lon_max",
        },
        "bbox",
    )

    lat_min, lon_min = _coordinates(
        bbox["lat_min"],
        bbox["lon_min"],
    )

    lat_max, lon_max = _coordinates(
        bbox["lat_max"],
        bbox["lon_max"],
    )

    if not (
        lat_min < lat_max
        and lon_min < lon_max
    ):
        raise InventoryGenerationError(
            "Invalid bounding box"
        )

    ids = group["ids"]

    _require_keys(
        ids,
        {"prefix", "start", "width"},
        "ids",
    )

    prefix = _text(ids["prefix"], "prefix")

    if re.fullmatch(
        r"[A-Za-z0-9_-]{1,64}",
        prefix,
    ) is None:
        raise InventoryGenerationError(
            "Invalid identifier prefix"
        )

    width = _integer(
        ids["width"],
        "width",
        1,
        12,
    )

    start = _integer(
        ids["start"],
        "start",
        0,
        10**width - 1,
    )

    if start + count - 1 >= 10**width:
        raise InventoryGenerationError(
            "Identifier width overflow"
        )

    rng = random.Random(seed)
    records = []

    for offset in range(count):
        site_id = (
            f"{prefix}{start + offset:0{width}d}"
        )

        lat = round(
            lat_min
            + (lat_max - lat_min) * rng.random(),
            precision,
        )

        lon = round(
            lon_min
            + (lon_max - lon_min) * rng.random(),
            precision,
        )

        if not (
            lat_min <= lat <= lat_max
            and lon_min <= lon <= lon_max
        ):
            raise InventoryGenerationError(
                "Rounded coordinates outside bounding box"
            )

        records.append(
            _record(
                site_id,
                lat,
                lon,
                attributes,
            )
        )

    return records


def generate_inventory(
    specification: dict,
) -> InventoryPreview:
    """Generate and validate an inventory entirely in memory."""

    _require_keys(
        specification,
        {
            "version",
            "inventory_type",
            "source_crs",
            "groups",
        },
        "specification",
    )

    _integer(
        specification["version"],
        "version",
        GENERATOR_VERSION,
        GENERATOR_VERSION,
    )

    inventory_type = specification["inventory_type"]

    if inventory_type not in (
        "real",
        "synthetic",
        "mixed",
    ):
        raise InventoryGenerationError(
            "Invalid inventory_type"
        )

    if specification["source_crs"] != "EPSG:4326":
        raise InventoryGenerationError(
            "Only explicit EPSG:4326 is supported"
        )

    groups = specification["groups"]

    if (
        not isinstance(groups, list)
        or not 1 <= len(groups) <= MAX_GROUPS
    ):
        raise InventoryGenerationError(
            "Invalid group count"
        )

    common = {
        "mode",
        "device_profile",
        "kind",
        "mount_height_m",
        "connected",
        "can_route",
        "rank",
    }

    records = []
    modes = set()

    for group in groups:
        if not isinstance(group, dict):
            raise InventoryGenerationError(
                "Group must be an object"
            )

        mode = group.get("mode")

        if mode == "explicit":
            _require_keys(
                group,
                common | {"points"},
                "explicit group",
            )

        elif mode == "uniform_bbox":
            _require_keys(
                group,
                common | {
                    "count",
                    "seed",
                    "bbox",
                    "ids",
                    "coordinate_precision",
                },
                "uniform_bbox group",
            )

            if inventory_type == "real":
                raise InventoryGenerationError(
                    "Random coordinates forbidden "
                    "for real inventories"
                )

        else:
            raise InventoryGenerationError(
                "Unsupported generation mode"
            )

        modes.add(mode)

        attributes = _attributes(group)
        remaining = MAX_ROWS - len(records)

        if mode == "explicit":
            batch = _explicit(
                group,
                attributes,
                remaining,
            )
        else:
            batch = _uniform_bbox(
                group,
                attributes,
                remaining,
            )

        records.extend(batch)

    if (
        inventory_type == "mixed"
        and modes != {"explicit", "uniform_bbox"}
    ):
        raise InventoryGenerationError(
            "Mixed inventory requires both modes"
        )

    # The existing canonical validator remains authoritative.
    validated = NodesCompiler.validate_rows(records)

    rows = tuple(
        tuple(row[column] for column in NodesCompiler.COLUMNS)
        for row in validated
    )

    specification_json = json.dumps(
        specification,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    inventory_json = json.dumps(
        {
            "columns": NodesCompiler.COLUMNS,
            "rows": rows,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    return InventoryPreview(
        specification_json=specification_json,
        specification_sha256=hashlib.sha256(
            specification_json.encode("utf-8")
        ).hexdigest(),
        inventory_sha256=hashlib.sha256(
            inventory_json.encode("utf-8")
        ).hexdigest(),
        rows=rows,
        profile_counts=tuple(sorted(
            Counter(
                row["device_profile"]
                for row in validated
            ).items()
        )),
        kind_counts=tuple(sorted(
            Counter(
                row["kind"]
                for row in validated
            ).items()
        )),
    )
