"""Comfortable public interface for the composable prompt workflow.

Most users only need the module-level ``workflow`` object and its three verbs:
``decompose()``, ``optimize()``, and ``implement()``. Lower-level immutable
types and pure builders remain public for integrations that need them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Self, TypedDict, Unpack

from _prompt_core import (
    DEFAULT_POLICY,
    DEFAULT_PROFILE,
    TEMPLATE_VERSION,
    HistoryRecord,
    PreferenceProfile,
    PreferenceRule,
    ProfilePatch,
    Prompt,
    PromptSection,
    Stage,
    UpdatePolicy,
    apply_profile_patch,
    batch_history,
    build_decomposition_prompt,
    build_history_extraction_prompt,
    build_history_merge_prompt,
    build_python_implementation_prompt,
    build_unit_optimization_prompt,
    compose_decomposition_prompt,
    compose_python_implementation_prompt,
    compose_unit_optimization_prompt,
    load_profile,
    parse_profile_patch,
    save_profile,
)


class DecompositionOptions(TypedDict, total=False):
    context: str
    materials: str
    constraints: str
    exclusions: str
    expected_deliverable: str
    extensions: Sequence[PromptSection]


class OptimizationOptions(TypedDict, total=False):
    additional_materials: str
    round_preferences: str
    extensions: Sequence[PromptSection]


class ImplementationOptions(TypedDict, total=False):
    master_task_spec: str
    unit_card: str
    project_location: str
    python_version: str
    stack_and_dependencies: str
    relevant_files_or_code: str
    allowed_scope: str
    forbidden_scope: str
    compatibility_requirements: str
    nonfunctional_requirements: str
    acceptance_commands: str
    extensions: Sequence[PromptSection]


def _using(
    profile: PreferenceProfile,
    options: Mapping[str, object],
) -> dict[str, object]:
    if "profile" in options:
        raise TypeError("use workflow.with_profile(...) to change the profile")
    return {**options, "profile": profile}


@dataclass(frozen=True, slots=True)
class PromptWorkflow:
    """Immutable facade: simple by default, composable when needed."""

    profile: PreferenceProfile = DEFAULT_PROFILE
    policy: UpdatePolicy = DEFAULT_POLICY

    def decompose(
        self,
        problem: str,
        **options: Unpack[DecompositionOptions],
    ) -> str:
        """Turn any problem into a complete, executable task specification."""
        return build_decomposition_prompt(problem, **_using(self.profile, options))

    def optimize(
        self,
        master_task_spec: str,
        unit_card: str,
        **options: Unpack[OptimizationOptions],
    ) -> str:
        """Find the best solution for one unit from the decomposition."""
        return build_unit_optimization_prompt(
            master_task_spec,
            unit_card,
            **_using(self.profile, options),
        )

    def implement(
        self,
        optimal_unit_spec: str,
        **options: Unpack[ImplementationOptions],
    ) -> str:
        """Turn an optimized unit specification into a Python delivery prompt."""
        return build_python_implementation_prompt(
            optimal_unit_spec,
            **_using(self.profile, options),
        )

    def with_profile(self, profile: PreferenceProfile) -> Self:
        """Return a workflow using another profile without mutating this one."""
        return replace(self, profile=profile)

    def with_policy(self, policy: UpdatePolicy) -> Self:
        """Return a workflow using another history-update policy."""
        return replace(self, policy=policy)

    def history_prompts(
        self,
        records: Iterable[HistoryRecord],
        *,
        max_chars: int | None = None,
    ) -> tuple[str, ...]:
        """Build bounded extraction prompts for exported conversation history."""
        limit = self.policy.batch_chars if max_chars is None else max_chars
        return tuple(
            build_history_extraction_prompt(
                batch,
                profile=self.profile,
                policy=self.policy,
            )
            for batch in batch_history(records, max_chars=limit)
        )

    def merge_history(
        self,
        candidate_patches: Sequence[str],
        *,
        evaluation_notes: str = "",
    ) -> str:
        """Build the reduction prompt for candidate profile patches."""
        if isinstance(candidate_patches, (str, bytes)):
            raise TypeError("candidate_patches must be a sequence of JSON strings")
        return build_history_merge_prompt(
            candidate_patches,
            profile=self.profile,
            policy=self.policy,
            evaluation_notes=evaluation_notes,
        )

    def parse_update(self, text: str) -> ProfilePatch:
        """Validate a model-produced JSON patch before applying it."""
        return parse_profile_patch(text)

    def apply_update(
        self,
        patch: ProfilePatch | str,
        *,
        approved: bool,
        known_record_ids: Set[str] | None = None,
        now: datetime | None = None,
    ) -> Self:
        """Apply an evidence-backed, explicitly approved profile update."""
        parsed = parse_profile_patch(patch) if isinstance(patch, str) else patch
        profile = apply_profile_patch(
            self.profile,
            parsed,
            approved=approved,
            policy=self.policy,
            known_record_ids=known_record_ids,
            now=now,
        )
        return replace(self, profile=profile)

    def save(self, path: str | Path) -> Path:
        """Persist the current profile atomically."""
        return save_profile(self.profile, path)

    @classmethod
    def load(
        cls,
        path: str | Path,
        *,
        policy: UpdatePolicy = DEFAULT_POLICY,
    ) -> Self:
        """Load a persisted profile into a ready-to-use workflow."""
        return cls(profile=load_profile(path), policy=policy)


workflow = PromptWorkflow()


__all__ = [
    "DEFAULT_POLICY",
    "DEFAULT_PROFILE",
    "TEMPLATE_VERSION",
    "DecompositionOptions",
    "HistoryRecord",
    "ImplementationOptions",
    "OptimizationOptions",
    "PreferenceProfile",
    "PreferenceRule",
    "ProfilePatch",
    "Prompt",
    "PromptSection",
    "PromptWorkflow",
    "Stage",
    "UpdatePolicy",
    "apply_profile_patch",
    "batch_history",
    "build_decomposition_prompt",
    "build_history_extraction_prompt",
    "build_history_merge_prompt",
    "build_python_implementation_prompt",
    "build_unit_optimization_prompt",
    "compose_decomposition_prompt",
    "compose_python_implementation_prompt",
    "compose_unit_optimization_prompt",
    "load_profile",
    "parse_profile_patch",
    "save_profile",
    "workflow",
]
