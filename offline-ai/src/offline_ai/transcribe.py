from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from .errors import BackendError, SafetyError
from .paths import expand_path


class WhisperCppBackend:
    def __init__(
        self,
        model_path: str | os.PathLike[str],
        whisper_binary: str | os.PathLike[str],
        *,
        ffmpeg_binary: str = "ffmpeg",
        runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    ) -> None:
        self.model_path = expand_path(model_path)
        self.whisper_binary = self._executable(whisper_binary, "whisper-cli")
        self.ffmpeg_binary = self._executable(ffmpeg_binary, "ffmpeg")
        if not self.model_path.is_file():
            raise BackendError(f"Whisper-mallitiedostoa ei löydy: {self.model_path}")
        self._runner = runner or subprocess.run

    @staticmethod
    def _executable(value: str | os.PathLike[str], name: str) -> str:
        text = str(value)
        resolved = shutil.which(text)
        if resolved is None:
            raise BackendError(f"Suoritettavaa tiedostoa ei löydy: {name} ({text})")
        return resolved

    def _run(self, arguments: list[str]) -> None:
        try:
            result = self._runner(arguments, capture_output=True, text=True, check=False)
        except OSError as error:
            raise BackendError(f"Paikallisen ohjelman käynnistäminen epäonnistui: {error}") from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "tuntematon virhe").strip()
            raise BackendError(f"Komennon suoritus epäonnistui: {detail}")

    def transcribe(
        self,
        input_path: str | os.PathLike[str],
        output_path: str | os.PathLike[str],
        *,
        language: str = "fi",
    ) -> str:
        source = expand_path(input_path)
        destination = expand_path(output_path)
        if not source.is_file() or source.is_symlink():
            raise SafetyError(f"Äänitiedostoa ei löydy tai se on symbolinen linkki: {source}")
        if destination.exists():
            raise SafetyError(f"Kohdetiedosto on jo olemassa: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="offline-ai-transcribe-") as temporary_directory:
            temporary = Path(temporary_directory)
            wav_path = temporary / "input.wav"
            transcript_prefix = temporary / "transcript"
            self._run(
                [
                    self.ffmpeg_binary,
                    "-nostdin",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(source),
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(wav_path),
                ]
            )
            self._run(
                [
                    self.whisper_binary,
                    "-m",
                    str(self.model_path),
                    "-f",
                    str(wav_path),
                    "-l",
                    language,
                    "-otxt",
                    "-of",
                    str(transcript_prefix),
                    "--no-prints",
                ]
            )
            transcript_path = transcript_prefix.with_suffix(".txt")
            if not transcript_path.is_file():
                raise BackendError("whisper-cli ei tuottanut tekstitiedostoa.")
            transcript = transcript_path.read_text(encoding="utf-8").strip()
        if not transcript:
            raise BackendError("Litterointi tuotti tyhjän tekstin.")
        destination.write_text(transcript + "\n", encoding="utf-8")
        return transcript
