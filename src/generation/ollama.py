"""Minimal Ollama HTTP provider without API keys or external client dependencies."""

from __future__ import annotations

import json
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OllamaError(RuntimeError):
    """Raised when local Ollama cannot provide a valid generation."""


class OllamaTimeoutError(OllamaError):
    """Generation exceeded its time budget."""


class OllamaProvider:
    provider_name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_seconds: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate(self, prompt: str, *, deadline: float | None = None) -> str:
        payload = json.dumps({"model": self.model, "prompt": prompt, "stream": False}).encode()
        request = Request(
            f"{self.base_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        timeout = self.timeout_seconds if deadline is None else min(
            self.timeout_seconds, deadline - perf_counter()
        )
        if timeout <= 0:
            raise OllamaTimeoutError("Answer request timed out before generation")
        try:
            with urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode())
        except HTTPError as error:
            message = (
                "configured model is unavailable" if error.code == 404 else "Ollama request failed"
            )
            raise OllamaError(message) from error
        except TimeoutError as error:
            raise OllamaTimeoutError("Ollama generation timed out") from error
        except URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise OllamaTimeoutError("Ollama generation timed out") from error
            raise OllamaError("Ollama is unavailable") from error
        except ValueError as error:
            raise OllamaError("Ollama returned an invalid response") from error
        if deadline is not None and perf_counter() >= deadline:
            raise OllamaTimeoutError("Answer request timed out during generation")
        answer = data.get("response") if isinstance(data, dict) else None
        if not isinstance(answer, str) or not answer.strip():
            raise OllamaError("Ollama returned an empty response")
        return answer.strip()
