---
name: claude-inference
description: Use this to write code to call an LLM using the Anthropic Python SDK with the Claude Opus 5.5 model and Structured Outputs
---

# Calling an LLM via the Claude API

These instructions allow you to write code to call Claude Opus 5.5 directly through the Claude API.
This method uses the official `anthropic` Python SDK.

## Setup

The ANTHROPIC_API_KEY must be set in the .env file and loaded in as an environment variable.
The SDK reads it automatically, so `Anthropic()` needs no arguments.

The uv project must include anthropic and pydantic.
`uv add anthropic pydantic`

## Code snippets

Use code like these examples in order to call Claude.

### Imports and constants

```python
from anthropic import Anthropic

client = Anthropic()
MODEL = "claude-opus-5-5"
# Opus 5.5 always thinks; "low" effort keeps chat replies fast and cheap
OUTPUT_CONFIG = {"effort": "low"}
# If Claude declines a request, the server retries it on a suitable fallback model
FALLBACK_BETAS = ["server-side-fallback-2026-07-01"]
```

### Code to call Claude for a text response

```python
response = client.beta.messages.create(
    model=MODEL,
    max_tokens=16000,
    system=system_prompt,
    messages=messages,
    output_config=OUTPUT_CONFIG,
    betas=FALLBACK_BETAS,
    fallbacks="default",
)
if response.stop_reason == "refusal":
    result = "Sorry, I can't help with that request."
else:
    result = "".join(block.text for block in response.content if block.type == "text")
```

### Code to call Claude for a Structured Outputs response

```python
response = client.beta.messages.parse(
    model=MODEL,
    max_tokens=16000,
    system=system_prompt,
    messages=messages,
    output_format=MyBaseModelSubclass,
    output_config=OUTPUT_CONFIG,
    betas=FALLBACK_BETAS,
    fallbacks="default",
)
if response.stop_reason == "refusal":
    ...  # handle gracefully: return a polite message, execute no actions
else:
    result_as_object = response.parsed_output  # already a MyBaseModelSubclass instance
```

## Notes

- The system prompt goes in the top-level `system` argument, not as a message with role "system" at the start of `messages`.
- `messages` alternate `{"role": "user", ...}` and `{"role": "assistant", ...}`. Do not end with a pre-filled assistant message (Opus 5.5 rejects it).
- Do not pass `temperature`, `top_p`, `top_k` or `thinking={"type": "disabled"}`: Opus 5.5 rejects them. Use `effort` to control speed.
- Always check `stop_reason` before reading the content.
