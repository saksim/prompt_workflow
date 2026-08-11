from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import prompt_workflow as prompts


ROLLOUT_ROWS = (
    {"type": "session_meta", "payload": {"id": "thread-123"}},
    {
        "type": "event_msg",
        "timestamp": "2026-08-01T10:00:00Z",
        "payload": {"type": "task_started", "turn_id": "turn-1"},
    },
    {
        "type": "event_msg",
        "timestamp": "2026-08-01T10:00:01Z",
        "payload": {"type": "user_message", "message": "请先给结论"},
    },
    {
        "type": "event_msg",
        "payload": {
            "type": "agent_message",
            "phase": "commentary",
            "message": "过程更新",
        },
    },
    {
        "type": "event_msg",
        "payload": {
            "type": "agent_message",
            "phase": "final_answer",
            "message": "最终回答",
        },
    },
    {
        "type": "event_msg",
        "timestamp": "2026-08-02T10:00:00Z",
        "payload": {"type": "task_started", "turn_id": "turn-2"},
    },
    {
        "type": "event_msg",
        "timestamp": "2026-08-02T10:00:01Z",
        "payload": {"type": "user_message", "message": "第二个问题"},
    },
    {
        "type": "event_msg",
        "payload": {
            "type": "agent_message",
            "phase": "final_answer",
            "message": "第二个回答",
        },
    },
    {"type": "response_item", "payload": {"type": "reasoning"}},
)


class ReleaseVersionTests(unittest.TestCase):
    def test_product_version_and_cli_are_consistent(self) -> None:
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            prompts.main(["--version"])

        self.assertEqual(prompts.__version__, "1.0.0")
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(output.getvalue().strip(), "python -m prompt_workflow 1.0.0")


class PersonalizationTests(unittest.TestCase):
    def test_plain_text_preferences_are_applied_without_mutating_default(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.txt"
            path.write_text("# comment\n先给结论。\n保持简洁。\n", encoding="utf-8")

            personal = prompts.workflow.personalize_from_file(path)

        self.assertNotIn("先给结论。", prompts.workflow.decompose("问题"))
        self.assertIn("先给结论。", personal.decompose("问题"))
        self.assertEqual(personal.profile.version, "1.0.1")

    def test_cli_uses_personal_preferences(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.txt"
            path.write_text("解释首次出现的术语。\n", encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                status = prompts.main(
                    ["decompose", "学习项目", "--preferences", str(path)]
                )

        self.assertEqual(status, 0)
        self.assertIn("解释首次出现的术语。", output.getvalue())


class CodexHistoryTests(unittest.TestCase):
    def test_archived_rollout_import_uses_only_user_and_final_messages(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archived_sessions"
            archive.mkdir()
            _write_rollout(archive / "rollout-example.jsonl")

            records = prompts.load_codex_history(root, source="account-a")

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].user, "请先给结论")
        self.assertEqual(records[0].assistant, "最终回答")
        self.assertNotIn("过程更新", records[0].assistant)
        self.assertEqual(records[0].source, "account-a:archived")
        self.assertEqual(records[0].context_id, "thread-123")

    def test_canonical_history_round_trip(self) -> None:
        records = (
            prompts.HistoryRecord(
                "r1",
                "用户输入",
                "最终回答",
                context_id="c1",
                source="account-a",
            ),
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            prompts.save_history_records(records, path)
            loaded = prompts.load_history_records(path)
        self.assertEqual(loaded, records)


def _write_rollout(path: Path) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in ROLLOUT_ROWS),
        encoding="utf-8",
    )


if __name__ == "__main__":
    unittest.main()
