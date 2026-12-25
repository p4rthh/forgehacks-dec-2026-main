"""The official sources the agent may cite: only passages already stored in this repo.

With ``SAMEDEAL_SOURCES_DATASET_ID`` set, Adaption's hosted file search picks the
passages; plain code keeps only those that appear word for word in the local
source. Otherwise, or if the search fails, a local word-overlap lookup is used.

Upload the passages once with: ``python -m case_agent.sources upload``
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import time
from typing import Callable, TypedDict
import urllib.request

from agent_guard import Sealed
from engine.corridor_rules import load_rules
from engine.warnings import INDICATOR_SOURCES
from reader.adapters import DEFAULT_ADAPTION_BASE_URL

# Which warning each kind of corridor rule is about. Wage and fee-cap rules support none.
RULE_INDICATORS = {
    "employer_pays_fees": "debt_bondage",
    "passport_not_retained": "retention_of_identity_documents",
}
SEARCH_MODEL = "qwen4-35b-a3b"
DATASET_ENV = "SAMEDEAL_SOURCES_DATASET_ID"
MAX_RESULTS = 3
MAX_REPLY_BYTES = 1_000_000
MAX_FOUND = 20  # passages read from one hosted search


class Passage(TypedDict):
    source_id: str
    title: str
    url: str
    quote: str
    country: str | None  # None means it applies to every country
    facts: list[str]  # facts a corridor rule covers
    indicator: str | None  # the warning it can support; None for wage and fee-cap rules


# A search takes the query and returns the text of each passage the service found.
Search = Callable[[str], list[str]]


def passages() -> list[Passage]:
    found: list[Passage] = [
        {"source_id": f"ilo:{name}", "title": source["title"], "url": source["url"],
         "quote": source["quote"], "country": None, "facts": [], "indicator": name}
        for name, source in INDICATOR_SOURCES.items()
    ]
    found += [
        {"source_id": f"rule:{rule['id']}", "title": rule["source"]["title"], "url": rule["source"]["url"],
         "quote": rule["source"]["quote"], "country": rule["country"], "facts": list(rule["facts"]),
         "indicator": RULE_INDICATORS.get(rule["limit"]["type"])}
        for rule in load_rules()
    ]
    return found


def covers(passage: Passage, fact: str, indicator: str | None, country: str) -> bool:
    """Whether this passage may be cited for a warning about this fact in this country."""
    if indicator is None or passage["indicator"] != indicator:
        return False
    if passage["country"] is None:  # an ILO indicator passage
        return True
    return passage["country"] in ("IN", country) and fact in passage["facts"]


def _words(text: str) -> set[str]:
    return {word.removesuffix("s") for word in re.findall(r"[a-z]{3,}", text.casefold())}


def local_search(query: str, pool: list[Passage]) -> list[Passage]:
    wanted = _words(query)
    scored = [
        (len(wanted & _words(" ".join([p["title"], p["quote"], *p["facts"], p["indicator"] or ""]).replace("_", " "))), i, p)
        for i, p in enumerate(pool)
    ]
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [p for score, _, p in scored[:MAX_RESULTS] if score]


def look_up(query: str, country: str, search: Search | None = None) -> tuple[list[Passage], str]:
    """Return passages for this country and which lookup found them."""
    pool = [p for p in passages() if p["country"] in (None, "IN", country)]
    if search is not None:
        try:
            texts = search(query[:300])
            found: list[Passage] = []
            for text in texts:
                found += [p for p in pool if p["quote"] in text and p not in found]
        except Exception:
            found = []  # any service failure falls back to the local lookup
        if found:
            return found[:MAX_RESULTS], "adaption_file_search"
    return local_search(query, pool), "local"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to whatever address the reply names."""

    def redirect_request(self, *args, **kwargs) -> None:
        return None


def open_fixed(request: urllib.request.Request, timeout: float):
    """Open a request to an address written in code: HTTPS only, no redirects."""
    if not request.full_url.startswith("https://"):
        raise ValueError("only HTTPS addresses are opened")
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def _call(method: str, path: str, key: str, payload: dict | None = None, timeout: float = 60) -> dict:
    request = urllib.request.Request(
        DEFAULT_ADAPTION_BASE_URL + path, method=method,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with open_fixed(request, timeout) as response:
        body = response.read(MAX_REPLY_BYTES + 1)
    if len(body) > MAX_REPLY_BYTES:
        raise ValueError("the reply was too large")
    return json.loads(body or b"{}")


def adaption_search(dataset_id: str, key: str, timeout: float = 20) -> Search:
    """Hosted file search. The model's written answer is ignored; only found passages are used."""
    def search(query: str) -> list[str]:
        answer = _call("POST", "/responses", key, {
            "model": SEARCH_MODEL,
            "input": f"Find the passage about: {query}",
            "reasoning": {"effort": "none"},
            "tools": [{"type": "file_search", "dataset_ids": [dataset_id]}],
            "max_tool_calls": 1,
            # A much lower cap stops the reply before the search call is made.
            "max_output_tokens": 400,
        }, timeout=timeout)
        return [
            result["text"]
            for item in answer.get("output", []) if item.get("type") == "file_search_call"
            for result in item.get("results") or [] if isinstance(result.get("text"), str)
        ][:MAX_FOUND]
    return Sealed(search)


def search_from_env() -> Search | None:
    dataset_id, key = os.environ.get(DATASET_ENV), os.environ.get("ADAPTION_API_KEY")
    return adaption_search(dataset_id, key) if dataset_id and key else None


def upload(key: str) -> str:
    """Upload the public passages as a dataset and index it. Returns the dataset id."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["source_id", "passage"])
    writer.writerows((p["source_id"], f"{p['title']}. {p['quote']}") for p in passages())
    body = buffer.getvalue().encode()

    created = _call("POST", "/datasets", key, {"source": {
        "name": "samedeal-official-sources.csv", "file_format": "csv", "processing_mode": "raw",
        "column_mapping": {"prompt": "source_id", "completion": "passage"},
    }})
    dataset_id, target = created["dataset_id"], created["upload_instructions"]
    with open_fixed(urllib.request.Request(target["url"], data=body, method=target["method"]), 60):
        pass
    _call("POST", f"/datasets/{dataset_id}/upload/complete", key, {"file_size_bytes": len(body)})

    def wait(path: str) -> None:
        for _ in range(40):
            status = _call("GET", path, key).get("status")
            if status == "succeeded":
                return
            if status not in ("pending", "processing", "running", "preprocessing"):
                raise RuntimeError(f"upload stopped with status {status}")
            time.sleep(6)
        raise RuntimeError("upload did not finish in time")

    wait(f"/datasets/{dataset_id}/status")
    # The stored column is named original_completion, not the CSV header.
    _call("POST", f"/datasets/{dataset_id}/retrieval-index", key, {"text_columns": ["original_completion"]})
    wait(f"/datasets/{dataset_id}/retrieval-index")
    return dataset_id


if __name__ == "__main__":
    if sys.argv[1:] != ["upload"]:
        sys.exit("usage: python -m case_agent.sources upload")
    print(f"{DATASET_ENV}={upload(os.environ['ADAPTION_API_KEY'])}")
