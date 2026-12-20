from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from offline_ai.config import Config, write_initial_config
from offline_ai.errors import ConfigurationError, SafetyError
from offline_ai.paths import ensure_allowed, is_protected


class PathSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.root = Path(self.temporary.name).resolve()
        self.config = Config(allowed_roots=(self.root,), log_path=self.root / "logs" / "operations.jsonl")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_allowed_path_inside_root(self) -> None:
        path = ensure_allowed(self.root / "Documents" / "note.txt", self.config)
        self.assertEqual(path, self.root / "Documents" / "note.txt")

    def test_path_outside_root_is_rejected(self) -> None:
        with self.assertRaises(SafetyError):
            ensure_allowed(self.root.parent / "outside.txt", self.config)

    def test_empty_roots_are_rejected(self) -> None:
        with self.assertRaises(ConfigurationError):
            ensure_allowed(self.root / "note.txt", Config())

    def test_final_symlink_is_rejected(self) -> None:
        target = self.root / "target.txt"
        target.write_text("target", encoding="utf-8")
        link = self.root / "link.txt"
        link.symlink_to(target)
        with self.assertRaises(SafetyError):
            ensure_allowed(link, self.config)

    def test_macos_system_paths_are_protected(self) -> None:
        self.assertTrue(is_protected("/System/Library/core.pdf"))
        self.assertTrue(is_protected("/Users/test/Library/Application Support/app/data"))
        self.assertTrue(is_protected("/Volumes/Disk/System/file"))
        self.assertFalse(is_protected("/Volumes/Disk"))
        self.assertFalse(is_protected("/Users/test/Documents/note.txt"))

    def test_system_path_is_rejected_even_with_broad_root(self) -> None:
        config = Config(allowed_roots=(Path("/"),), log_path=self.root / "log.jsonl")
        with self.assertRaises(SafetyError):
            ensure_allowed("/System/file", config)


class ConfigTests(unittest.TestCase):
    def test_write_and_load_config(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            path = root / "config" / "offline-ai.toml"
            write_initial_config(path, (root,))
            loaded = Config.load(path)
            self.assertEqual(loaded.allowed_roots, (root,))
            self.assertTrue(loaded.llm_model)
            with self.assertRaises(ConfigurationError):
                write_initial_config(path, (root,))


if __name__ == "__main__":
    unittest.main()
