from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from offline_ai.config import Config
from offline_ai.rag import RAGIndexer, RAGStore, chunk_text


class FakeLLM:
    def __init__(self, answer: str = "Vastaus [1]") -> None:
        self.answer = answer
        self.calls = []

    def generate(self, prompt: str, **kwargs: object) -> str:
        self.calls.append((prompt, kwargs))
        return self.answer


class ChunkTests(unittest.TestCase):
    def test_chunking_handles_empty_and_long_text(self) -> None:
        self.assertEqual(chunk_text("  "), [])
        chunks = chunk_text("sana " * 1000, max_chars=200, overlap=20)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 200 for chunk in chunks))


class RAGTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.root = Path(self.temporary.name).resolve()
        self.documents = self.root / "Documents"
        self.documents.mkdir()
        self.database = self.root / "rag.db"
        self.config = Config(allowed_roots=(self.root,), log_path=self.root / "log.jsonl")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_index_search_and_answer_include_sources(self) -> None:
        source = self.documents / "note.md"
        source.write_text("Offline AI toimii ilman verkkoa.\n\nTiedostot pysyvät paikallisina.", encoding="utf-8")
        (self.documents / "other.txt").write_text("Aivan muuta sisältöä.", encoding="utf-8")
        summary = RAGIndexer(self.config).index(self.documents, self.database)
        self.assertEqual(summary.files_indexed, 2)
        self.assertGreater(summary.chunks_indexed, 1)
        store = RAGStore(self.database)
        results = store.search("offline")
        self.assertEqual(results[0].source, str(source))
        llm = FakeLLM()
        answer = store.ask("Miten offline AI toimii?", llm)
        self.assertEqual(answer.text, "Vastaus [1]")
        self.assertTrue(answer.sources)
        prompt, kwargs = llm.calls[0]
        self.assertIn(str(source), prompt)
        self.assertIn("vain annetun kontekstin", kwargs["system"])

    def test_no_match_does_not_call_llm(self) -> None:
        (self.documents / "note.txt").write_text("Tunnettu sisältö", encoding="utf-8")
        RAGIndexer(self.config).index(self.documents, self.database)
        llm = FakeLLM()
        answer = RAGStore(self.database).ask("zzzpuuttuu", llm)
        self.assertEqual(answer.sources, ())
        self.assertEqual(llm.calls, [])

    def test_pdf_pages_are_indexed_with_page_numbers(self) -> None:
        pdf = self.documents / "manual.pdf"
        pdf.write_bytes(b"fake")

        class Page:
            def __init__(self, text: str) -> None:
                self.text = text

            def extract_text(self) -> str:
                return self.text

        class Reader:
            def __init__(self, path: str) -> None:
                self.pages = [Page("Ensimmäinen sivu"), Page("Toinen sivu ja offline-haku")]

        fake_module = types.SimpleNamespace(PdfReader=Reader)
        with patch.dict(sys.modules, {"pypdf": fake_module}):
            summary = RAGIndexer(self.config).index(pdf, self.database)
        self.assertEqual(summary.files_indexed, 1)
        results = RAGStore(self.database).search("offline")
        self.assertEqual(results[0].page, 2)
        self.assertEqual(results[0].source, str(pdf))


if __name__ == "__main__":
    unittest.main()
