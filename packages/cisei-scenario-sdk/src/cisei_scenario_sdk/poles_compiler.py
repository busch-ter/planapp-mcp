"""Deterministic compiler for candidate mesh infrastructure."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Iterable


POLES_COLUMNS = (
    "pole_id",
    "device_profile",
    "lat",
    "lon",
    "mount_height_m",
)

FORBIDDEN_COLUMNS = frozenset({
    "site_id",
    "connected",
    "candidate",
    "rank",
})


class PolesValidationError(ValueError):
    """Invalid candidate infrastructure inventory."""


def _identifier(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PolesValidationError(
            f"{path} must be a non-empty string."
        )

    value = value.strip()

    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise PolesValidationError(
            f"{path} contains control characters."
        )

    return value


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or value is None:
        raise PolesValidationError(
            f"{path} must be numeric."
        )

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise PolesValidationError(
            f"{path} must be numeric."
        ) from exc

    if not math.isfinite(number):
        raise PolesValidationError(
            f"{path} must be finite."
        )

    return number


class PolesCompiler:
    """Validate candidate poles independently from network nodes."""

    @staticmethod
    def validate_records(
        records: Iterable[dict[str, Any]],
        *,
        node_ids: Iterable[str] | None = None,
        device_profiles: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:

        known_nodes = (
            {_identifier(v, "site_id") for v in node_ids}
            if node_ids is not None
            else set()
        )

        known_profiles = (
            set(device_profiles)
            if device_profiles is not None
            else None
        )

        validated = []
        seen = set()

        for index, record in enumerate(records, start=1):
            path = f"poles[{index}]"

            if not isinstance(record, dict):
                raise PolesValidationError(
                    f"{path} must be a dictionary."
                )

            forbidden = FORBIDDEN_COLUMNS.intersection(record)

            if forbidden:
                raise PolesValidationError(
                    f"{path} contains forbidden columns: "
                    f"{sorted(forbidden)}."
                )

            missing = set(POLES_COLUMNS) - set(record)

            if missing:
                raise PolesValidationError(
                    f"{path} is missing columns: "
                    f"{sorted(missing)}."
                )

            unknown = set(record) - set(POLES_COLUMNS)

            if unknown:
                raise PolesValidationError(
                    f"{path} contains unsupported columns: "
                    f"{sorted(unknown, key=str)}."
                )

            pole_id = _identifier(
                record["pole_id"],
                f"{path}.pole_id",
            )

            profile = _identifier(
                record["device_profile"],
                f"{path}.device_profile",
            )

            if pole_id in seen:
                raise PolesValidationError(
                    f"Duplicate pole_id: {pole_id!r}."
                )

            if pole_id in known_nodes:
                raise PolesValidationError(
                    f"Pole ID collides with network node: "
                    f"{pole_id!r}."
                )

            if (
                known_profiles is not None
                and profile not in known_profiles
            ):
                raise PolesValidationError(
                    f"{path} references unknown "
                    f"device_profile {profile!r}."
                )

            lat = _number(record["lat"], f"{path}.lat")
            lon = _number(record["lon"], f"{path}.lon")

            height = _number(
                record["mount_height_m"],
                f"{path}.mount_height_m",
            )

            if not -90 <= lat <= 90:
                raise PolesValidationError(
                    f"{path}.lat is outside [-90, 90]."
                )

            if not -180 <= lon <= 180:
                raise PolesValidationError(
                    f"{path}.lon is outside [-180, 180]."
                )

            if height < 0:
                raise PolesValidationError(
                    f"{path}.mount_height_m must be nonnegative."
                )

            seen.add(pole_id)

            validated.append({
                "pole_id": pole_id,
                "device_profile": profile,
                "lat": lat,
                "lon": lon,
                "mount_height_m": height,
            })

        if not validated:
            raise PolesValidationError(
                "Candidate pole inventory is empty."
            )

        return validated

    @classmethod
    def validate_csv(
        cls,
        path: str | Path,
        *,
        node_ids: Iterable[str] | None = None,
        device_profiles: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:

        path = Path(path)

        if path.is_symlink():
            raise PolesValidationError(
                "Symbolic links are not accepted for poles.csv."
            )

        if not path.is_file():
            raise PolesValidationError(
                f"Pole inventory not found: {path}."
            )

        try:
            with path.open(
                "r",
                encoding="utf-8-sig",
                newline="",
            ) as stream:

                reader = csv.DictReader(
                    stream,
                    strict=True,
                )

                header = reader.fieldnames or []

                if len(header) != len(set(header)):
                    raise PolesValidationError(
                        "Duplicate CSV column names."
                    )

                if FORBIDDEN_COLUMNS.intersection(header):
                    raise PolesValidationError(
                        "CSV contains forbidden infrastructure columns."
                    )

                if tuple(header) != POLES_COLUMNS:
                    raise PolesValidationError(
                        "Invalid poles.csv schema. Expected: "
                        + ",".join(POLES_COLUMNS)
                    )

                records = []

                for row in reader:
                    if None in row or any(
                        value is None for value in row.values()
                    ):
                        raise PolesValidationError(
                            f"Malformed CSV row at line "
                            f"{reader.line_num}."
                        )

                    records.append(row)

        except (OSError, UnicodeError, csv.Error) as exc:
            raise PolesValidationError(
                f"Unable to read pole inventory: {path}."
            ) from exc

        return cls.validate_records(
            records,
            node_ids=node_ids,
            device_profiles=device_profiles,
        )


__all__ = [
    "POLES_COLUMNS",
    "FORBIDDEN_COLUMNS",
    "PolesValidationError",
    "PolesCompiler",
]
