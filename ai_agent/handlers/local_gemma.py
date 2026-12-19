"""Local Gemma client for one Ollama container."""

import requests

from handlers.thinking_monitor import infer_engine_key, thinking_monitor


class LocalGemma:
    """Calls a single Ollama server that hosts one Gemma model."""

    def __init__(self, base_url: str, model: str, engine_key: str = None):
        self.base_url = (base_url or "").rstrip("/")
        self.model = model or ""
        self.engine_key = engine_key or infer_engine_key(self.base_url)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        json_mode: bool = False,
        max_tokens: int = None,
        top_p: float = None,
        top_k: int = None,
        timeout: int = 300,
        track_in_monitor: bool = True,
    ) -> str:
        if not self.configured:
            raise RuntimeError("Local Gemma URL is not configured")

        options = {"temperature": temperature}
        if max_tokens:
            options["num_predict"] = max_tokens
        if top_p is not None:
            options["top_p"] = top_p
        if top_k is not None:
            options["top_k"] = top_k

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": options,
        }
        if json_mode:
            payload["format"] = "json"

        def _do_post() -> str:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            return (response.json().get("response") or "").strip()

        if track_in_monitor:
            with thinking_monitor.track_llm_call(
                self.engine_key, self.model, self.base_url, len(prompt or "")
            ):
                return _do_post()
        return _do_post()

    def chat(
        self,
        messages: list,
        temperature: float = 0.7,
        max_tokens: int = None,
        top_p: float = None,
        top_k: int = None,
        repeat_penalty: float = None,
    ) -> str:
        if not self.configured:
            raise RuntimeError("Local Gemma URL is not configured")

        options = {"temperature": temperature}
        if max_tokens:
            options["num_predict"] = max_tokens
        if top_p is not None:
            options["top_p"] = top_p
        if top_k is not None:
            options["top_k"] = top_k
        if repeat_penalty is not None:
            options["repeat_penalty"] = repeat_penalty

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": options,
        }
        prompt_chars = sum(len(str(m.get("content", ""))) for m in messages)

        with thinking_monitor.track_llm_call(
            self.engine_key, self.model, self.base_url, prompt_chars
        ):
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=300,
            )
            response.raise_for_status()
            return ((response.json().get("message") or {}).get("content") or "").strip()
