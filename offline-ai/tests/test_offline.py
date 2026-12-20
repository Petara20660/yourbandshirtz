from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from offline_ai.config import Config
from offline_ai.organizer import Organizer
from offline_ai.rag import RAGIndexer, RAGStore


class FakeLLM:
    def generate(self, prompt: str, **kwargs: object) -> str:
        return "Offline-vastaus [1]"


class OfflineTests(unittest.TestCase):
    def test_rag_and_file_operations_do_not_open_sockets(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            documents = root / "Documents"
            documents.mkdir()
            (documents / "note.txt").write_text("Paikallinen offline-haku", encoding="utf-8")
            downloads = root / "Downloads"
            downloads.mkdir()
            (downloads / "file.txt").write_text("siirrä minut", encoding="utf-8")
            config = Config(allowed_roots=(root,), log_path=root / "logs" / "operations.jsonl")
            with (
                patch("socket.socket", side_effect=AssertionError("Verkkokutsu estetty")),
                patch("socket.create_connection", side_effect=AssertionError("Verkkokutsu estetty")),
            ):
                summary = RAGIndexer(config).index(documents, root / "rag.db")
                answer = RAGStore(root / "rag.db").ask("offline", FakeLLM())
                organizer = Organizer(config)
                plan = organizer.plan(downloads, root / "Organized")
                records = organizer.apply(plan, confirmation="VAHVISTA")
                pending = organizer.pending_rollback(records[0].operation_id)
                organizer.rollback(pending, confirmation="VAHVISTA")
            self.assertEqual(summary.files_indexed, 1)
            self.assertEqual(answer.text, "Offline-vastaus [1]")
            self.assertEqual((downloads / "file.txt").read_text(encoding="utf-8"), "siirrä minut")


if __name__ == "__main__":
    unittest.main()
