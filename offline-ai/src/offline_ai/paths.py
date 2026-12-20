from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import ConfigurationError, SafetyError

if TYPE_CHECKING:
    from .config import Config

PROTECTED_ROOTS = (
    "/System",
    "/Library",
    "/Applications",
    "/private",
    "/usr",
    "/bin",
    "/sbin",
    "/etc",
    "/var",
    "/dev",
    "/cores",
    "/opt",
)
PROTECTED_VOLUME_DIRECTORIES = {
    "System",
    "Library",
    "Applications",
    "private",
    "usr",
    "bin",
    "sbin",
    "etc",
    "var",
    "dev",
    "cores",
}
SKIP_DIRECTORY_NAMES = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
}
PROJECT_MARKERS = {
    ".git",
    ".hg",
    ".svn",
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "Podfile",
}


def absolute_path(value: str | os.PathLike[str]) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(str(value)))
    return Path(os.path.abspath(expanded))


def expand_path(value: str | os.PathLike[str]) -> Path:
    return absolute_path(value).resolve(strict=False)


def is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_protected(value: str | os.PathLike[str]) -> bool:
    path = expand_path(value)
    for root in PROTECTED_ROOTS:
        protected = expand_path(root)
        if is_within(path, protected):
            return True
    parts = path.parts
    if len(parts) >= 4 and parts[0] == "/" and parts[1] == "Users" and parts[3] == "Library":
        return True
    if len(parts) >= 4 and parts[0] == "/" and parts[1] == "Volumes":
        if parts[3] in PROTECTED_VOLUME_DIRECTORIES:
            return True
    return False


def ensure_allowed(
    value: str | os.PathLike[str],
    config: Config,
    *,
    must_exist: bool = False,
) -> Path:
    raw_path = Path(os.path.expandvars(os.path.expanduser(str(value))))
    if raw_path.is_symlink():
        raise SafetyError(f"Symboliseen linkkiin ei saa koskea: {raw_path}")
    path = expand_path(raw_path)
    if is_protected(path):
        raise SafetyError(f"Suojattuun macOS-sijaintiin ei saa koskea: {path}")
    if not config.allowed_roots:
        raise ConfigurationError("allowed_roots on tyhjä. Luo config-tiedosto offline-ai init -komennolla.")
    if not any(is_within(path, root) for root in config.allowed_roots):
        raise SafetyError(f"Polku ei ole sallittujen juurien sisällä: {path}")
    if must_exist and not path.exists():
        raise SafetyError(f"Polkua ei ole olemassa: {path}")
    return path


def ensure_separate_trees(source: Path, destination: Path) -> None:
    if is_within(source, destination) or is_within(destination, source):
        raise SafetyError("Lähteen ja kohteen on oltava erillisiä hakemistopuita.")
