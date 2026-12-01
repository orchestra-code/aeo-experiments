"""Experiment 012 Claude arm registry. Every arm is 009's ``opus55_plain``
request (``arms.build_params``, imported unchanged) with one documented edit.

| arm                 | part | edit to opus55_plain                                         |
|---------------------|------|--------------------------------------------------------------|
| opus55_plain        | A, B | none (search on; the Part A Claude arm and B's search-on arm) |
| opus55_nosearch     | B    | ``tools`` removed                                             |
| c_none              | C    | ``tools`` removed (same request as opus55_nosearch)           |
| c_set_a             | C    | ``tools`` removed; set A documents before the prompt          |
| c_set_b             | C    | ``tools`` removed; set B documents before the prompt          |
| c_set_a_redacted    | C    | as c_set_a, target vendor redacted (names, aliases, domain    |
|                     |      | replaced, sentences naming it removed)                        |
| c_set_a_nameonly    | C    | as c_set_a, names/aliases/domain replaced only (robustness)   |

opus55_plain = ``claude-opus-5-5``, ``output_config.effort`` medium (thinking
cannot be disabled on Opus 5.5, so ``thinking`` is omitted), ``max_tokens``
16000, no system prompt, the raw prompt as the only user message, top-level
automatic caching, ``web_search_20250305`` with ``max_uses`` 10 and the
Pittsburgh ``user_location``.

Removing the tool also removes ``user_location``: it is a parameter of the
web_search tool, not of the request, so search-off arms carry no location at
all. Everything else (model, effort, max_tokens, no system prompt, top-level
cache_control) is byte-identical to opus55_plain.

Part C document arms. The user turn is the documents followed by the
unchanged prompt text. No system prompt, and no instruction to use only the
documents (the model's natural behavior is the object of study). Each
document is a ``document`` block with a plain-text source,
``citations: {enabled: true}`` (all or none, as the API requires), ``title``
= the page title and ``context`` = ``Source: <domain>``. The last document
carries an explicit 1-hour cache breakpoint, so run 1 of a set writes the
documents once and runs 2 to 4 (submitted after run 1 has ended) read them;
the top-level automatic 5-minute breakpoint then covers only the prompt tail
(a 1-hour marker before a 5-minute one is the allowed order).
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from datetime import date

import common12  # noqa: F401  (puts 009's harness on sys.path)
from arms import build_params as build_params_009  # 009, unchanged

BASE_ARM = "opus55_plain"
SEARCH_ARMS = ("opus55_plain",)
NOSEARCH_ARMS = ("opus55_nosearch", "c_none")
DOC_ARMS = ("c_set_a", "c_set_b", "c_set_a_redacted", "c_set_a_nameonly")
ARMS = SEARCH_ARMS + NOSEARCH_ARMS + DOC_ARMS

#: Which document set each doc arm reads (docsets.py writes them).
DOCSET_OF = {"c_set_a": "set_a", "c_set_b": "set_b",
             "c_set_a_redacted": "set_a_redacted", "c_set_a_nameonly": "set_a_nameonly"}

DOC_CACHE = {"type": "ephemeral", "ttl": "1h"}


@dataclass(frozen=True)
class Doc:
    title: str
    domain: str
    text: str


def document_block(doc: Doc) -> dict:
    return {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": doc.text},
        "title": doc.title[:500] or doc.domain,
        "context": f"Source: {doc.domain}",
        "citations": {"enabled": True},
    }


def build_params(arm: str, prompt_text: str, run_date: date, user_location: dict | None,
                 docs: list[Doc] | None = None) -> dict:
    if arm not in ARMS:
        raise ValueError(f"unknown 012 arm {arm!r}")
    if arm in SEARCH_ARMS:
        return build_params_009(BASE_ARM, prompt_text, run_date, None, user_location)
    params = build_params_009(BASE_ARM, prompt_text, run_date, None, None)
    params.pop("tools")
    if arm in NOSEARCH_ARMS:
        if docs:
            raise ValueError(f"{arm} takes no documents")
        return params
    if not docs:
        raise ValueError(f"{arm} needs documents")
    blocks = [document_block(d) for d in docs]
    blocks[-1]["cache_control"] = dict(DOC_CACHE)
    params["messages"] = [{"role": "user",
                           "content": blocks + [{"type": "text", "text": prompt_text}]}]
    return params


def request_sha(params: dict) -> str:
    return common12.sha256(json.dumps(params, sort_keys=True, ensure_ascii=False))


def strip_docs(params: dict) -> dict:
    """Params without prompt or document text (safe to store as metadata)."""
    p = copy.deepcopy(params)
    p.pop("messages", None)
    return p
