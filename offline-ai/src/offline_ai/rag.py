from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .config import Config
from .errors import BackendError, SafetyError
from .paths import SKIP_DIRECTORY_NAMES, ensure_allowed, expand_path, is_protected, is_within

TEXT_SUFFIXES = {".txt", ".md", ".rst"}
MAX_SOURCE_BYTES = 25 * 1024 * 1024


@dataclass(frozen=True)
class SearchResult:
    chunk_id: int
    source: str
    page: int | None
    chunk_index: int
    text: str
    score: float


@dataclass(frozen=True)
class RAGAnswer:
    text: str
    sources: tuple[SearchResult, ...]


@dataclass(frozen=True)
class IndexSummary:
    files_indexed: int
    chunks_indexed: int
    warnings: tuple[str, ...]


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 200) -> list[str]:
    if max_chars < 100 or overlap < 0 or overlap >= max_chars:
        raise ValueError("Virheelliset paloitusasetukset.")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    chunks = []
    start = 0
    while start < len(normalized):
        end = min(start + max_chars, len(normalized))
        if end < len(normalized):
            newline = normalized.rfind("\n", start + max_chars // 2, end)
            if newline >= start:
                end = newline + 1
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(normalized):
            break
        next_start = max(0, end - overlap)
        start = next_start if next_start > start else end
    return chunks


class RAGStore:
    def __init__(self, database_path: str | os.PathLike[str]) -> None:
        self.database_path = expand_path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chunks (
                        id INTEGER PRIMARY KEY,
                        source TEXT NOT NULL,
                        page INTEGER,
                        chunk_index INTEGER NOT NULL,
                        text TEXT NOT NULL,
                        content_hash TEXT NOT NULL
                    )
                    """
                )
                connection.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text)")
        except sqlite3.OperationalError as error:
            raise BackendError("SQLite FTS5 ei ole käytettävissä tässä Python-asennuksessa.") from error

    def clear(self) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute("DELETE FROM chunks_fts")
            connection.execute("DELETE FROM chunks")

    def add_text(self, source: Path, text: str, *, page: int | None = None) -> int:
        chunks = chunk_text(text)
        with self._connect() as connection:
            for chunk_index, chunk in enumerate(chunks):
                content_hash = hashlib.sha256(chunk.encode("utf-8")).hexdigest()
                cursor = connection.execute(
                    "INSERT INTO chunks(source, page, chunk_index, text, content_hash) VALUES (?, ?, ?, ?, ?)",
                    (str(source), page, chunk_index, chunk, content_hash),
                )
                connection.execute(
                    "INSERT INTO chunks_fts(rowid, text) VALUES (?, ?)",
                    (cursor.lastrowid, chunk),
                )
        return len(chunks)

    def search(self, question: str, *, limit: int = 4) -> list[SearchResult]:
        terms = list(dict.fromkeys(re.findall(r"\w+", question.lower(), flags=re.UNICODE)))
        if not terms:
            return []
        if limit < 1 or limit > 20:
            raise BackendError("Hakutulosten määrän on oltava välillä 1–20.")
        match = " OR ".join(f'"{term}"*' for term in terms)
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT c.id, c.source, c.page, c.chunk_index, c.text, bm25(chunks_fts) AS score
                    FROM chunks_fts
                    JOIN chunks AS c ON c.id = chunks_fts.rowid
                    WHERE chunks_fts MATCH ?
                    ORDER BY score
                    LIMIT ?
                    """,
                    (match, limit),
                ).fetchall()
        except sqlite3.Error as error:
            raise BackendError(f"Paikallinen RAG-haku epäonnistui: {error}") from error
        return [
            SearchResult(
                chunk_id=row["id"],
                source=row["source"],
                page=row["page"],
                chunk_index=row["chunk_index"],
                text=row["text"],
                score=float(row["score"]),
            )
            for row in rows
        ]

    def ask(self, question: str, llm: Any, *, limit: int = 4) -> RAGAnswer:
        results = self.search(question, limit=limit)
        if not results:
            return RAGAnswer("En löytänyt indeksoiduista dokumenteista kysymykseen liittyvää tekstiä.", ())
        context_parts = []
        for index, result in enumerate(results, start=1):
            page = f", sivu {result.page}" if result.page is not None else ""
            context_parts.append(f"[{index}] Lähde: {result.source}{page}\n{result.text}")
        context = "\n\n".join(context_parts)
        prompt = f"KONTEKSTI:\n{context}\n\nKYSYMYS:\n{question}"
        system = (
            "Vastaa suomeksi vain annetun kontekstin perusteella. "
            "Viittaa väitteisiin hakasulkeilla, esimerkiksi [1]. "
            "Jos konteksti ei riitä, sano se suoraan äläkä keksi tietoja."
        )
        answer = llm.generate(prompt, system=system, max_tokens=512, temperature=0.1)
        return RAGAnswer(answer, tuple(results))


class RAGIndexer:
    def __init__(self, config: Config) -> None:
        self.config = config

    def index(self, source_value: str | os.PathLike[str], database_value: str | os.PathLike[str]) -> IndexSummary:
        source = ensure_allowed(source_value, self.config, must_exist=True)
        database = ensure_allowed(database_value, self.config)
        if source.is_symlink():
            raise SafetyError("Symbolisia linkkejä ei indeksoida.")
        store = RAGStore(database)
        store.clear()
        files = self._files(source)
        warnings: list[str] = []
        files_indexed = 0
        chunks_indexed = 0
        for path in files:
            try:
                if path.stat().st_size > MAX_SOURCE_BYTES:
                    warnings.append(f"Ohitettu liian suuri tiedosto: {path}")
                    continue
                if path.suffix.lower() in TEXT_SUFFIXES:
                    text = path.read_text(encoding="utf-8", errors="replace")
                    chunks_indexed += store.add_text(path, text)
                elif path.suffix.lower() == ".pdf":
                    chunks_indexed += self._index_pdf(store, path)
                else:
                    continue
                files_indexed += 1
            except (OSError, BackendError) as error:
                warnings.append(f"Ohitettu {path}: {error}")
        return IndexSummary(files_indexed, chunks_indexed, tuple(warnings))

    def _files(self, source: Path) -> Iterable[Path]:
        if source.is_file():
            return (source,)
        paths: list[Path] = []
        for root, directories, filenames in os.walk(source, topdown=True, followlinks=False):
            root_path = expand_path(root)
            kept = []
            for name in directories:
                candidate = root_path / name
                if name in SKIP_DIRECTORY_NAMES or candidate.is_symlink() or is_protected(candidate):
                    continue
                if not any(is_within(candidate, allowed) for allowed in self.config.allowed_roots):
                    continue
                kept.append(name)
            directories[:] = kept
            for name in filenames:
                candidate = root_path / name
                if candidate.is_symlink() or is_protected(candidate):
                    continue
                if candidate.suffix.lower() in TEXT_SUFFIXES | {".pdf"}:
                    paths.append(candidate)
        return paths

    def _index_pdf(self, store: RAGStore, path: Path) -> int:
        try:
            from pypdf import PdfReader
        except ImportError as error:
            raise BackendError("PDF-tuki puuttuu. Asenna: pip install -e '.[pdf]'") from error
        try:
            reader = PdfReader(str(path))
            count = 0
            for page_number, page in enumerate(reader.pages, start=1):
                count += store.add_text(path, page.extract_text() or "", page=page_number)
            return count
        except Exception as error:
            raise BackendError(f"PDF-tiedoston lukeminen epäonnistui: {error}") from error
