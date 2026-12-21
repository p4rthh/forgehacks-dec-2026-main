"""CLI entry point for running SameDeal document reading from the command line."""

from __future__ import annotations

import argparse
import json
import sys

from reader.adapters import (
    DEFAULT_ADAPTION_BASE_URL,
    AnthropicVisionAdapter,
    GeminiVisionAdapter,
    ModelAdapter,
    OpenAICompatibleVisionAdapter,
)
from reader.pipeline import DocumentReaderPipeline


def _build_adapter(spec: str, *, reasoning_effort: str | None = None) -> ModelAdapter:
    if ":" not in spec:
        raise ValueError(f"Adapter spec must be '<provider>:<model_id>', got {spec!r}")
    provider, model_id = spec.split(":", 1)
    provider = provider.lower().strip()
    if provider == "gemini":
        return GeminiVisionAdapter(model_id=model_id)
    if provider == "claude":
        return AnthropicVisionAdapter(model_id=model_id)
    if provider == "adaption":
        return OpenAICompatibleVisionAdapter(
            model_id=model_id,
            family="adaption",
            base_url=DEFAULT_ADAPTION_BASE_URL,
            api_key_env="ADAPTION_API_KEY",
            reasoning_effort=reasoning_effort,
        )
    if provider == "openai":
        return OpenAICompatibleVisionAdapter(
            model_id=model_id,
            family="openai",
            base_url="https://api.openai.com/v1",
            api_key_env="OPENAI_API_KEY",
        )
    raise ValueError(f"Unknown provider {provider!r}; expected gemini, claude, adaption, or openai.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read a contract or promise document with dual-model verification.")
    parser.add_argument("path", help="Path to a contract image or PDF.")
    parser.add_argument("--lang", default="ar", help="Document language hint (ar, en, hi).")
    parser.add_argument("--model-a", default="gemini:gemini-3.8-flash", help="Direct-original model (<provider>:<id>).")
    parser.add_argument("--model-b", default="claude:claude-sonnet-5-5", help="Via-English model (<provider>:<id>).")
    parser.add_argument(
        "--reasoning-effort",
        default=None,
        help="Optional reasoning_effort setting forwarded to Adaption adapters (e.g. 'none').",
    )
    args = parser.parse_args(argv)

    pipeline = DocumentReaderPipeline(
        adapter_a=_build_adapter(args.model_a, reasoning_effort=args.reasoning_effort),
        adapter_b=_build_adapter(args.model_b, reasoning_effort=args.reasoning_effort),
    )
    result = pipeline.read(args.path, language_hint=args.lang)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
