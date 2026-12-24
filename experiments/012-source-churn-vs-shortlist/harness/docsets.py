"""Experiment 012 Part C: document sets, fetching, length cap, targets, redaction.

Subcommands (run in order; all output under the gitignored ``data/raw/<phase>/``,
``pilot`` by default, ``study`` with ``EXP012_PHASE=study``; ``--docsets-dir`` and
``--pages-dir`` redirect the plan/sets and newly fetched pages):

``plan``  For each prompt, the two Part A Claude runs (``opus55_plain``) with
          the lowest third-party overlap: pooled Dice on third-party domains,
          cited plus retrieved (``S.third | S.ret3``); ties broken by cited
          third-party Dice, then run order. Set A = the earlier run. Each set's
          target pages = the run's cited URLs, then its retrieved
          (``evaluated``) URLs, deduplicated by URL key, google.com removed.
          Set A = run A's first 10. Set B (``--setb``, default
          ``exclude_common``; Jim, 2026-12-01): pages common to both runs (by
          normalized URL) are excluded, then set B backfills from run B's own
          pages (cited first, then retrieved) up to 10, preferring pages on a
          domain not in set A. ``as_run`` is the pilot's rule (run B's first
          10); ``exclude_common_domains`` (option, not default) also excludes
          every run B page on a set A domain. ``--pair-rule feasible``
          (the default, Jim 2026-12-01) picks the lowest-overlap pair whose set
          B stays within 2 pages of set A (``lowest_overlap`` = the first pair
          only). Prompts = ``part_c_items()``
          (pilot: the 5 pilot prompts; study: 30 b2b_new prompts by seed).
          No backfill for fetch failures: a page that fails to fetch is not
          replaced, so coverage (Audit H) means what it says.
``fetch`` Plain HTTP first (browser-like UA, 20 s timeout, redirects
          followed, at most one request at a time per host with a 1 s gap,
          8 hosts in parallel). HTML -> markdown with trafilatura (main
          content, tables kept); PDF -> text with pypdf, first 10 pages. A
          page is OK when the status is 200 and at least 500 characters of
          text come out. Otherwise it is a fallback case: Firecrawl
          ``POST /v2/scrape`` (markdown, onlyMainContent, PDF parser
          ``maxPages`` 10, which bounds per-page PDF billing) when
          ``FIRECRAWL_API_KEY`` is in this repo's .env.local, with credits
          logged per call to ``firecrawl_ledger.jsonl`` and a hard cap
          (``--firecrawl-cap``; default 500 credits for the pilot, 10,000 for
          the study, over the whole ledger); without the key, the page is recorded as
          ``needs_fallback``. Idempotent: a fetched page is never re-fetched.
``build`` Token sizes (Anthropic ``count_tokens``, free), the per-document cap
          (``--cap``, tokens, default 12,000 = ``common12.DOC_TOKEN_CAP``; the
          pilot ran 6,000; a capped page is cut at a paragraph or sentence
          end), the Part C target per prompt (from the judged ``c_none`` runs),
          the two redaction forms, Audit G by rule, the human review file
          and ``docsets/<item>.json`` (what collect_claude.py sends).
``eligibility`` After Part A (judged): for every b2b_new prompt, whether some
          run pair plans set A and set B within 2 pages under the default rules,
          and the chosen pair -> ``eligibility.json`` in the docsets dir
          (``part_c_items`` draws only eligible prompts in the study).
``items``   Print the Part C prompt ids (for ``collect_claude.py --items``).
``overlap`` Supplied-set overlap, set A x set B, pooled Dice on normalized URLs
          and on registered domains, for the planned targets and the built
          documents -> ``overlap.json`` in the docsets dir.

Targets: vendors named (lexicon v3) in set A's documents. Well-known = in the
``none`` arm's shortlist in at least 3/4 of its runs (6 of 8 in the study, 3 of
4 in the pilot); lesser-known = in it in at most 1/4 (2 of 8; 1 of 4). Prompts are ordered by sha256(seed:item) and alternate
well-known / lesser-known; within the class, the vendor with the lowest
sha256(seed:item|vendor) is drawn. When the prompt has no eligible vendor in
its class, the other class is used and the swap is recorded.

Redaction terms: the target's lexicon v3 canonical name and every kept alias
(case-sensitive where the lexicon says ``cs``), the same names with spaces and
punctuation squashed (5+ characters, any case), and every domain of the
target in the pilot domain map (full domain, any case). ``set_a_redacted``:
sentences with any hit are removed, then any remaining hit (titles, source
line, a sentence the splitter missed) is replaced by the neutral label
``Vendor X`` (``vendor-x.example`` for a domain). ``set_a_nameonly``: hits
replaced, no sentence removed. Audit G rule: zero hits left in either form.

Usage (repo root; trafilatura and pypdf are project dependencies):
  uv run python experiments/012-source-churn-vs-shortlist/harness/docsets.py \
      [--docsets-dir DIR] [--pages-dir DIR] plan|fetch|build|overlap
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import io
import itertools
import json
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers12 as A  # noqa: E402
import common12 as c  # noqa: E402
import spend  # noqa: E402

P = c.DATA
#: Defaults; main() repoints them from --docsets-dir / --pages-dir.
DOCSETS = P / "docsets"
PLAN = DOCSETS / "plan.json"
PAGES = P / "pages"
#: Page caches read in this order; new pages are written to PAGES.
PAGE_DIRS = [P / "pages"]
FETCH_LEDGER = P / "fetch_ledger.jsonl"
SUMMARY = DOCSETS / "summary.json"
REVIEW = P / "audit_g_review.md"
OVERLAP = DOCSETS / "overlap.json"
ELIGIBILITY = DOCSETS / "eligibility.json"

MAX_PAGES = 10
MIN_CHARS = 500
MAX_BYTES = 8_000_000
TIMEOUT_S = 20
HOST_GAP_S = 1.0
WORKERS = 8
PDF_MAX_PAGES = 10
DEFAULT_CAP = c.DOC_TOKEN_CAP  # 12,000 (Jim, 2026-12-01); the pilot ran --cap 6000
#: Set B rules. ``as_run`` = the pilot's (run B's first 10). ``exclude_common``
#: (default, Jim 2026-12-01) drops pages common to both runs, then backfills from
#: run B (cited first, then retrieved), pages on a domain not in set A first.
#: ``exclude_common_domains`` (option, not default) also drops every run B page
#: on a set A domain.
SETB_RULES = ("as_run", "exclude_common", "exclude_common_domains")
DEFAULT_SETB = "exclude_common"
#: Run pair rules. ``lowest_overlap`` (the spec's first wording): the pair with
#: the lowest third-party overlap. ``feasible`` (DEFAULT, Jim 2026-12-01): the lowest-overlap
#: pair whose planned set B is within AUDIT_H_GAP pages of set A after the set B
#: rule (else the pair with the largest set B), so exclusion does not starve set B.
PAIR_RULES = ("lowest_overlap", "feasible")


def target_class_bounds(nruns: int) -> tuple[int, int]:
    """(well-known minimum, lesser-known maximum) count of ``none``-arm runs.

    Spec (Jim, 2026-12-01, Part C at 8 runs): well-known = shortlisted in at
    least 3/4 of the ``none`` runs, lesser-known = in at most 1/4. 8 runs ->
    (6, 2); 4 runs (pilot) -> (3, 1), unchanged from the pilot.
    """
    return max(1, -(-3 * nruns // 4)), nruns // 4
DEFAULT_PAIR_RULE = "feasible"  # Jim, 2026-12-01
AUDIT_H_GAP = 2
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0 Safari/537.36")
FIRECRAWL_URL = "https://api.firecrawl.dev/v2/scrape"
FIRECRAWL_MAX_PER_CALL = PDF_MAX_PAGES  # worst case credits for one scrape (PDF)
LABEL, DOMAIN_LABEL = "Vendor X", "vendor-x.example"


def page_path(url: str) -> Path:
    name = f"{c.sha256(url)[:24]}.json"
    for d in PAGE_DIRS:
        if (d / name).exists():
            return d / name
    return PAGES / name


# ------------------------------------------------------------------ plan


def candidates(src: dict) -> list[dict]:
    """A run's pages: cited URLs, then retrieved ones, deduplicated by URL key, google.com out."""
    seen, urls = set(), []
    for u in src["cited_urls"] + src["retrieved_urls"]:
        if not u or c.registered_domain(u) in c.EXCLUDE_DOMAINS:
            continue
        k = c.urlkey(u)
        if k not in seen:
            seen.add(k)
            urls.append({"url": u, "cited": u in src["cited_urls"]})
    return urls


def plan_sets(cand_a: list[dict], cand_b: list[dict], rule: str = DEFAULT_SETB,
              n: int = MAX_PAGES) -> tuple[list[dict], list[dict], dict]:
    """Set A and set B target pages from the two runs' candidates (see SETB_RULES).

    Set A is always run A's first n. Under the exclusion rules, a page is
    common when its normalized URL (``common12.urlkey``) is among run A's
    candidates and run B's. Set B keeps run B's first-n pages that survive
    the exclusion, in order, then backfills from the rest of run B's
    candidates: pages on a domain not in set A first, each group in run order
    (cited before retrieved). Each target carries ``backfill`` (True when it
    was not in run B's first n).
    """
    if rule not in SETB_RULES:
        raise ValueError(f"unknown set B rule {rule!r}")
    set_a = cand_a[:n]
    if rule == "as_run":
        return set_a, [x | {"backfill": False} for x in cand_b[:n]], {
            "rule": rule, "common_pages": None, "pool": len(cand_b), "backfilled": 0}
    a_keys = {c.urlkey(x["url"]) for x in cand_a}
    a_doms = {c.registered_domain(x["url"]) for x in set_a}
    common = a_keys & {c.urlkey(x["url"]) for x in cand_b}
    pool = [(i, x) for i, x in enumerate(cand_b) if c.urlkey(x["url"]) not in common]
    if rule == "exclude_common_domains":
        pool = [(i, x) for i, x in pool if c.registered_domain(x["url"]) not in a_doms]
    kept = [x | {"backfill": False} for i, x in pool if i < n]
    rest = sorted(((i, x) for i, x in pool if i >= n),
                  key=lambda ix: (c.registered_domain(ix[1]["url"]) in a_doms, ix[0]))
    fill = [x | {"backfill": True} for _, x in rest[:max(0, n - len(kept))]]
    set_b = kept + fill
    return set_a, set_b, {
        "rule": rule, "common_pages": len(common), "pool": len(pool),
        "dropped_from_first_n": min(n, len(cand_b)) - len(kept), "backfilled": len(fill),
        "backfilled_on_set_a_domain": sum(c.registered_domain(x["url"]) in a_doms for x in fill)}


def _score(pair) -> tuple:
    """Spec pair order: third-party overlap (cited + retrieved), then cited third-party, then runs."""
    x, y = pair
    t3 = c.pooled_dice([(x["S"]["third"] | x["S"]["ret3"], y["S"]["third"] | y["S"]["ret3"])])
    tc = c.pooled_dice([(x["S"]["third"], y["S"]["third"])])
    return (t3 if t3 is not None else 1.0, tc if tc is not None else 1.0, x["wave"], y["wave"])


def choose_pair(runs: list[dict], setb: str = DEFAULT_SETB,
                pair_rule: str = DEFAULT_PAIR_RULE) -> tuple[tuple, list[tuple]]:
    """(chosen, all planned) for one prompt's Part A Claude runs (at least 2).

    Each planned entry: (run A, run B, candidates, set A, set B, set B rule info,
    within-gap flag), in the spec's pair order. ``feasible``: the first pair
    whose planned set B is within AUDIT_H_GAP pages of set A, else the pair
    with the largest set B. ``lowest_overlap``: the first pair.
    """
    planned = []
    for x, y in sorted(itertools.combinations(runs, 2), key=_score):
        cand = {"set_a": candidates(x["src"]), "set_b": candidates(y["src"])}
        sa, sb, info = plan_sets(cand["set_a"], cand["set_b"], setb)
        planned.append((x, y, cand, sa, sb, info, len(sb) >= len(sa) - AUDIT_H_GAP))
    choice = planned[0]
    if pair_rule == "feasible":
        ok = [p for p in planned if p[6]]
        choice = ok[0] if ok else max(planned, key=lambda p: len(p[4]))
    return choice, planned


def claude_runs() -> dict[str, list[dict]]:
    """item -> judged Part A Claude (opus55_plain) answer rows, in run order."""
    by = defaultdict(list)
    for r in A.frame():
        if r["arm"] == "opus55_plain":
            by[r["item_id"]].append(r)
    return {k: sorted(v, key=lambda r: r["wave"]) for k, v in by.items()}


def cmd_plan(a) -> None:
    by = claude_runs()
    plan = {}
    for item in c.part_c_items():
        runs = by.get(item, [])
        if len(runs) < 2:
            print(f"{item}: fewer than 2 Claude runs, skipped")
            continue
        (x, y, cand, set_a, set_b, info, feasible), planned = choose_pair(runs, a.setb, a.pair_rule)
        entry = {"pair_scores": [[p[0]["wave"], p[1]["wave"], *_score((p[0], p[1]))[:2],
                                  len(p[3]), len(p[4])] for p in planned],
                 "pair_rule": a.pair_rule, "setb_rule": info, "sizes_within_gap": feasible}
        for name, r, targets in (("set_a", x, set_a), ("set_b", y, set_b)):
            entry[name] = {"wave": r["wave"], "n_candidates": len(cand[name]),
                           "targets": targets}
        plan[item] = entry
        print(f"{item}: set A = run {x['wave']}, set B = run {y['wave']}, "
              f"third-party Dice {_score((x, y))[0]:.2f}; set B rule {a.setb}: "
              f"{info['common_pages']} common pages, {info['backfilled']} backfilled, "
              f"{len(set_a)}/{len(set_b)} targets{'' if feasible else ' (sets differ by > 2)'}")
    DOCSETS.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(json.dumps(plan, indent=1))


def cmd_eligibility(_a) -> None:
    """Part C eligibility over every b2b_new prompt (study) or the pilot prompts (pilot).

    Eligible = some pair of the prompt's Part A Claude runs gives planned set A
    and set B within AUDIT_H_GAP pages under the default set B rule
    (exclude_common), i.e. URL availability only. Fetch success is not known
    yet and is not fetched for (that would spend credits on prompts never
    drawn): Audit H's 70% coverage rule is still applied at ``build``, and a
    drawn prompt that fails it there drops out of Part C (it is not replaced).
    The chosen pair is the default pair rule's (feasible) choice.
    """
    by = claude_runs()
    items = ([r["item_id"] for r in c.panel_rows("b2b_new")] if c.PHASE == "study"
             else c.pilot_items())
    out = {}
    for item in items:
        runs = by.get(item, [])
        if len(runs) < 2:
            out[item] = {"eligible": False, "reason": f"{len(runs)} judged Claude runs",
                         "pair": None}
            continue
        (x, y, _, sa, sb, _, feasible), planned = choose_pair(runs)
        out[item] = {"eligible": feasible, "pair": [x["wave"], y["wave"]],
                     "n_set_a": len(sa), "n_set_b": len(sb),
                     "pairs_within_gap": sum(p[6] for p in planned), "pairs": len(planned)}
    doc = {"setb_rule": DEFAULT_SETB, "pair_rule": DEFAULT_PAIR_RULE, "gap": AUDIT_H_GAP,
           "basis": "planned set sizes (URL availability); fetch coverage is checked at build",
           "made_at": c.now_iso(), "n_items": len(out),
           "n_eligible": sum(v["eligible"] for v in out.values()), "items": out}
    DOCSETS.mkdir(parents=True, exist_ok=True)
    ELIGIBILITY.write_text(json.dumps(doc, indent=1))
    print(f"{doc['n_eligible']} of {len(out)} prompts eligible -> {ELIGIBILITY}")


# ------------------------------------------------------------------ fetch

_host_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
_host_last: dict[str, float] = {}
_fc_lock = threading.Lock()


def extract_html(html: str, url: str) -> tuple[str, str]:
    import trafilatura

    text = trafilatura.extract(html, url=url, output_format="markdown", include_tables=True,
                               include_comments=False, favor_recall=True) or ""
    meta = trafilatura.extract_metadata(html)
    title = (meta.title if meta and meta.title else "") or ""
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    return text, title


def extract_pdf(data: bytes) -> tuple[str, str, int]:
    import pypdf

    r = pypdf.PdfReader(io.BytesIO(data))
    pages = r.pages[:PDF_MAX_PAGES]
    text = "\n\n".join((p.extract_text() or "") for p in pages)
    title = (r.metadata.title if r.metadata and r.metadata.title else "") or ""
    return text, str(title), len(r.pages)


def http_fetch(url: str) -> dict:
    import httpx

    host = c.registered_domain(url)
    with _host_locks[host]:
        wait = HOST_GAP_S - (time.time() - _host_last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        rec = {"url": url, "method": "http", "fetched_at": c.now_iso()}
        try:
            with httpx.Client(follow_redirects=True, timeout=TIMEOUT_S,
                              headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                                       "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8"}) as cl:
                with cl.stream("GET", url) as resp:
                    chunks, size = [], 0
                    for chunk in resp.iter_bytes():
                        chunks.append(chunk)
                        size += len(chunk)
                        if size > MAX_BYTES:
                            break
                    data = b"".join(chunks)
                    rec.update(status=resp.status_code, final_url=str(resp.url),
                               content_type=resp.headers.get("content-type", ""), bytes=len(data))
        except Exception as e:  # noqa: BLE001 (recorded)
            rec.update(status=None, error=f"{type(e).__name__}: {str(e)[:200]}", bytes=0)
            _host_last[host] = time.time()
            return rec
        finally:
            _host_last[host] = time.time()
    is_pdf = "pdf" in rec["content_type"].lower() or data[:5] == b"%PDF-"
    rec["is_pdf"] = is_pdf
    text, title = "", ""
    try:
        if is_pdf:
            text, title, n = extract_pdf(data)
            rec["pdf_pages"] = n
        elif rec["status"] == 200:
            enc = "utf-8"
            m = re.search(r"charset=([\w-]+)", rec["content_type"])
            if m:
                enc = m.group(1)
            text, title = extract_html(data.decode(enc, errors="replace"), rec["final_url"])
    except Exception as e:  # noqa: BLE001
        rec["extract_error"] = f"{type(e).__name__}: {str(e)[:200]}"
    rec.update(text=text, title=title, chars=len(text))
    return rec


#: Firecrawl credit cap over the phase's ledger (main() sets it from --firecrawl-cap).
FIRECRAWL_CAP = c.FIRECRAWL_CAP


def firecrawl_fetch(url: str, key: str) -> dict:
    import httpx

    with _fc_lock:
        used = spend.firecrawl_credits()
        if used + FIRECRAWL_MAX_PER_CALL > FIRECRAWL_CAP:
            return {"url": url, "method": "firecrawl", "status": None,
                    "error": f"credit cap: {used} used of {FIRECRAWL_CAP}"}
        body = {"url": url, "formats": ["markdown"], "onlyMainContent": True, "timeout": 60000,
                "parsers": [{"type": "pdf", "maxPages": PDF_MAX_PAGES}]}
        rec = {"url": url, "method": "firecrawl", "fetched_at": c.now_iso()}
        try:
            r = httpx.post(FIRECRAWL_URL, json=body, timeout=90,
                           headers={"Authorization": f"Bearer {key}"})
            d = r.json()
            data = d.get("data") or {}
            meta = data.get("metadata") or {}
            credits = meta.get("creditsUsed")
            if credits is None:  # not reported: 1 per page; a PDF bills per page parsed
                credits = min(int(meta.get("numPages") or 1), PDF_MAX_PAGES)
            text = data.get("markdown") or ""
            rec.update(status=meta.get("statusCode") or r.status_code, text=text, chars=len(text),
                       title=meta.get("title") or "", credits=int(credits),
                       credits_reported=meta.get("creditsUsed") is not None,
                       is_pdf=url.lower().endswith(".pdf") or bool(meta.get("numPages")))
            if not d.get("success", r.status_code == 200):
                rec["error"] = str(d.get("error") or d)[:200]
        except Exception as e:  # noqa: BLE001
            rec.update(status=None, error=f"{type(e).__name__}: {str(e)[:200]}", credits=0)
        c.append_jsonl(spend.FIRECRAWL_LEDGER, {k: v for k, v in rec.items() if k != "text"})
        return rec


def ok(rec: dict) -> bool:
    return rec.get("status") == 200 and (rec.get("chars") or 0) >= MIN_CHARS


def fetch_one(url: str, fc_key: str | None) -> dict:
    path = page_path(url)
    if path.exists():
        rec = json.loads(path.read_text())
        if rec.get("outcome") != "needs_fallback" or not fc_key:
            return rec
        # fetched over HTTP before the key existed: run only the fallback
        fc = firecrawl_fetch(url, fc_key)
        rec["firecrawl"] = {k: v for k, v in fc.items() if k != "text"}
        if ok(fc):
            rec.update(text=fc["text"], title=fc.get("title") or rec.get("title", ""),
                       chars=fc["chars"], outcome="firecrawl_ok")
        else:
            rec["outcome"] = "failed"
        path.write_text(json.dumps(rec, ensure_ascii=False))
        c.append_jsonl(FETCH_LEDGER, {k: v for k, v in rec.items() if k not in ("text",)})
        return rec
    rec = http_fetch(url)
    rec["http_ok"] = ok(rec)
    if rec["http_ok"]:
        rec["outcome"] = "http_ok"
    else:
        reason = ("http_error" if rec.get("status") is None else
                  f"http_{rec['status']}" if rec.get("status") != 200 else "short_text")
        rec["fallback_reason"] = reason
        if fc_key:
            fc = firecrawl_fetch(url, fc_key)
            rec["firecrawl"] = {k: v for k, v in fc.items() if k != "text"}
            if ok(fc):
                rec.update(text=fc["text"], title=fc.get("title") or rec.get("title", ""),
                           chars=fc["chars"], outcome="firecrawl_ok")
            else:
                rec["outcome"] = "failed"
        else:
            rec["outcome"] = "needs_fallback"
    PAGES.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, ensure_ascii=False))
    c.append_jsonl(FETCH_LEDGER, {k: v for k, v in rec.items() if k not in ("text",)})
    return rec


def cmd_fetch(_a) -> None:
    plan = json.loads(PLAN.read_text())
    urls = list(dict.fromkeys(t["url"] for e in plan.values() for s in ("set_a", "set_b")
                              for t in e[s]["targets"]))
    fc_key = c.env_value("FIRECRAWL_API_KEY")
    print(f"{len(urls)} pages; Firecrawl {'ON' if fc_key else 'OFF (no key in .env.local)'}")
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        recs = list(pool.map(lambda u: fetch_one(u, fc_key), urls))
    print(Counter(r["outcome"] for r in recs))


# ------------------------------------------------------------------ build


class Tokens:
    def __init__(self):
        from anthropic_client import make_client

        self.client = make_client(str(c.ENV_FILE))
        self.base = self._count([{"type": "text", "text": "x"}])

    def _count(self, content: list[dict]) -> int:
        r = self.client.messages.count_tokens(model="claude-opus-5-5",
                                              messages=[{"role": "user", "content": content}])
        return r.input_tokens

    def doc(self, title: str, domain: str, text: str) -> int:
        import arms12

        blk = arms12.document_block(arms12.Doc(title, domain, text or "."))
        return self._count([blk, {"type": "text", "text": "x"}]) - self.base


def cut(text: str, keep_chars: int) -> str:
    head = text[:keep_chars]
    for sep in ("\n\n", "\n", ". "):
        i = head.rfind(sep)
        if i > keep_chars * 0.7:
            return head[:i + (1 if sep == ". " else 0)].rstrip()
    return head.rstrip()


def capped(tok: Tokens, title: str, domain: str, text: str, n_tokens: int, cap: int):
    if n_tokens <= cap:
        return text, n_tokens
    t = text
    n = n_tokens
    for _ in range(4):
        t = cut(t, int(len(t) * cap / n * 0.97))
        n = tok.doc(title, domain, t)
        if n <= cap:
            break
    return t, n


def none_counts(rows: list[dict]) -> dict[str, tuple[Counter, int]]:
    out: dict[str, tuple[Counter, int]] = {}
    for item in c.part_c_items():
        rs = [r for r in rows if r["arm"] == "c_none" and r["item_id"] == item]
        cnt = Counter(b for r in rs for b in r["S"]["R"])
        out[item] = (cnt, len(rs))
    return out


def term_patterns(category: str, canonical: str, domains: set[str]) -> list[tuple[re.Pattern, str]]:
    _, aliases, cs_map, _ = c.lexicon_v3()
    cs = cs_map.get((category, canonical), False)
    names = {canonical, *aliases.get((category, canonical), set())}
    pats: list[tuple[re.Pattern, str]] = []
    for d in sorted(domains, key=len, reverse=True):
        pats.append((re.compile(re.escape(d), re.I), "domain"))
    for n in sorted(names, key=len, reverse=True):
        body = r"\s+".join(re.escape(p) for p in n.split())
        pats.append((re.compile(rf"(?<![\w&]){body}(?![\w&])", 0 if cs else re.I), "name"))
        sq = re.sub(r"[^A-Za-z0-9]", "", n)
        if len(sq) >= 5 and sq.lower() != n.lower():
            pats.append((re.compile(rf"(?<![\w&]){re.escape(sq)}(?![\w&])", re.I), "name"))
    return pats


def hits(text: str, pats) -> int:
    return sum(len(p.findall(text)) for p, _ in pats)


def replace(text: str, pats) -> str:
    for p, kind in pats:
        text = p.sub(DOMAIN_LABEL if kind == "domain" else LABEL, text)
    return text


SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[\"“'(\[A-Z0-9*#-])")


def redact_sentences(text: str, pats) -> tuple[str, int]:
    out_lines, removed = [], 0
    for line in text.split("\n"):
        sents = SENT_SPLIT.split(line)
        keep = [s for s in sents if not hits(s, pats)]
        removed += len(sents) - len(keep)
        if keep or not line.strip():
            out_lines.append(" ".join(keep))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out_lines)).strip(), removed


def cmd_build(a) -> None:
    plan = json.loads(PLAN.read_text())
    rows = A.frame()
    nc = none_counts(rows)
    dmap = c.read_csv(A.DOMAIN_MAP)
    tok = Tokens()
    pages: dict[str, dict] = {}
    for e in plan.values():
        for s in ("set_a", "set_b"):
            for t in e[s]["targets"]:
                f = page_path(t["url"])
                pages[t["url"]] = json.loads(f.read_text()) if f.exists() else {"outcome": "not_fetched"}
    # token sizes (full, before the cap), cached on the page record
    for url, p in pages.items():
        if p.get("outcome") in ("http_ok", "firecrawl_ok") and "tokens_full" not in p:
            p["tokens_full"] = tok.doc(p.get("title") or "", c.registered_domain(url), p["text"])
            page_path(url).write_text(json.dumps(p, ensure_ascii=False))

    items = sorted(plan, key=lambda i: c.rank_key(c.STUDY_SEED, "class:" + i))
    summary = {"cap": a.cap, "items": {}}
    review = ["# Audit G review: redacted Part C documents (pilot, all prompts)", "",
              "For each prompt: the target vendor, then every `set_a_redacted` document as sent. "
              "Mark any leftover clue that identifies the target (product names, founders, "
              "distinctive taglines, the vendor's own site voice).", ""]
    for n_item, item in enumerate(items):
        e = plan[item]
        cat = c.panel_prompts()[item]["category"]
        sets = {}
        stats = {}
        for s in ("set_a", "set_b"):
            docs, st = [], Counter()
            for t in e[s]["targets"]:
                p = pages[t["url"]]
                st["targets"] += 1
                st[p.get("outcome", "not_fetched")] += 1
                st["pdf"] += bool(p.get("is_pdf"))
                if p.get("outcome") not in ("http_ok", "firecrawl_ok"):
                    continue
                dom = c.registered_domain(t["url"])
                text, ntok = capped(tok, p.get("title") or "", dom, p["text"],
                                    p["tokens_full"], a.cap)
                st["truncated"] += ntok < p["tokens_full"]
                st["tokens_full"] += p["tokens_full"]
                st["tokens_capped"] += ntok
                docs.append({"url": t["url"], "domain": dom, "title": p.get("title") or dom,
                             "text": text, "tokens": ntok, "tokens_full": p["tokens_full"],
                             "cited_in_run": t["cited"], "outcome": p["outcome"]})
            sets[s] = docs
            stats[s] = dict(st) | {"n_docs": len(docs),
                                   "coverage": len(docs) / st["targets"] if st["targets"] else 0.0}
        audit_h = (stats["set_a"]["coverage"] >= 0.70 and stats["set_b"]["coverage"] >= 0.70
                   and abs(stats["set_a"]["n_docs"] - stats["set_b"]["n_docs"]) <= 2)

        # targets
        cnt, nruns = nc[item]
        named_a = Counter()
        for d in sets["set_a"]:
            for b in c.extract_brands(d["title"] + "\n" + d["text"], cat):
                named_a[b] += 1
        named_b = {b for d in sets["set_b"] for b in c.extract_brands(d["title"] + "\n" + d["text"], cat)}
        wk_min, lk_max = target_class_bounds(nruns)
        wk = sorted(b for b in named_a if cnt[b] >= wk_min)
        lk = sorted(b for b in named_a if cnt[b] <= lk_max)
        want = "well_known" if n_item % 2 == 0 else "lesser_known"
        pool = {"well_known": wk, "lesser_known": lk}
        cls = want if pool[want] else ("lesser_known" if want == "well_known" else "well_known")
        target = (min(pool[cls], key=lambda b: c.rank_key(c.STUDY_SEED, f"{item}|{b}"))
                  if pool[cls] else None)
        swapped = target is not None and cls != want

        red, nameonly, g = [], [], {}
        if target:
            key = c.norm(target)
            _, aliases, _, _ = c.lexicon_v3()
            akeys = {key} | {c.norm(x) for x in aliases.get((cat, target), set())}
            domains = {r["domain"] for r in dmap if r["category"] == cat
                       and r["matched_key"] in akeys and r["vendor"] == "1"}
            domains |= {d["domain"] for d in sets["set_a"] if A.auto_vendor(d["domain"], akeys)}
            pats = term_patterns(cat, target, domains)
            removed = before_hits = 0
            for d in sets["set_a"]:
                ctx_dom = DOMAIN_LABEL if d["domain"] in domains else d["domain"]
                before_hits += hits(d["title"] + "\n" + d["text"] + "\n" + d["domain"], pats)
                rt, nrem = redact_sentences(d["text"], pats)
                removed += nrem
                rt = replace(rt, pats) or "(no text left after redaction)"
                red.append(d | {"text": rt, "title": replace(d["title"], pats), "domain": ctx_dom,
                                "removed_sentences": nrem})
                nameonly.append(d | {"text": replace(d["text"], pats),
                                     "title": replace(d["title"], pats), "domain": ctx_dom})
            after = sum(hits(x["title"] + "\n" + x["text"] + "\n" + x["domain"], pats) for x in red)
            after_n = sum(hits(x["title"] + "\n" + x["text"] + "\n" + x["domain"], pats)
                          for x in nameonly)
            for x in red + nameonly:
                x["tokens"] = tok.doc(x["title"], x["domain"], x["text"])
            g = {"terms": len(pats), "target_domains": len(domains),
                 "docs_on_target_domain": sum(d["domain"] in domains for d in sets["set_a"]),
                 "hits_before": before_hits, "removed_sentences": removed,
                 "hits_after_redacted": after, "hits_after_nameonly": after_n,
                 "rule_pass": after == 0 and after_n == 0,
                 "tokens_set_a": sum(d["tokens"] for d in sets["set_a"]),
                 "tokens_redacted": sum(d["tokens"] for d in red),
                 "tokens_nameonly": sum(d["tokens"] for d in nameonly),
                 "docs_emptied": sum(x["text"].startswith("(no text left") for x in red)}
            review += [f"## {item} ({cat})", "",
                       f"Target: {target} ({cls}{', class swapped' if swapped else ''}); "
                       f"none-arm shortlist {cnt[target]}/{nruns}; named in {named_a[target]} "
                       f"set A documents; {removed} sentences removed; rule check "
                       f"{'PASS' if g['rule_pass'] else 'FAIL'}.", ""]
            for i, x in enumerate(red):
                review += [f"### Document {i + 1}: {x['title']} ({x['domain']}), "
                           f"{x['removed_sentences']} sentences removed", "",
                           "Reviewer: leftover clue? [ ] no  [ ] yes:", "", "```text",
                           x["text"], "```", ""]
        payload = {"item_id": item, "category": cat, "plan": e, "target": target,
                   "target_class": cls if target else None, "class_wanted": want,
                   "class_swapped": swapped,
                   "sets": {"set_a": sets["set_a"], "set_b": sets["set_b"],
                            "set_a_redacted": red, "set_a_nameonly": nameonly}}
        (DOCSETS / f"{item}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
        summary["items"][item] = {
            "stats": stats, "audit_h_pass": audit_h, "none_runs": nruns,
            "eligible": {"well_known": len(wk), "lesser_known": len(lk)},
            "named_in_set_a": len(named_a), "named_in_set_b": len(named_b),
            "target_class": cls if target else None, "class_wanted": want,
            "class_swapped": swapped, "has_target": target is not None, "audit_g": g}
        print(f"{item}: A {stats['set_a']['n_docs']}/{stats['set_a']['targets']}, "
              f"B {stats['set_b']['n_docs']}/{stats['set_b']['targets']}, Audit H "
              f"{'pass' if audit_h else 'FAIL'}; eligible WK {len(wk)} LK {len(lk)}; target "
              f"class {cls if target else '-'}; Audit G {g.get('rule_pass')}")
    # cap sensitivity, from the full sizes of every fetched page
    sizes = sorted(p["tokens_full"] for p in pages.values() if "tokens_full" in p)
    summary["page_tokens"] = sizes
    summary["cap_effect"] = {str(cap): {"truncated": sum(s > cap for s in sizes),
                                        "tokens_kept": sum(min(s, cap) for s in sizes),
                                        "tokens_full": sum(sizes)}
                             for cap in (3000, 4000, 6000, 8000, 12000)}
    SUMMARY.write_text(json.dumps(summary, indent=1))
    REVIEW.write_text("\n".join(review) + "\n")
    print(f"summary -> {SUMMARY.relative_to(c.REPO)}; review -> {REVIEW.relative_to(c.REPO)}")


# ------------------------------------------------------------------ overlap


def set_overlap(sets: dict[str, tuple[list[str], list[str]]]) -> dict:
    """Pooled Dice between set A and set B on URL keys and registered domains.

    ``sets``: item -> (set A URLs, set B URLs). Also the per-item values.
    """
    url_pairs, dom_pairs, per = [], [], {}
    for item, (ua, ub) in sets.items():
        ka, kb = {c.urlkey(u) for u in ua}, {c.urlkey(u) for u in ub}
        da, db = {c.registered_domain(u) for u in ua}, {c.registered_domain(u) for u in ub}
        url_pairs.append((ka, kb))
        dom_pairs.append((da, db))
        per[item] = {"n_a": len(ua), "n_b": len(ub), "url": c.pooled_dice([(ka, kb)]),
                     "domain": c.pooled_dice([(da, db)])}
    return {"url": c.pooled_dice(url_pairs), "domain": c.pooled_dice(dom_pairs), "items": per}


def cmd_overlap(_a) -> None:
    """Supplied-set overlap, set A x set B: planned targets, and fetched documents."""
    plan = json.loads(PLAN.read_text())
    out = {"targets": set_overlap({i: ([t["url"] for t in e["set_a"]["targets"]],
                                       [t["url"] for t in e["set_b"]["targets"]])
                                   for i, e in plan.items()})}
    built = {i: json.loads((DOCSETS / f"{i}.json").read_text()) for i in plan
             if (DOCSETS / f"{i}.json").exists()}
    if built:
        out["documents"] = set_overlap({i: ([d["url"] for d in b["sets"]["set_a"]],
                                            [d["url"] for d in b["sets"]["set_b"]])
                                        for i, b in built.items()})
    out["setb_rule"] = {i: e.get("setb_rule") for i, e in plan.items()}
    OVERLAP.write_text(json.dumps(out, indent=1))
    for k in ("targets", "documents"):
        if k in out:
            print(f"{k}: URL Dice {out[k]['url']:.2f}, domain Dice {out[k]['domain']:.2f} "
                  f"(pooled over {len(out[k]['items'])} prompts)")


def main() -> None:
    global DOCSETS, PLAN, PAGES, PAGE_DIRS, FETCH_LEDGER, SUMMARY, REVIEW, OVERLAP, FIRECRAWL_CAP
    global ELIGIBILITY
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docsets-dir", default=str(DOCSETS),
                    help="plan, document sets, summary and review (default data/raw/<phase>/docsets)")
    ap.add_argument("--pages-dir", default=str(PAGES),
                    help="where new pages are written; data/raw/<phase>/pages is always read first")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan")
    pl.add_argument("--setb", choices=SETB_RULES, default=DEFAULT_SETB)
    pl.add_argument("--pair-rule", choices=PAIR_RULES, default=DEFAULT_PAIR_RULE)
    sub.add_parser("eligibility", help="Part C eligibility of every b2b_new prompt").set_defaults(
        fn=cmd_eligibility)
    pl.set_defaults(fn=cmd_plan)
    f = sub.add_parser("fetch")
    f.add_argument("--firecrawl-cap", type=int, default=c.FIRECRAWL_CAP,
                   help="credit cap over the phase's Firecrawl ledger (all calls so far)")
    f.set_defaults(fn=cmd_fetch)
    b = sub.add_parser("build")
    b.add_argument("--cap", type=int, default=DEFAULT_CAP)
    b.set_defaults(fn=cmd_build)
    sub.add_parser("overlap").set_defaults(fn=cmd_overlap)
    sub.add_parser("items", help="print the Part C prompt ids, comma-separated").set_defaults(
        fn=lambda _a: print(",".join(c.part_c_items())))
    a = ap.parse_args()
    DOCSETS = Path(a.docsets_dir).resolve()
    PLAN, SUMMARY, OVERLAP = DOCSETS / "plan.json", DOCSETS / "summary.json", DOCSETS / "overlap.json"
    ELIGIBILITY = DOCSETS / "eligibility.json"
    if DOCSETS != P / "docsets":
        REVIEW = DOCSETS / "audit_g_review.md"
    PAGES = Path(a.pages_dir).resolve()
    PAGE_DIRS = list(dict.fromkeys([P / "pages", PAGES]))
    if PAGES != P / "pages":
        FETCH_LEDGER = PAGES / "fetch_ledger.jsonl"
    FIRECRAWL_CAP = getattr(a, "firecrawl_cap", FIRECRAWL_CAP)
    a.fn(a)


if __name__ == "__main__":
    main()
