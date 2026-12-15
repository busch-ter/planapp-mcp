"""Deterministic validation of mesh planning configuration."""

from __future__ import annotations

import math
from typing import Any


LINK_FIELDS = (
    "max_repeaters",
    "max_candidates",
    "segment_threshold",
    "search_heuristic",
    "search_midpoint",
)

NETWORK_FIELDS = (
    "parent_candidates",
    "corridor_m",
    "final_degree",
)

POLES_FIELDS = (
    "source",
    "format",
    "profile_column",
)

SEARCH_HEURISTICS = (
    "sector_band",
    "dual_cone",
)


def _check_keys(
    obj: dict,
    allowed: tuple,
    path: str,
    errors: list[str],
) -> None:
    for key in obj:
        if key not in allowed:
            errors.append(
                f"{path}.{key} is not a supported field."
            )


def _required(
    obj: dict,
    key: str,
    path: str,
    missing: list[str],
) -> Any:
    value = obj.get(key)

    if value is None or (
        isinstance(value, str) and not value.strip()
    ):
        missing.append(f"{path}.{key}")
        return None

    return value


def _check_integer(
    value: Any,
    path: str,
    minimum: int,
    maximum: int,
    errors: list[str],
) -> None:
    if value is None:
        return

    if type(value) is not int:
        errors.append(f"{path} must be an integer.")
    elif not minimum <= value <= maximum:
        errors.append(
            f"{path} must be between "
            f"{minimum} and {maximum}."
        )


def _check_real(
    value: Any,
    path: str,
    minimum: float,
    errors: list[str],
) -> None:
    if value is None:
        return

    if type(value) not in (int, float):
        errors.append(f"{path} must be numeric.")
        return

    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False

    if not finite:
        errors.append(f"{path} must be finite.")
    elif value < minimum:
        errors.append(
            f"{path} must be >= {minimum}."
        )


def validate_mesh_config(
    spec: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Return missing fields and errors without changing spec.

    Conventional scenarios without a mesh section remain valid
    under this validator.

    Explicit values are required by ScenarioBuilder even when
    the underlying Planning API provides defaults.
    """

    missing: list[str] = []
    errors: list[str] = []

    if "mesh" not in spec:
        return missing, errors

    mesh = spec["mesh"]

    if not isinstance(mesh, dict):
        errors.append("mesh must be a dictionary.")
        return missing, errors

    _check_keys(
        mesh,
        LINK_FIELDS + ("poles", "network"),
        "mesh",
        errors,
    )

    # Link search parameters.

    for key, minimum, maximum in (
        ("max_repeaters", 0, 20),
        ("max_candidates", 1, 50),
    ):
        value = _required(mesh, key, "mesh", missing)

        _check_integer(
            value,
            f"mesh.{key}",
            minimum,
            maximum,
            errors,
        )

    _check_real(
        _required(
            mesh, "segment_threshold", "mesh", missing
        ),
        "mesh.segment_threshold",
        1.0,
        errors,
    )

    heuristic = _required(
        mesh, "search_heuristic", "mesh", missing
    )

    if heuristic is not None:
        if (
            not isinstance(heuristic, str)
            or heuristic not in SEARCH_HEURISTICS
        ):
            errors.append(
                "mesh.search_heuristic must be "
                "'sector_band' or 'dual_cone'."
            )

    midpoint = _required(
        mesh, "search_midpoint", "mesh", missing
    )

    if midpoint is not None and type(midpoint) is not bool:
        errors.append(
            "mesh.search_midpoint must be a boolean."
        )

    # Candidate infrastructure configuration.

    poles = _required(mesh, "poles", "mesh", missing)

    if poles is not None:
        if not isinstance(poles, dict):
            errors.append(
                "mesh.poles must be a dictionary."
            )
        else:
            _check_keys(
                poles, POLES_FIELDS, "mesh.poles", errors
            )

            expected = {
                "source": "poles.csv",
                "format": "csv",
                "profile_column": "device_profile",
            }

            for key, expected_value in expected.items():
                value = _required(
                    poles, key, "mesh.poles", missing
                )

                if value is not None and (
                    not isinstance(value, str)
                    or value != expected_value
                ):
                    errors.append(
                        f"mesh.poles.{key} must be "
                        f"{expected_value!r}."
                    )

    # Mesh network construction parameters.

    network = _required(
        mesh, "network", "mesh", missing
    )

    if network is not None:
        if not isinstance(network, dict):
            errors.append(
                "mesh.network must be a dictionary."
            )
        else:
            _check_keys(
                network,
                NETWORK_FIELDS,
                "mesh.network",
                errors,
            )

            for key, minimum, maximum in (
                ("parent_candidates", 1, 20),
                ("final_degree", 1, 50),
            ):
                value = _required(
                    network,
                    key,
                    "mesh.network",
                    missing,
                )

                _check_integer(
                    value,
                    f"mesh.network.{key}",
                    minimum,
                    maximum,
                    errors,
                )

            _check_real(
                _required(
                    network,
                    "corridor_m",
                    "mesh.network",
                    missing,
                ),
                "mesh.network.corridor_m",
                0.0,
                errors,
            )

    return missing, errors


__all__ = [
    "LINK_FIELDS",
    "NETWORK_FIELDS",
    "POLES_FIELDS",
    "SEARCH_HEURISTICS",
    "validate_mesh_config",
]
