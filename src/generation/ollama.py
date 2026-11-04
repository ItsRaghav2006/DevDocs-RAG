"""Minimal Ollama HTTP provider without API keys or external client dependencies."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OllamaError(RuntimeError):
    """Raised when local Ollama cannot provide a valid generation."""


class OllamaProvider:
    def __init__(self, base_url: str, model: str, timeout_seconds: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate(self, prompt: str) -> str:
        payload = json.dumps({"model": self.model, "prompt": prompt, "stream": False}).encode()
        request = Request(
            f"{self.base_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode())
        except HTTPError as error:
            message = (
                "configured model is unavailable" if error.code == 404 else "Ollama request failed"
            )
            raise OllamaError(message) from error
        except (URLError, TimeoutError, json.JSONDecodeError) as error:
            raise OllamaError("Ollama is unavailable or returned an invalid response") from error
        answer = data.get("response") if isinstance(data, dict) else None
        if not isinstance(answer, str) or not answer.strip():
            raise OllamaError("Ollama returned an empty response")
        return answer.strip()
