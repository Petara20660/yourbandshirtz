from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from offline_ai.cli import main


class CLITests(unittest.TestCase):
    def test_init_and_organize_plan_do_not_move_files(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            config = root / "config.toml"
            self.assertEqual(main(["--config", str(config), "init", "--root", str(root)]), 0)
            source = root / "Downloads"
            source.mkdir()
            document = source / "note.txt"
            document.write_text("note", encoding="utf-8")
            destination = root / "Organized"
            plan_path = root / "plan.json"
            result = main(
                [
                    "--config",
                    str(config),
                    "organize",
                    "plan",
                    "--source",
                    str(source),
                    "--destination",
                    str(destination),
                    "--output",
                    str(plan_path),
                ]
            )
            self.assertEqual(result, 0)
            self.assertTrue(document.exists())
            self.assertFalse(destination.exists())
            data = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertEqual(len(data["actions"]), 1)

    def test_doctor_runs_without_optional_dependencies(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            config = root / "config.toml"
            main(["--config", str(config), "init", "--root", str(root)])
            self.assertEqual(main(["--config", str(config), "doctor"]), 0)

    def test_missing_model_returns_error_code(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            config = root / "config.toml"
            main(["--config", str(config), "init", "--root", str(root)])
            self.assertEqual(main(["--config", str(config), "chat", "--prompt", "Hei"]), 2)


if __name__ == "__main__":
    unittest.main()
