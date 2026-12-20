"""Server-side environment loader for backend API keys (never exposed to frontend)."""

from __future__ import annotations

import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_env_file(path: Path, target_var: str) -> str | None:
    if not path.is_file():
        return None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key.strip() != target_var:
            continue
        cleaned = val.strip().strip('"').strip("'")
        return cleaned or None
    return None


def get_backend_api_key(env_var: str, search_dirs: tuple[Path, ...] | None = None) -> str:
    """Resolve a backend-only API key from process env or local .env/.env.local files."""
    if env_var.startswith(("NEXT_PUBLIC_", "VITE_")):
        raise ValueError(f"Refusing client-exposed environment variable name: {env_var!r}")

    existing = os.environ.get(env_var, "").strip()
    if existing:
        return existing

    dirs = search_dirs or (Path.cwd(), _REPO_ROOT)
    for base in dirs:
        for filename in (".env.local", ".env"):
            found = _parse_env_file(base / filename, env_var)
            if found:
                return found

    raise RuntimeError(f"Missing backend API key for {env_var} in environment or local .env/.env.local")
