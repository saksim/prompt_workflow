"""Comfortable public interface for a personal, composable prompt workflow.

Python users can import the module-level ``workflow`` object. Newcomers can run
``python -m prompt_workflow --help`` and use the same API without writing code.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
import sys
from typing import Callable, Self, TypedDict, Unpack, cast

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
from history_sources import (
    HistoryScope,
    default_codex_home,
    load_codex_history,
    load_history_records,
    save_history_records,
)


__version__ = "1.0.0"


DEFAULT_STARTER_PREFERENCES = (
    "默认使用中文回答。",
    "先给结论，再给必要依据和操作步骤。",
    "假设我是新人；首次出现的术语和操作要说明白。",
    "Python 实现优先简单、Pythonic、类型友好且可测试。",
    "避免冗余、过度设计和没有实际收益的抽象。",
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
    """Immutable facade: personal and simple by default, extensible when needed."""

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

    def personalize(
        self,
        *preferences: str,
        summary: str = "",
        checks: Sequence[str] = (),
    ) -> Self:
        """Return a workflow containing explicit, user-authored preferences."""
        if any(not isinstance(item, str) for item in preferences):
            raise TypeError("preferences must be strings")
        values = tuple(
            dict.fromkeys(item.strip() for item in preferences if item.strip())
        )
        if not values:
            raise ValueError("provide at least one preference")
        evidence_id = "manual-profile"
        rules = tuple(
            PreferenceRule(
                f"personal.{index:03d}",
                text,
                confidence=1.0,
                explicit=True,
                evidence_ids=(evidence_id,),
            )
            for index, text in enumerate(values, 1)
        )
        patch = ProfilePatch(
            base_version=self.profile.version,
            reason="manual personalization",
            summary=summary.strip(),
            upsert=rules,
            remove=tuple(
                rule.key
                for rule in self.profile.rules
                if rule.key.startswith("personal.")
            ),
            add_checks=tuple(checks),
        )
        return replace(
            self,
            profile=apply_profile_patch(
                self.profile,
                patch,
                approved=True,
                policy=self.policy,
                known_record_ids={evidence_id},
            ),
        )

    def personalize_from_file(
        self,
        path: str | Path = "my_preferences.txt",
        *,
        summary: str = "",
    ) -> Self:
        """Load one plain-text preference per line; blank/comment lines are ignored."""
        source = Path(path)
        preferences = tuple(
            line.strip()
            for line in source.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
        return self.personalize(
            *preferences,
            summary=summary or f"Personal preferences from {source.name}",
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
        """Build bounded extraction prompts for explicitly selected history."""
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run the newcomer-friendly command line interface."""
    parser = _build_parser()
    arguments = parser.parse_args(list(argv) if argv is not None else None)
    handler = getattr(arguments, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
    return cast(Callable[[argparse.Namespace], int], handler)(arguments)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m prompt_workflow",
        description="为新人准备的个人 Prompt 工作流。先运行 setup，再选择一个阶段。",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = parser.add_subparsers(dest="command")

    setup = commands.add_parser("setup", help="创建易编辑的个人偏好文件")
    setup.add_argument("--preferences", default="my_preferences.txt")
    setup.add_argument("--force", action="store_true", help="覆盖已有偏好文件")
    setup.set_defaults(handler=_command_setup)

    decompose = commands.add_parser("decompose", help="把一个问题拆成可执行任务")
    decompose.add_argument("problem", help="问题正文；以 @ 开头时读取文件")
    decompose.add_argument("--context", default="")
    decompose.add_argument("--constraints", default="")
    _add_common_arguments(decompose)
    decompose.set_defaults(handler=_command_decompose)

    optimize = commands.add_parser("optimize", help="为一个任务单元寻找最优方案")
    optimize.add_argument("master", help="MASTER_TASK_SPEC，支持 @文件")
    optimize.add_argument("unit", help="UNIT_CARD，支持 @文件")
    optimize.add_argument("--round-preferences", default="")
    _add_common_arguments(optimize)
    optimize.set_defaults(handler=_command_optimize)

    implement = commands.add_parser("implement", help="生成 Python 实现 Prompt")
    implement.add_argument("spec", help="OPTIMAL_UNIT_SPEC，支持 @文件")
    implement.add_argument("--project-location", default="")
    implement.add_argument("--allowed-scope", default="")
    implement.add_argument("--acceptance-commands", default="")
    _add_common_arguments(implement)
    implement.set_defaults(handler=_command_implement)

    history = commands.add_parser("history", help="显式导入当前用户的 Codex 本地历史")
    history.add_argument("--codex-home", default=None)
    history.add_argument("--include-active", action="store_true")
    history.add_argument("--max-sessions", type=int, default=50)
    history.add_argument("--source", default="codex-current-user")
    history.add_argument("--output", default="history_records.jsonl")
    history.add_argument("--prompts-output", default="history_extraction_prompts.md")
    history.add_argument("--preferences", default="my_preferences.txt")
    history.set_defaults(handler=_command_history)
    return parser


def _add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--preferences", default="my_preferences.txt")
    parser.add_argument("--output", default=None, help="写入文件；省略时打印")


def _command_setup(arguments: argparse.Namespace) -> int:
    target = Path(cast(str, arguments.preferences))
    if target.exists() and not cast(bool, arguments.force):
        print(
            f"偏好文件已存在：{target.resolve()}\n直接编辑它即可；如需重置请加 --force。"
        )
        return 0
    text = "# 每行一条长期偏好；空行和 # 注释会被忽略。\n" + "\n".join(
        DEFAULT_STARTER_PREFERENCES
    )
    _write_text(target, text + "\n")
    print(f"已创建：{target.resolve()}\n现在用文本编辑器修改每一行即可。")
    return 0


def _command_decompose(arguments: argparse.Namespace) -> int:
    personal = _cli_workflow(Path(cast(str, arguments.preferences)))
    prompt = personal.decompose(
        _argument_text(cast(str, arguments.problem)),
        context=cast(str, arguments.context),
        constraints=cast(str, arguments.constraints),
    )
    return _emit(prompt, cast(str | None, arguments.output))


def _command_optimize(arguments: argparse.Namespace) -> int:
    personal = _cli_workflow(Path(cast(str, arguments.preferences)))
    prompt = personal.optimize(
        _argument_text(cast(str, arguments.master)),
        _argument_text(cast(str, arguments.unit)),
        round_preferences=cast(str, arguments.round_preferences),
    )
    return _emit(prompt, cast(str | None, arguments.output))


def _command_implement(arguments: argparse.Namespace) -> int:
    personal = _cli_workflow(Path(cast(str, arguments.preferences)))
    prompt = personal.implement(
        _argument_text(cast(str, arguments.spec)),
        project_location=cast(str, arguments.project_location),
        allowed_scope=cast(str, arguments.allowed_scope),
        acceptance_commands=cast(str, arguments.acceptance_commands),
    )
    return _emit(prompt, cast(str | None, arguments.output))


def _command_history(arguments: argparse.Namespace) -> int:
    home = cast(str | None, arguments.codex_home)
    records = load_codex_history(
        home,
        scope="all" if cast(bool, arguments.include_active) else "archived",
        max_sessions=cast(int, arguments.max_sessions),
        source=cast(str, arguments.source),
    )
    record_path = save_history_records(records, cast(str, arguments.output))
    personal = _cli_workflow(Path(cast(str, arguments.preferences)))
    prompts = personal.history_prompts(records)
    prompt_path = Path(cast(str, arguments.prompts_output))
    rendered = "\n\n---\n\n".join(
        f"# 历史抽取批次 {index}\n\n{prompt}" for index, prompt in enumerate(prompts, 1)
    )
    _write_text(prompt_path, rendered + ("\n" if rendered else ""))
    print(
        f"已只读导入 {len(records)} 轮对话：{record_path.resolve()}\n"
        f"已生成 {len(prompts)} 个抽取批次：{prompt_path.resolve()}\n"
        "不会自动修改个人画像；请先审核抽取结果。"
    )
    return 0


def _cli_workflow(preferences: Path) -> PromptWorkflow:
    if preferences.is_file():
        return workflow.personalize_from_file(preferences)
    print(
        f"提示：未找到 {preferences}，本次使用默认规则。可先运行 setup。",
        file=sys.stderr,
    )
    return workflow


def _argument_text(value: str) -> str:
    return (
        Path(value[1:]).read_text(encoding="utf-8") if value.startswith("@") else value
    )


def _emit(text: str, output: str | None) -> int:
    if output is None:
        print(text)
    else:
        target = _write_text(Path(output), text + "\n")
        print(f"已生成：{target.resolve()}")
    return 0


def _write_text(target: Path, text: str) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(target)
    return target


__all__ = [
    "__version__",
    "DEFAULT_POLICY",
    "DEFAULT_PROFILE",
    "DEFAULT_STARTER_PREFERENCES",
    "TEMPLATE_VERSION",
    "DecompositionOptions",
    "HistoryRecord",
    "HistoryScope",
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
    "default_codex_home",
    "load_codex_history",
    "load_history_records",
    "load_profile",
    "main",
    "parse_profile_patch",
    "save_history_records",
    "save_profile",
    "workflow",
]


if __name__ == "__main__":
    raise SystemExit(main())
