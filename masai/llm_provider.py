"""
Modular LLM provider layer.
=================================================================
The rest of the app talks to this layer, never to OpenAI directly. To switch
providers (Anthropic, Gemini, a local model), add a class implementing
`chat_json()` and `embed()` and point `get_provider()` at it — no other file
changes. Prompts live in skills/*.md (centralised); models/params live here.

Guardrails implemented here:
- Deterministic-where-possible: callers pass low temperatures.
- Error handling: every call retries ONCE automatically; on a second failure a
  user-friendly RuntimeError is raised (internal details are not surfaced).
- JSON-only responses for structured agents.
"""

import json
import time


class LLMProvider:
    """Interface every provider must implement."""

    def chat_json(self, system, user, temperature=0.1, max_tokens=1500):
        raise NotImplementedError

    def embed(self, texts):
        raise NotImplementedError


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key, chat_model="gpt-4o", embed_model="text-embedding-3-small"):
        from openai import OpenAI
        self.client = OpenAI(api_key=api_key)
        self.chat_model = chat_model
        self.embed_model = embed_model
        self._key = api_key

    def chat_json(self, system, user, temperature=0.1, max_tokens=1500):
        last_err = None
        for attempt in range(2):  # initial try + one automatic retry
            try:
                resp = self.client.chat.completions.create(
                    model=self.chat_model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                )
                return json.loads(resp.choices[0].message.content.strip())
            except Exception as e:  # noqa: BLE001 - we deliberately retry on any error
                last_err = e
                if attempt == 0:
                    time.sleep(0.8)
        # Log internally, surface a friendly message (no internal details).
        print(f"[LLM ERROR] chat_json failed after retry: {last_err}")
        raise RuntimeError(
            "The AI service is temporarily unavailable. Your data is safe — "
            "please try again."
        )

    def embed(self, texts, batch_size=100):
        if not texts:
            return []
        out = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            last_err = None
            for attempt in range(2):
                try:
                    resp = self.client.embeddings.create(input=batch, model=self.embed_model)
                    out.extend([d.embedding for d in resp.data])
                    break
                except Exception as e:  # noqa: BLE001
                    last_err = e
                    if attempt == 0:
                        time.sleep(0.8)
            else:
                print(f"[LLM ERROR] embed failed after retry: {last_err}")
                raise RuntimeError(
                    "The AI service is temporarily unavailable. Your data is safe — "
                    "please try again."
                )
        return out


# Provider singleton (rebuilt only if the API key changes).
_provider = None


def get_provider(api_key):
    global _provider
    if _provider is None or getattr(_provider, "_key", None) != api_key:
        _provider = OpenAIProvider(api_key)
    return _provider
