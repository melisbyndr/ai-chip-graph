"""Structured calls to any OpenAI-compatible server: Groq, Ollama, vLLM."""
from __future__ import annotations

import json
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

GROQ = "https://api.groq.com/openai/v1"


class Client:
    def __init__(self, model: str | None = None, base_url: str | None = None, key: str | None = None, retries: int = 6):
        self.model = model or os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
        self.url = (base_url or os.getenv("LLM_BASE_URL", GROQ)).rstrip("/") + "/chat/completions"
        self.key = key or os.getenv("LLM_API_KEY", "")
        self.retries, self.tokens, self.calls = retries, 0, 0

    @property
    def needs_key(self) -> bool:
        """Groq refuses every request without a key. A local server needs none."""
        return self.url.startswith(GROQ) and not self.key

    def ask(self, system: str, user, schema, max_tokens: int = 4000, effort: str = ""):
        """Return a validated `schema` object. Raises ValueError when the model gives no valid answer."""
        content = user if isinstance(user, str) else json.dumps(user, ensure_ascii=False)
        body = {"model": self.model, "temperature": 0, "seed": 7, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": schema.__name__.lower(), "strict": True, "schema": schema.model_json_schema()}}}
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = effort or os.getenv("LLM_REASONING", "low")
        elif os.getenv("LLM_REASONING"):
            body["reasoning_effort"] = os.environ["LLM_REASONING"]
        headers = {"Content-Type": "application/json", "User-Agent": "newsgraph/0.1"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        invalid = 0
        for attempt in range(self.retries):
            try:
                with urlopen(Request(self.url, json.dumps(body).encode(), headers), timeout=600) as response:
                    reply = json.load(response)
            except HTTPError as error:
                if error.code not in (400, 429, 500, 502, 503) or attempt == self.retries - 1:
                    raise ValueError(f"http_{error.code}") from error
                if error.code == 400:  # Groq refuses its own output when it is not valid JSON.
                    invalid += 1
                    if invalid > 3:
                        raise ValueError("invalid_json") from error
                    body.update(seed=7 + invalid, temperature=0.4)  # The same request would fail the same way.
                time.sleep(min(90, float(error.headers.get("retry-after") or 2 ** attempt)))
                continue
            self.calls += 1
            self.tokens += (reply.get("usage") or {}).get("total_tokens", 0)
            choice = reply["choices"][0]
            if choice.get("finish_reason") == "length":
                if effort:  # Long thinking ran out of room. A quick answer is better than none.
                    return self.ask(system, user, schema, max_tokens)
                if body["seed"] == 7:  # Usually the model repeating itself. Another seed breaks the loop.
                    body.update(seed=8, temperature=0.4)
                    continue
                raise ValueError("output_truncated")
            return schema.model_validate_json(choice["message"]["content"])
        raise ValueError("no_answer")
