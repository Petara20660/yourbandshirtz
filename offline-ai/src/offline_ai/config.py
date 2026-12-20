from __future__ import annotations

import json
import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigurationError
from .paths import expand_path

DEFAULT_CONFIG_PATH = Path("~/.config/offline-ai/config.toml")
DEFAULT_LOG_PATH = Path("~/.offline-ai/logs/file-operations.jsonl")


@dataclass(frozen=True)
class Config:
    allowed_roots: tuple[Path, ...] = ()
    log_path: Path = expand_path(DEFAULT_LOG_PATH)
    llm_model: Path | None = None
    whisper_model: Path | None = None
    whisper_binary: str | None = None
    ffmpeg_binary: str = "ffmpeg"
    image_model: Path | None = None

    @classmethod
    def load(cls, path: str | os.PathLike[str] | None = None) -> Config:
        config_path = expand_path(path or os.environ.get("OFFLINE_AI_CONFIG", DEFAULT_CONFIG_PATH))
        if not config_path.exists():
            return cls()
        try:
            with config_path.open("rb") as handle:
                data = tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError) as error:
            raise ConfigurationError(f"Config-tiedoston lukeminen epäonnistui: {error}") from error
        optional_paths = {
            key: expand_path(data[key]) if data.get(key) else None
            for key in ("llm_model", "whisper_model", "image_model")
        }
        return cls(
            allowed_roots=tuple(expand_path(root) for root in data.get("allowed_roots", [])),
            log_path=expand_path(data.get("log_path", DEFAULT_LOG_PATH)),
            llm_model=optional_paths["llm_model"],
            whisper_model=optional_paths["whisper_model"],
            whisper_binary=data.get("whisper_binary"),
            ffmpeg_binary=data.get("ffmpeg_binary", "ffmpeg"),
            image_model=optional_paths["image_model"],
        )


def default_config_path() -> Path:
    return expand_path(os.environ.get("OFFLINE_AI_CONFIG", DEFAULT_CONFIG_PATH))


def default_roots() -> tuple[Path, ...]:
    if sys.platform == "darwin":
        return (expand_path("/Users"), expand_path("/Volumes"))
    return (expand_path(Path.home()),)


def write_initial_config(path: Path, roots: tuple[Path, ...]) -> None:
    if path.exists():
        raise ConfigurationError(f"Config-tiedosto on jo olemassa: {path}")
    lines = [
        "allowed_roots = [" + ", ".join(json.dumps(str(root)) for root in roots) + "]",
        "log_path = " + json.dumps(str(expand_path(DEFAULT_LOG_PATH))),
        "llm_model = " + json.dumps(str(expand_path("~/.offline-ai/models/qwen2.5-1.5b-instruct-q4_k_m.gguf"))),
        "whisper_model = " + json.dumps(str(expand_path("~/.offline-ai/models/ggml-base.bin"))),
        "whisper_binary = " + json.dumps("/usr/local/bin/whisper-cli"),
        "ffmpeg_binary = " + json.dumps("/usr/local/bin/ffmpeg"),
        "image_model = " + json.dumps(str(expand_path("~/.offline-ai/models/sd-turbo"))),
        "",
    ]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines), encoding="utf-8")
    except OSError as error:
        raise ConfigurationError(f"Config-tiedoston kirjoittaminen epäonnistui: {error}") from error
