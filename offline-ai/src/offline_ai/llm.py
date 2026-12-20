from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from .errors import BackendError
from .paths import expand_path


class LlamaCppBackend:
    def __init__(
        self,
        model_path: str | os.PathLike[str],
        *,
        context_size: int = 2048,
        threads: int = 4,
        llm_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.model_path = expand_path(model_path)
        if not self.model_path.is_file():
            raise BackendError(f"LLM-mallitiedostoa ei löydy: {self.model_path}")
        if context_size < 256:
            raise BackendError("Kontekstin koon on oltava vähintään 256.")
        if threads < 1:
            raise BackendError("Säikeiden määrän on oltava vähintään 1.")
        self.context_size = context_size
        self.threads = threads
        self._llm_factory = llm_factory
        self._llm: Any | None = None

    def _get_llm(self) -> Any:
        if self._llm is None:
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            factory = self._llm_factory
            if factory is None:
                try:
                    from llama_cpp import Llama
                except ImportError as error:
                    raise BackendError(
                        "LLM-moduuli puuttuu. Asenna valinnainen riippuvuus: pip install -e '.[llm]'"
                    ) from error
                factory = Llama
            try:
                self._llm = factory(
                    model_path=str(self.model_path),
                    n_ctx=self.context_size,
                    n_threads=self.threads,
                    verbose=False,
                )
            except Exception as error:
                raise BackendError(f"Paikallisen LLM-mallin avaaminen epäonnistui: {error}") from error
        return self._llm

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 512,
        temperature: float = 0.2,
    ) -> str:
        if not prompt.strip():
            raise BackendError("Kehote ei voi olla tyhjä.")
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        try:
            result = self._get_llm().create_chat_completion(
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            return result["choices"][0]["message"]["content"].strip()
        except BackendError:
            raise
        except Exception as error:
            raise BackendError(f"Paikallinen tekstin generointi epäonnistui: {error}") from error
