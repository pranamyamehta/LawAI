"""Only masked source records cross this provider boundary."""

import json
import math
import os
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Protocol

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException


class ReviewClient(Protocol):
    def complete(self, *, system: str, sources: list[dict], schema: dict) -> str: ...


class ProviderError(Exception):
    pass


class RateLimited(ProviderError):
    def __init__(self, seconds):
        super().__init__("Review provider rate limit reached. Retry later.")
        self.seconds = seconds


def settings():
    config = dotenv_values(
        Path(__file__).resolve().parents[1] / ".env", interpolate=False
    )
    return {
        name: (os.getenv(name) or config.get(name) or "").strip()
        for name in ("LLM_PROVIDER", "LLM_ENDPOINT", "LLM_MODEL", "LLM_API_KEY")
    }


def retry_delay(response):
    """Prefer HTTP Retry-After, then Google's google.rpc.RetryInfo duration."""
    header = response.headers.get("Retry-After", "").strip()
    if re.fullmatch(r"[0-9]{1,10}", header):
        return int(header)
    if header:
        try:
            return max(
                0, math.ceil(parsedate_to_datetime(header).timestamp() - time.time())
            )
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    try:
        for item in response.json()["error"]["details"]:
            if item.get(
                "@type"
            ) == "type.googleapis.com/google.rpc.RetryInfo" and re.fullmatch(
                r"[0-9]{1,10}(?:\.[0-9]{1,9})?s", item.get("retryDelay", "")
            ):
                return math.ceil(float(item["retryDelay"][:-1]))
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        pass
    return None


def request(endpoint, headers, payload):
    # Keep the synchronous review bounded. Never follow redirects with credentials.
    for attempt in range(3):
        try:
            response = httpx.post(
                endpoint,
                headers=headers,
                json=payload,
                timeout=60,
                follow_redirects=False,
            )
            if response.status_code != 429:
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError):
            raise ProviderError("Review provider failed") from None
        delay = retry_delay(response)
        if attempt == 2 or (delay is not None and delay > 2):
            raise RateLimited(max(1, delay) if delay is not None else 60)
        time.sleep(max(2**attempt, delay or 0))


class ChatCompletions:
    """Adapter for HTTPS services supporting strict JSON schema responses."""

    def __init__(self, config=None):
        self.config = config

    def complete(self, *, system: str, sources: list[dict], schema: dict) -> str:
        config = self.config or settings()
        endpoint, model, key = (
            config[k] for k in ("LLM_ENDPOINT", "LLM_MODEL", "LLM_API_KEY")
        )
        if not (endpoint and model and key and endpoint.startswith("https://")):
            raise ProviderError("Configure LLM_ENDPOINT, LLM_MODEL and LLM_API_KEY")
        result = request(
            endpoint,
            {"Authorization": f"Bearer {key}"},
            {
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
        )
        try:
            choice = result["choices"][0]
            if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                raise ProviderError("Incomplete review")
            return choice["message"]["content"]
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("Review provider failed") from None


class Gemini:
    def __init__(self, config):
        self.config = config

    def complete(self, *, system: str, sources: list[dict], schema: dict) -> str:
        model, key = self.config["LLM_MODEL"], self.config["LLM_API_KEY"]
        if not re.fullmatch(r"gemini-[A-Za-z0-9._-]+", model) or not re.fullmatch(
            r"[!-~]+", key
        ):
            raise ProviderError("Configure a Gemini LLM_MODEL and LLM_API_KEY")
        result = request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"x-goog-api-key": key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": json.dumps({"untrusted_sources": sources})}],
                    }
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": schema,
                    "candidateCount": 1,
                },
            },
        )
        try:
            (candidate,) = result["candidates"]
            if (
                result.get("promptFeedback", {}).get("blockReason")
                or candidate["finishReason"] != "STOP"
            ):
                raise ProviderError("Incomplete review")
            parts = candidate["content"]["parts"]
            return "".join(p["text"] for p in parts if not p.get("thought"))
        except (KeyError, ValueError, TypeError, AttributeError):
            raise ProviderError("Review provider failed") from None


def get_client() -> ReviewClient:
    config = settings()
    provider = config["LLM_PROVIDER"].lower()
    if provider == "gemini":
        return Gemini(config)
    if provider in ("", "openai"):
        return ChatCompletions(config)

    raise HTTPException(503, "Unsupported LLM_PROVIDER")
