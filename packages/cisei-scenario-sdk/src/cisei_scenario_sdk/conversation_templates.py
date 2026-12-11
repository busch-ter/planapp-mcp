"""Deterministic conversation templates for scenario authoring.

Templates are editable conversation guidance, not executable
planning instructions or authoritative engineering definitions.

This module does not call an LLM, modify project files,
compile inventories, confirm scenarios or execute planning.
"""

from __future__ import annotations

import re

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class TemplatePhase(str, Enum):
    NODES = "nodes"
    SCENARIO = "scenario"


class SourceAvailability(str, Enum):
    ABSENT = "absent"
    INSUFFICIENT = "insufficient"
    AVAILABLE = "available"
    UNKNOWN = "unknown"


SUPPORTED_LANGUAGES = frozenset({
    "pt",
    "en",
    "es",
})


# Semantic naming conventions documented in:
# resources/references/12_NODES_COMPILATION_SPECIFICATION.md
#
# These are evidence of technology, not declarations of
# supported planning-engine technologies or radio parameters.

TECHNOLOGY_PREFIXES = (
    "lte",
    "lorawan",
    "wisun",
    "fhss",
    "dts",
)


@dataclass(frozen=True)
class ProfileEvidence:
    """Observed technology evidence for an existing profile."""

    profile_id: str
    technologies: tuple[str, ...]

    @property
    def ambiguous(self) -> bool:
        return len(self.technologies) != 1


@dataclass(frozen=True)
class TechnologyEvidence:
    """Technology evidence without engineering inference."""

    profiles: tuple[ProfileEvidence, ...]

    @property
    def technologies(self) -> tuple[str, ...]:
        return tuple(sorted({
            technology
            for profile in self.profiles
            for technology in profile.technologies
        }))

    @property
    def unresolved_profiles(self) -> tuple[str, ...]:
        return tuple(
            profile.profile_id
            for profile in self.profiles
            if profile.ambiguous
        )

    @property
    def requires_clarification(self) -> bool:
        return (
            not self.profiles
            or bool(self.unresolved_profiles)
        )

    @property
    def mixed_technology(self) -> bool:
        return len(self.technologies) > 1


@dataclass(frozen=True)
class ProfileSummary:
    """Observed inventory properties, never inferred defaults."""

    profile_id: str
    count: int
    kinds: tuple[str, ...] = ()
    connected_count: int | None = None
    routing_count: int | None = None


@dataclass(frozen=True)
class TemplateContext:
    """Read-only context supplied by the application."""

    project_name: str
    language: str
    phase: TemplatePhase
    source_availability: SourceAvailability
    nodes_valid: bool
    profiles: tuple[ProfileSummary, ...] = ()
    technology_assignments: tuple[tuple[str, str], ...] = ()
    preferred_technology: str | None = None

    def __post_init__(self) -> None:
        from .project_examples import selected_technologies

        selected_technologies(self.preferred_technology)

        if not self.project_name.strip():
            raise ValueError("Project name cannot be empty")

        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError("Unsupported template language")

        if not isinstance(self.phase, TemplatePhase):
            raise ValueError("Invalid template phase")

        if not isinstance(
            self.source_availability,
            SourceAvailability,
        ):
            raise ValueError("Invalid source availability")

        if type(self.nodes_valid) is not bool:
            raise ValueError("nodes_valid must be boolean")

        if (
            self.phase == TemplatePhase.SCENARIO
            and not self.nodes_valid
        ):
            raise ValueError(
                "SCENARIO templates require validated nodes.csv"
            )

        seen = set()

        for profile in self.profiles:
            if not profile.profile_id.strip():
                raise ValueError("Empty device profile")

            if profile.profile_id in seen:
                raise ValueError("Duplicate device profile")

            seen.add(profile.profile_id)

            if (
                type(profile.count) is not int
                or profile.count <= 0
            ):
                raise ValueError("Invalid profile count")

            for count in (
                profile.connected_count,
                profile.routing_count,
            ):
                if count is not None and (
                    type(count) is not int
                    or not 0 <= count <= profile.count
                ):
                    raise ValueError(
                        "Invalid observed profile count"
                    )

            if any(
                kind not in {"leaf", "cell"}
                for kind in profile.kinds
            ):
                raise ValueError("Invalid canonical kind")

        if (
            self.technology_assignments
            and self.phase != TemplatePhase.SCENARIO
        ):
            raise ValueError(
                "Technology assignments require SCENARIO phase"
            )

        # Validate explicit assignments when constructing the context.
        resolve_technologies(
            self.observed_technology_evidence,
            self.technology_assignments,
        )

    @property
    def observed_technology_evidence(self) -> TechnologyEvidence:
        """Original evidence derived exclusively from profile names."""

        return identify_technologies(
            profile.profile_id
            for profile in self.profiles
        )

    @property
    def technology_evidence(self) -> TechnologyEvidence:
        """Effective evidence including explicit user assignments."""

        return resolve_technologies(
            self.observed_technology_evidence,
            self.technology_assignments,
        )


@dataclass(frozen=True)
class TemplateMessage:
    """One editable message in an ordered template sequence."""

    message_id: str
    title: str
    text: str
    requires_user_input: bool = False
    requires_review: bool = False


@dataclass(frozen=True)
class TemplateSequence:
    """An ordered sequence of conversation suggestions."""

    sequence_id: str
    phase: TemplatePhase
    language: str
    messages: tuple[TemplateMessage, ...]


def identify_technologies(
    profile_ids: Iterable[str],
) -> TechnologyEvidence:
    """Identify documented technology naming conventions.

    Preserve exact profile identifiers.

    Match complete tokens instead of arbitrary substrings.
    For example, lte_cell matches LTE, while satellite_node
    does not.

    Unknown or multi-technology profile identifiers require
    clarification. Separate unambiguous profiles may belong
    to different technologies in the same project.

    No frequencies, powers, metrics, routing flags,
    connectivity flags or rank values are inferred.
    """

    profiles = []

    for profile_id in sorted(set(profile_ids)):
        if not isinstance(profile_id, str):
            raise TypeError("Profile identifiers must be strings")

        if not profile_id.strip():
            raise ValueError("Profile identifier cannot be empty")

        tokens = set(
            re.findall(
                r"[a-z0-9]+",
                profile_id.lower(),
            )
        )

        technologies = tuple(sorted(
            technology
            for technology in TECHNOLOGY_PREFIXES
            if technology in tokens
        ))

        profiles.append(
            ProfileEvidence(
                profile_id=profile_id,
                technologies=technologies,
            )
        )

    return TechnologyEvidence(
        profiles=tuple(profiles),
    )



def resolve_technologies(
    evidence: TechnologyEvidence,
    assignments: tuple[tuple[str, str], ...] = (),
) -> TechnologyEvidence:
    """Resolve ambiguous profiles using explicit user assignments.

    Assignments are template guidance only. They do not modify
    inventory data or establish planning-engine compatibility.

    Unambiguous observed evidence cannot be overridden.
    Partial assignments preserve unresolved profiles.
    """

    if not isinstance(evidence, TechnologyEvidence):
        raise TypeError("Invalid technology evidence")

    if not isinstance(assignments, tuple):
        raise TypeError("Technology assignments must be a tuple")

    observed = {
        profile.profile_id: profile
        for profile in evidence.profiles
    }

    explicit = {}

    for assignment in assignments:

        if (
            not isinstance(assignment, tuple)
            or len(assignment) != 2
        ):
            raise ValueError("Invalid technology assignment")

        profile_id, technology = assignment

        if (
            not isinstance(profile_id, str)
            or not isinstance(technology, str)
        ):
            raise TypeError(
                "Profile and technology must be strings"
            )

        if profile_id not in observed:
            raise ValueError(
                f"Unknown device profile: {profile_id!r}"
            )

        if profile_id in explicit:
            raise ValueError(
                f"Duplicate technology assignment: {profile_id!r}"
            )

        if not observed[profile_id].ambiguous:
            raise ValueError(
                f"Profile already has unambiguous evidence: {profile_id!r}"
            )

        if technology not in TECHNOLOGY_PREFIXES:
            raise ValueError(
                f"Unknown template technology: {technology!r}"
            )

        explicit[profile_id] = technology

    return TechnologyEvidence(
        profiles=tuple(
            ProfileEvidence(
                profile_id=profile.profile_id,
                technologies=(explicit[profile.profile_id],),
            )
            if profile.profile_id in explicit
            else profile
            for profile in evidence.profiles
        )
    )
