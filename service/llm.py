"""The one place that talks to Claude. Everything else asks for text or a typed object.

Keeping model name, token accounting and failure handling here means the rest of the code
never sees an SDK type, and swapping models is a one-line change.
"""

from functools import lru_cache

import anthropic
from pydantic import BaseModel, ValidationError

MODEL = "claude-opus-5-6"
USD_PER_INPUT_TOKEN = 4.00 / 1_000_000
USD_PER_OUTPUT_TOKEN = 20.00 / 1_000_000


class LLMError(Exception):
    """No usable output. Callers must fail closed: never turn this into an answer."""


class Usage(BaseModel):
    """Summed over every call made for one question. n8n logs it to `runs` in Phase 5."""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, usage):
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.cost_usd = round(self.input_tokens * USD_PER_INPUT_TOKEN
                              + self.output_tokens * USD_PER_OUTPUT_TOKEN, 6)


@lru_cache(maxsize=1)
def client() -> anthropic.Anthropic:
    return anthropic.Anthropic(timeout=120)   # reads ANTHROPIC_API_KEY; retries 429s and 5xx itself


def ask_structured(system: str, content: list[dict], schema: type[BaseModel], usage: Usage) -> BaseModel:
    """A decision, returned as a validated object. Low effort: these are simple judgements."""
    try:
        response = client().messages.parse(
            model=MODEL, max_tokens=4000, system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": "low"}, output_format=schema)
    except ValidationError as e:   # output cut off or malformed
        raise LLMError(f"output did not match {schema.__name__}") from e
    usage.add(response.usage)
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise LLMError(f"no usable {schema.__name__}: {response.stop_reason}")
    return response.parsed_output


def ask_cited(system: str, content: list[dict], usage: Usage) -> list:
    """Prose with citations. Returns the text blocks; each may carry `.citations`.

    Separate from ask_structured because the API can't combine citations with structured output.
    """
    response = client().messages.create(
        model=MODEL, max_tokens=16000, system=system,
        messages=[{"role": "user", "content": content}],
        output_config={"effort": "medium"})
    usage.add(response.usage)
    if response.stop_reason != "end_turn":   # refusal, or truncated: half an answer is not an answer
        raise LLMError(f"no usable answer: {response.stop_reason}")
    return [b for b in response.content if b.type == "text"]
