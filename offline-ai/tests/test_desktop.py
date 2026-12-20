from __future__ import annotations

import importlib
import os
import re
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from offline_ai.desktop_controller import DesktopController, DesktopError


class DesktopControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.root = Path(self.temporary.name).resolve()
        self.config = self.root / "config.toml"
        self.config.write_text(
            f'allowed_roots = ["{self.root}"]\nlog_path = "{self.root}/logs/operations.jsonl"\n',
            encoding="utf-8",
        )
        self.controller = DesktopController(self.config)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_doctor_runs_in_separate_process(self) -> None:
        output = self.controller.run(["doctor"])
        self.assertIn("SQLite FTS5", output)
        self.assertIn("Sovellus ei tee verkkokutsuja", output)

    def test_desktop_module_imports_without_opening_window(self) -> None:
        module = importlib.import_module("offline_ai.desktop")
        self.assertTrue(hasattr(module, "DesktopApp"))

    def test_plan_apply_preview_and_rollback(self) -> None:
        downloads = self.root / "Downloads"
        downloads.mkdir()
        document = downloads / "note.txt"
        document.write_text("pysyvä sisältö", encoding="utf-8")
        plan_path = self.controller.new_plan_path()
        self.controller.run([
            "organize",
            "plan",
            "--source",
            str(downloads),
            "--destination",
            str(self.root / "Organized"),
            "--output",
            str(plan_path),
        ])
        self.assertTrue(plan_path.is_file())
        self.assertTrue(document.exists())
        with self.assertRaises(DesktopError):
            self.controller.apply_plan(plan_path, "väärin")
        self.assertTrue(document.exists())
        output = self.controller.apply_plan(plan_path, "VAHVISTA")
        match = re.search(r"Operaatio ([0-9a-f]+) toteutettu", output)
        self.assertIsNotNone(match)
        operation_id = match.group(1)
        self.assertFalse(document.exists())
        pending = self.controller.preview_rollback(operation_id)
        self.assertEqual(len(pending), 1)
        with self.assertRaises(DesktopError):
            self.controller.rollback(operation_id, "väärin")
        self.controller.rollback(operation_id, "VAHVISTA")
        self.assertEqual(document.read_text(encoding="utf-8"), "pysyvä sisältö")
        self.assertEqual(self.controller.preview_rollback(operation_id), ())

    def test_plan_paths_are_unique_and_cancel_without_work_is_false(self) -> None:
        self.assertNotEqual(self.controller.new_plan_path(), self.controller.new_plan_path())
        self.assertFalse(self.controller.cancel())

    def test_cli_error_is_returned_to_desktop(self) -> None:
        with self.assertRaises(DesktopError) as context:
            self.controller.run(["chat", "--prompt", "Hei"])
        self.assertIn("Virhe:", str(context.exception))

    @unittest.skipUnless(os.name == "posix", "POSIX-prosessiryhmä vaaditaan")
    @patch("offline_ai.desktop_controller.os.killpg")
    def test_cancel_terminates_process_group(self, killpg: Mock) -> None:
        process = Mock()
        process.pid = 12345
        process.poll.return_value = None
        self.controller._process = process
        self.assertTrue(self.controller.cancel())
        killpg.assert_called_once_with(12345, signal.SIGTERM)


if __name__ == "__main__":
    unittest.main()
