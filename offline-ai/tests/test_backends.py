from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from offline_ai.errors import SafetyError
from offline_ai.image import DiffusersImageBackend
from offline_ai.llm import LlamaCppBackend
from offline_ai.transcribe import WhisperCppBackend


class FakeChatLLM:
    def __init__(self) -> None:
        self.calls = []

    def create_chat_completion(self, **kwargs: object) -> dict[str, object]:
        self.calls.append(kwargs)
        return {"choices": [{"message": {"content": "  Paikallinen vastaus  "}}]}


class LLMTests(unittest.TestCase):
    def test_llm_uses_local_model_and_chat_messages(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            model = Path(temporary) / "model.gguf"
            model.write_bytes(b"model")
            chat = FakeChatLLM()
            captured = {}

            def factory(**kwargs: object) -> FakeChatLLM:
                captured.update(kwargs)
                return chat

            backend = LlamaCppBackend(model, threads=2, llm_factory=factory)
            answer = backend.generate("Hei", system="System", max_tokens=32)
            self.assertEqual(answer, "Paikallinen vastaus")
            self.assertEqual(captured["model_path"], str(model.resolve()))
            self.assertEqual(captured["n_threads"], 2)
            self.assertEqual(chat.calls[0]["messages"][0]["role"], "system")
            self.assertEqual(chat.calls[0]["max_tokens"], 32)
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")


class TranscriptionTests(unittest.TestCase):
    def test_transcription_uses_local_binaries_and_writes_text(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            model = root / "ggml-base.bin"
            model.write_bytes(b"model")
            audio = root / "audio.mp3"
            audio.write_bytes(b"audio")
            ffmpeg = root / "ffmpeg"
            whisper = root / "whisper-cli"
            for executable in (ffmpeg, whisper):
                executable.write_text("", encoding="utf-8")
                executable.chmod(0o755)
            calls = []

            def runner(arguments: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                calls.append(arguments)
                if arguments[0] == str(ffmpeg):
                    Path(arguments[-1]).write_bytes(b"wav")
                else:
                    prefix = Path(arguments[arguments.index("-of") + 1])
                    prefix.with_suffix(".txt").write_text("Hei maailma.", encoding="utf-8")
                return subprocess.CompletedProcess(arguments, 0, "", "")

            output = root / "transcript.txt"
            backend = WhisperCppBackend(model, whisper, ffmpeg_binary=str(ffmpeg), runner=runner)
            transcript = backend.transcribe(audio, output)
            self.assertEqual(transcript, "Hei maailma.")
            self.assertEqual(output.read_text(encoding="utf-8"), "Hei maailma.\n")
            self.assertEqual(len(calls), 2)
            self.assertIn("16000", calls[0])
            self.assertIn("fi", calls[1])


class FakeImage:
    def save(self, path: Path) -> None:
        path.write_bytes(b"png")


class FakePipeline:
    def __init__(self) -> None:
        self.calls = []

    def set_progress_bar_config(self, **kwargs: object) -> None:
        pass

    def __call__(self, **kwargs: object) -> SimpleNamespace:
        self.calls.append(kwargs)
        return SimpleNamespace(images=[FakeImage()])


class ImageTests(unittest.TestCase):
    def test_image_backend_uses_local_pipeline_and_saves_image(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            model = root / "model"
            model.mkdir()
            pipeline = FakePipeline()
            backend = DiffusersImageBackend(model, pipeline_factory=lambda path: pipeline)
            output = root / "image.png"
            backend.generate("pieni kuva", output, steps=1, width=256, height=256)
            self.assertEqual(output.read_bytes(), b"png")
            self.assertEqual(pipeline.calls[0]["num_inference_steps"], 1)
            self.assertEqual(os.environ["DIFFUSERS_OFFLINE"], "1")

    def test_image_backend_rejects_existing_output(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve()
            model = root / "model"
            model.mkdir()
            output = root / "image.png"
            output.write_bytes(b"old")
            backend = DiffusersImageBackend(model, pipeline_factory=lambda path: FakePipeline())
            with self.assertRaises(SafetyError):
                backend.generate("kuva", output)
            self.assertEqual(output.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
