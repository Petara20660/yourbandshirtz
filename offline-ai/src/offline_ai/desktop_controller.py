from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Sequence

from .config import Config, default_config_path
from .organizer import CONFIRMATION, LogRecord, Organizer
from .paths import expand_path


class DesktopError(Exception):
    pass


class DesktopController:
    def __init__(
        self,
        config_path: str | os.PathLike[str] | None = None,
        *,
        python_executable: str | os.PathLike[str] | None = None,
    ) -> None:
        self.config_path = expand_path(config_path or default_config_path())
        self.python_executable = str(python_executable or sys.executable)
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None

    def _environment(self) -> dict[str, str]:
        environment = os.environ.copy()
        environment["OFFLINE_AI_CONFIG"] = str(self.config_path)
        environment["HF_HUB_OFFLINE"] = "1"
        environment["TRANSFORMERS_OFFLINE"] = "1"
        environment["DIFFUSERS_OFFLINE"] = "1"
        environment["PYTHONUNBUFFERED"] = "1"
        package_root = str(Path(__file__).resolve().parent.parent)
        existing_pythonpath = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = package_root + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
        return environment

    def run(self, arguments: Sequence[str], *, input_text: str | None = None) -> str:
        command = [
            self.python_executable,
            "-m",
            "offline_ai",
            "--config",
            str(self.config_path),
            *arguments,
        ]
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                raise DesktopError("Toinen toiminto on jo käynnissä. Odota sen valmistumista tai peruuta se.")
            try:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=self._environment(),
                    start_new_session=os.name == "posix",
                )
            except OSError as error:
                raise DesktopError(f"Työpöytäkomennon käynnistäminen epäonnistui: {error}") from error
            self._process = process
        try:
            stdout, stderr = process.communicate(input=input_text)
        finally:
            with self._lock:
                if self._process is process:
                    self._process = None
        if process.returncode != 0:
            detail = (stderr or stdout or "Tuntematon virhe").strip()
            raise DesktopError(detail)
        return stdout.strip()

    def cancel(self) -> bool:
        with self._lock:
            process = self._process
        if process is None or process.poll() is not None:
            return False
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
            return True
        except OSError as error:
            raise DesktopError(f"Toiminnon peruutus epäonnistui: {error}") from error

    def new_plan_path(self) -> Path:
        config = Config.load(self.config_path)
        return config.log_path.parent / "plans" / f"plan-{uuid.uuid4().hex}.json"

    @staticmethod
    def _require_confirmation(confirmation: str) -> None:
        if confirmation != CONFIRMATION:
            raise DesktopError(f"Kirjoita vahvistukseksi tasan {CONFIRMATION}.")

    def apply_plan(self, plan_path: str | os.PathLike[str], confirmation: str) -> str:
        self._require_confirmation(confirmation)
        return self.run(
            ["organize", "apply", "--plan", str(plan_path)],
            input_text=CONFIRMATION + "\n",
        )

    def preview_rollback(self, operation_id: str) -> tuple[LogRecord, ...]:
        config = Config.load(self.config_path)
        return Organizer(config).pending_rollback(operation_id)

    def rollback(self, operation_id: str, confirmation: str) -> str:
        self._require_confirmation(confirmation)
        return self.run(
            ["organize", "rollback", "--operation-id", operation_id],
            input_text=CONFIRMATION + "\n",
        )
