"""Only masked source records cross this provider boundary."""

import json
import os
from pathlib import Path
from typing import Protocol

import httpx
from dotenv import dotenv_values


class ReviewClient(Protocol):
    def complete(self, *, system: str, sources: list[dict], schema: dict) -> str: ...


class ProviderError(Exception):
    pass


class ChatCompletions:
    """Adapter for HTTPS services supporting strict JSON schema responses."""

    def complete(self, *, system: str, sources: list[dict], schema: dict) -> str:
        config = dotenv_values(
            Path(__file__).resolve().parents[1] / ".env", interpolate=False
        )
        endpoint, model, key = (
            os.getenv(k) or config.get(k)
            for k in ("LLM_ENDPOINT", "LLM_MODEL", "LLM_API_KEY")
        )
        if not (endpoint and model and key and endpoint.startswith("https://")):
            raise ProviderError("Configure LLM_ENDPOINT, LLM_MODEL and LLM_API_KEY")
        try:
            response = httpx.post(
                endpoint,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {
                            "role": "user",
                            "content": json.dumps({"untrusted_sources": sources}),
                        },
                    ],
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "ldd_review",
                            "strict": True,
                            "schema": schema,
                        },
                    },
                },
                timeout=60,
                follow_redirects=False,
            )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                raise ProviderError("Incomplete review")
            return choice["message"]["content"]
        except (
            httpx.HTTPError,
            httpx.InvalidURL,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
        ):
            raise ProviderError("Review provider failed") from None


def get_client() -> ReviewClient:
    return ChatCompletions()
