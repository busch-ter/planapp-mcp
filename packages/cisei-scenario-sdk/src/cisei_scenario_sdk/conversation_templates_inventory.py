"""Read-only inventory evidence for SCENARIO conversation templates."""

from collections import defaultdict
from pathlib import Path
import csv

from .conversation_templates import ProfileSummary


def summarize_inventory(nodes_path: Path) -> tuple[ProfileSummary, ...]:
    """Summarize a previously validated canonical nodes.csv."""

    path = Path(nodes_path)

    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Invalid inventory path: {path}")

    expected_columns = (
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

    groups = defaultdict(
        lambda: {
            "count": 0,
            "kinds": set(),
            "connected_count": 0,
            "routing_count": 0,
        }
    )

    seen_ids = set()

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as stream:

        reader = csv.DictReader(stream)

        if tuple(reader.fieldnames or ()) != expected_columns:
            raise ValueError("Non-canonical nodes.csv columns")

        for row in reader:

            if None in row or any(v is None for v in row.values()):
                raise ValueError("Invalid inventory row")

            site_id = row["site_id"].strip()
            profile = row["device_profile"].strip()
            kind = row["kind"].strip().lower()

            connected = row["connected"].strip().lower()
            can_route = row["can_route"].strip().lower()

            if not site_id or site_id in seen_ids:
                raise ValueError(f"Invalid or duplicate site_id: {site_id}")

            seen_ids.add(site_id)

            if not profile:
                raise ValueError(f"Missing profile: {site_id}")

            if kind not in {"cell", "leaf"}:
                raise ValueError(f"Invalid kind: {site_id}")

            if connected not in {"true", "false"}:
                raise ValueError(f"Invalid connected: {site_id}")

            if can_route not in {"true", "false"}:
                raise ValueError(f"Invalid can_route: {site_id}")

            group = groups[profile]

            group["count"] += 1
            group["kinds"].add(kind)
            group["connected_count"] += int(connected == "true")
            group["routing_count"] += int(can_route == "true")

    if not groups:
        raise ValueError("Empty inventory")

    return tuple(
        ProfileSummary(
            profile_id=profile,
            count=group["count"],
            kinds=tuple(sorted(group["kinds"])),
            connected_count=group["connected_count"],
            routing_count=group["routing_count"],
        )
        for profile, group in sorted(groups.items())
    )
