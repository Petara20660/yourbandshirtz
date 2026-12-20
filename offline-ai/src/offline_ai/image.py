from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from .errors import BackendError, SafetyError
from .paths import expand_path


class DiffusersImageBackend:
    def __init__(
        self,
        model_path: str | os.PathLike[str],
        *,
        pipeline_factory: Callable[[Path], Any] | None = None,
    ) -> None:
        self.model_path = expand_path(model_path)
        if not self.model_path.is_dir():
            raise BackendError(f"Paikallista Diffusers-mallikansiota ei löydy: {self.model_path}")
        self._pipeline_factory = pipeline_factory
        self._pipeline: Any | None = None

    def _get_pipeline(self) -> Any:
        if self._pipeline is None:
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            os.environ["DIFFUSERS_OFFLINE"] = "1"
            factory = self._pipeline_factory
            if factory is None:
                try:
                    import torch
                    from diffusers import StableDiffusionPipeline
                except ImportError as error:
                    raise BackendError(
                        "Kuvamoduulin riippuvuudet puuttuvat. Asenna kokeellinen tuki: pip install -e '.[image]'"
                    ) from error

                def factory(model_path: Path) -> Any:
                    pipeline = StableDiffusionPipeline.from_pretrained(
                        str(model_path),
                        local_files_only=True,
                        torch_dtype=torch.float32,
                    )
                    return pipeline.to("cpu")

            try:
                self._pipeline = factory(self.model_path)
            except Exception as error:
                raise BackendError(f"Paikallisen kuvageneraattorin avaaminen epäonnistui: {error}") from error
        return self._pipeline

    def generate(
        self,
        prompt: str,
        output_path: str | os.PathLike[str],
        *,
        steps: int = 1,
        width: int = 256,
        height: int = 256,
        guidance_scale: float = 0.0,
    ) -> Path:
        if not prompt.strip():
            raise BackendError("Kuvakehote ei voi olla tyhjä.")
        if not 1 <= steps <= 4:
            raise BackendError("Kevyen CPU-tilan askelmäärän on oltava välillä 1–4.")
        if not 64 <= width <= 512 or not 64 <= height <= 512:
            raise BackendError("Kuvan sivun on oltava välillä 64–512 pikseliä.")
        if width % 8 or height % 8:
            raise BackendError("Kuvan mittojen on oltava jaollisia kahdeksalla.")
        destination = expand_path(output_path)
        if destination.exists():
            raise SafetyError(f"Kohdetiedosto on jo olemassa: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            pipeline = self._get_pipeline()
            if hasattr(pipeline, "set_progress_bar_config"):
                pipeline.set_progress_bar_config(disable=True)
            result = pipeline(
                prompt=prompt,
                num_inference_steps=steps,
                guidance_scale=guidance_scale,
                width=width,
                height=height,
            )
            result.images[0].save(destination)
        except (BackendError, SafetyError):
            raise
        except Exception as error:
            raise BackendError(f"Paikallinen kuvagenerointi epäonnistui: {error}") from error
        if not destination.is_file():
            raise BackendError("Kuvageneraattori ei tallentanut kuvaa.")
        return destination
