from __future__ import annotations

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from offline_ai.config import Config
from offline_ai.errors import SafetyError
from offline_ai.organizer import MovePlan, Organizer


class OrganizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / "Downloads"
        self.destination = self.root / "Organized"
        self.source.mkdir()
        self.config = Config(
            allowed_roots=(self.root,),
            log_path=self.root / "logs" / "operations.jsonl",
        )
        self.organizer = Organizer(self.config)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_plan_classifies_and_reserves_collisions_without_moving(self) -> None:
        first = self.source / "same.pdf"
        second_directory = self.source / "nested"
        second_directory.mkdir()
        second = second_directory / "same.pdf"
        image = self.source / "image.png"
        first.write_text("first", encoding="utf-8")
        second.write_text("second", encoding="utf-8")
        image.write_bytes(b"image")
        plan = self.organizer.plan(self.source, self.destination, recursive=True)
        self.assertEqual(len(plan.actions), 3)
        self.assertEqual(len({action.destination for action in plan.actions}), 3)
        self.assertTrue(all(action.source.exists() for action in plan.actions))
        self.assertFalse(self.destination.exists())
        self.assertEqual({action.category for action in plan.actions}, {"Asiakirjat", "Kuvat"})

    def test_apply_requires_exact_confirmation(self) -> None:
        source = self.source / "note.txt"
        source.write_text("note", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination)
        with self.assertRaises(SafetyError):
            self.organizer.apply(plan, confirmation="kyllä")
        self.assertTrue(source.exists())
        self.assertFalse(self.destination.exists())

    def test_apply_and_rollback_restore_original_file(self) -> None:
        source = self.source / "note.txt"
        source.write_text("pysyvä sisältö", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination)
        records = self.organizer.apply(plan, confirmation="VAHVISTA")
        action = plan.actions[0]
        self.assertFalse(source.exists())
        self.assertEqual(action.destination.read_text(encoding="utf-8"), "pysyvä sisältö")
        pending = self.organizer.pending_rollback(records[0].operation_id)
        self.assertEqual(len(pending), 1)
        self.organizer.rollback(pending, confirmation="VAHVISTA")
        self.assertEqual(source.read_text(encoding="utf-8"), "pysyvä sisältö")
        self.assertFalse(action.destination.exists())
        self.assertEqual(self.organizer.pending_rollback(records[0].operation_id), ())

    def test_changed_source_aborts_before_any_move(self) -> None:
        first = self.source / "a.txt"
        second = self.source / "b.txt"
        first.write_text("a", encoding="utf-8")
        second.write_text("b", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination)
        first.write_text("muuttunut", encoding="utf-8")
        with self.assertRaises(SafetyError):
            self.organizer.apply(plan, confirmation="VAHVISTA")
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertFalse(self.destination.exists())

    def test_existing_destination_is_never_overwritten(self) -> None:
        source = self.source / "note.txt"
        source.write_text("uusi", encoding="utf-8")
        existing = self.destination / "Asiakirjat" / "note.txt"
        existing.parent.mkdir(parents=True)
        existing.write_text("vanha", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination)
        self.assertEqual(plan.actions[0].destination.name, "note-2.txt")
        self.organizer.apply(plan, confirmation="VAHVISTA")
        self.assertEqual(existing.read_text(encoding="utf-8"), "vanha")
        self.assertEqual(plan.actions[0].destination.read_text(encoding="utf-8"), "uusi")

    def test_project_directories_and_symlinks_are_skipped(self) -> None:
        project = self.source / "project"
        project.mkdir()
        (project / "pyproject.toml").write_text("", encoding="utf-8")
        (project / "main.py").write_text("print('hei')", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination, recursive=True)
        self.assertEqual(plan.actions, ())
        self.assertTrue(any("Projektikansio" in warning for warning in plan.warnings))
        target = self.root / "target.txt"
        target.write_text("target", encoding="utf-8")
        link = self.source / "link.txt"
        link.symlink_to(target)
        plan = self.organizer.plan(self.source, self.destination)
        self.assertTrue(all(action.source != link for action in plan.actions))

    def test_tampered_destination_is_rejected(self) -> None:
        source = self.source / "note.txt"
        source.write_text("note", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination)
        action = plan.actions[0]
        tampered_action = dataclasses.replace(action, destination=self.root / "outside.txt")
        tampered_plan = dataclasses.replace(plan, actions=(tampered_action,))
        with self.assertRaises(SafetyError):
            self.organizer.apply(tampered_plan, confirmation="VAHVISTA")
        self.assertTrue(source.exists())

    def test_loaded_plan_rejects_symlink_source(self) -> None:
        source = self.source / "note.txt"
        source.write_text("note", encoding="utf-8")
        target = self.root / "target.txt"
        target.write_text("target", encoding="utf-8")
        link = self.source / "link.txt"
        link.symlink_to(target)
        plan = self.organizer.plan(self.source, self.destination)
        data = plan.to_dict()
        data["actions"][0]["source"] = str(link)
        plan_path = self.root / "tampered.json"
        plan_path.write_text(json.dumps(data), encoding="utf-8")
        loaded = MovePlan.load(plan_path)
        with self.assertRaises(SafetyError):
            self.organizer.apply(loaded, confirmation="VAHVISTA")
        self.assertEqual(target.read_text(encoding="utf-8"), "target")
        self.assertTrue(link.is_symlink())

    def test_rollback_refuses_changed_file(self) -> None:
        source = self.source / "note.txt"
        source.write_text("alkuperäinen", encoding="utf-8")
        plan = self.organizer.plan(self.source, self.destination)
        records = self.organizer.apply(plan, confirmation="VAHVISTA")
        plan.actions[0].destination.write_text("muuttunut", encoding="utf-8")
        pending = self.organizer.pending_rollback(records[0].operation_id)
        with self.assertRaises(SafetyError):
            self.organizer.rollback(pending, confirmation="VAHVISTA")
        self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
