"""Synthetic worlds for experiment 012: the real design's structure with planted effects.

Writes the same inputs ``20_answers.py`` reads from the harness (one answer
record per answer, a domain map with its Audit D sign-off, the Part C
document-set metadata, the Audit E re-judge sample and the Audit G human
read), so the whole chain runs on them. Every name is a code (``cat03b017``
for a vendor, ``cat03p004.org`` for a publisher); no real brand, URL or prompt.

Design (spec "Data, arms and collection"): ``b2b_new`` 40 prompts (20
categories x 2 intents) and ``consumer`` 40 prompts (one category); Part A 6
runs (2 a day over 3 days) on ChatGPT, Gemini and the Claude API; Part B
Claude search off and the OpenAI API with and without search on ``b2b_new``,
6 runs per arm; Part C ``n_c`` ``b2b_new`` prompts x ``runs_c`` runs x 5 arms
(none, set A, set B, set A redacted, set A name-only), one target per prompt,
alternating well-known / lesser-known in seeded order.

Generative model. Each prompt and arm has a pool of candidates (vendors for
the shortlist ``R``, domains for the source sets) with inclusion
probabilities drawn from a Beta whose parameters give a chosen within-prompt
pooled Dice in expectation (E[p^2]/E[p]) and a chosen mean set size, plus a
prompt-level random shift (``prompt_sd``) for between-prompt variability. A
run includes each candidate independently. An arm contrast swaps a random
share ``s`` of a prompt's candidates for arm-specific ones, which lowers the
cross-arm retention by ``s`` x retention in expectation (so ``s`` = gap /
retention). Same-day vs next-day (H7): each day swaps a share ``tau`` of the
source candidates. Coupling (H2): each Part A answer has a latent mode; mode 1
swaps a share of both the shortlist and the sources. H6: each target has a
set A shortlist rate from a Beta (mean by class, concentration
``h6_kappa``), and the redacted rate is that rate times (1 - effect / mean).

Calibration (aggregates only): exploration retention from spec §A (ChatGPT R
0.81, retrieved third party 0.36; Claude API 0.78 / 0.53; Gemini 0.64, cited
third party 0.24), the pilot's set sizes, its Part C retention (set A 0.86,
set A x set B 0.74, none x set A 0.73) and its target rates (well-known set A
0.75 and redacted 0.08; lesser-known 0 and 0, per-target rates near 0 or 1).
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

SEED = 20261103
B2B_CATEGORIES = tuple(f"cat{i:02d}" for i in range(20))
CONSUMER_CATEGORY = "con00"
INTENTS = ("shortlist", "evaluate")
BASE_DATE = date(2027, 1, 4)
PART_C_DATE = BASE_DATE + timedelta(days=10)
VENDOR_POOL = 60
PUB_POOL = 80
GLOBAL_PUB_POOL = 30
OTHER_GEMINI = "3.5 Flash-Lite"
HYDROGEN = "4 Hydrogen"
MODELS = {"dfs_chatgpt": "gpt-6", "opus55_plain": "claude-opus-5-5",
          "opus55_nosearch": "claude-opus-5-5", "openai_search": "gpt-5.6-terra",
          "openai_nosearch": "gpt-5.6-terra"}


@dataclass
class World:
    name: str
    seed: int = SEED
    n_b2b: int = 40
    n_consumer: int = 40
    runs_a: int = 6
    n_c: int = 30
    runs_c: int = 4
    prompt_sd: float = 0.05
    #: (within-prompt retention, mean size) of the shortlist R
    r_prof: dict = field(default_factory=lambda: {
        "dfs_chatgpt": (0.81, 5.4), "dfs_gemini": (0.64, 5.7), "opus55_plain": (0.78, 7.5),
        "openai_search": (0.81, 4.9), "c_set_a": (0.86, 5.8)})
    #: retrieved third-party domains
    ret3_prof: dict = field(default_factory=lambda: {
        "dfs_chatgpt": (0.36, 6.7), "opus55_plain": (0.53, 5.5), "openai_search": (0.30, 1.3)})
    #: cited third-party domains
    third_prof: dict = field(default_factory=lambda: {
        "dfs_chatgpt": (0.19, 1.5), "dfs_gemini": (0.24, 0.7), "opus55_plain": (0.46, 2.9),
        "openai_search": (0.20, 0.2)})
    echo: dict = field(default_factory=lambda: {
        "dfs_chatgpt": 0.9, "dfs_gemini": 0.4, "opus55_plain": 0.4, "openai_search": 0.9})
    gap_h3: float = 0.0
    gap_h3b: float = 0.0
    gap_h5: float = 0.0
    gap_none: float = 0.13
    gap_h7: dict = field(default_factory=lambda: {
        "dfs_chatgpt": 0.0, "dfs_gemini": 0.0, "opus55_plain": 0.0})
    couple_r: float = 0.0
    couple_src: float = 0.0
    #: (set A rate mean, set A minus redacted) by target class
    h6: dict = field(default_factory=lambda: {"well_known": (0.75, 0.0),
                                              "lesser_known": (0.25, 0.0)})
    h6_kappa: float = 1.0
    none_rate: dict = field(default_factory=lambda: {"well_known": 0.9, "lesser_known": 0.1})
    #: share of name-only answers whose lost real name comes back as the label
    label_frac: float = 0.8
    set_overlap: float = 0.10
    doc_cite_share: float = 0.72
    outside_link_rate: float = 0.0
    h9_unnamed: float = 0.02
    gemini_other: float = 0.2
    gemini_no_source: float = 0.3
    chatgpt_no_sr: float = 0.03
    empty_rate: float = 0.003
    judge_fail: float = 0.002
    fetch_ok: float = 0.94
    automap_error: float = 0.04
    rejudge_flip: float = 0.03
    broken_join: bool = False


def _worlds() -> dict[str, World]:
    zero = World(
        "zero",
        ret3_prof={"dfs_chatgpt": (0.81, 6.7), "opus55_plain": (0.78, 5.5),
                   "openai_search": (0.30, 1.3)},
        h6={"well_known": (0.75, 0.0), "lesser_known": (0.25, 0.0)})
    above = World(
        "above_sesoi",
        ret3_prof={"dfs_chatgpt": (0.40, 6.7), "opus55_plain": (0.40, 5.5),
                   "openai_search": (0.30, 1.3)},
        gap_h3=0.25, gap_h3b=0.25, gap_h5=0.25,
        gap_h7={"dfs_chatgpt": 0.15, "dfs_gemini": 0.15, "opus55_plain": 0.15},
        couple_r=0.8, couple_src=1.0,
        third_prof={"dfs_chatgpt": (0.60, 3.0), "dfs_gemini": (0.60, 2.0),
                    "opus55_plain": (0.60, 3.0), "openai_search": (0.20, 0.2)},
        h6={"well_known": (0.75, 0.30), "lesser_known": (0.70, 0.60)}, h6_kappa=3.0)
    realistic = World(
        "realistic", gap_h3=0.02, gap_h3b=0.10, gap_h5=0.13,
        gap_h7={"dfs_chatgpt": 0.03, "dfs_gemini": 0.03, "opus55_plain": 0.03},
        couple_r=0.05, couple_src=0.3,
        h6={"well_known": (0.75, 0.67), "lesser_known": (0.10, 0.08)})
    return {
        "zero": zero,
        "above_sesoi": above,
        "realistic": realistic,
        "broken_join": replace(realistic, name="broken_join", broken_join=True),
        "partc_fail": replace(realistic, name="partc_fail", set_overlap=0.8),
    }


WORLDS = _worlds()


# ------------------------------------------------------------- profiles


class Prof:
    """Candidates of one prompt and arm with inclusion probabilities and swap masks."""

    def __init__(self, rng, ret: float, size: float, pool: list[str], sd: float):
        ret_i = float(np.clip(ret + rng.normal(0, sd), 0.08, 0.97)) if sd else ret
        mu = min(0.4, 0.5 * ret_i)
        n = (1 - ret_i) / (ret_i - mu)
        a, b = mu * n, (1 - mu) * n
        k = int(np.clip(round(size / mu), 1, len(pool)))
        self.ids = np.array(rng.choice(pool, k, replace=False), dtype=object)
        self.p = rng.beta(a, b, k)
        self.masks: dict[str, np.ndarray] = {}
        self._rng = rng

    def mask(self, name: str, share: float) -> None:
        self.masks[name] = self._rng.random(len(self.ids)) < share

    def draw(self, rng, active: tuple[str, ...] = ()) -> list[str]:
        inc = np.flatnonzero(rng.random(len(self.ids)) < self.p)
        out = []
        for k in inc:
            vid = str(self.ids[k])
            for name in active:
                m = self.masks.get(name)
                if m is not None and m[k]:
                    vid = f"{name}-{vid}"
            out.append(vid)
        return out


def swap_share(gap: float, ret: float) -> float:
    """Share of candidates swapped so cross-arm retention is ``gap`` below ``ret``."""
    return float(np.clip(gap / ret, 0.0, 1.0)) if ret > 0 else 0.0


def day_share(gap: float, ret: float) -> float:
    """Daily swap share so next-day minus same-day retention is ``gap``."""
    return float(1 - np.sqrt(max(0.0, 1 - gap / ret))) if ret > 0 else 0.0


# ------------------------------------------------------------- generator


def _url(domain: str, k: int) -> str:
    return f"https://{domain}/p{k}"


class Gen:
    def __init__(self, w: World):
        self.w = w
        self.records: list[dict] = []
        self.vendor_domain: dict[tuple[str, str], int] = {}
        self.partc: dict[str, dict] = {}

    def rng(self, *key) -> np.random.Generator:
        h = hashlib.sha256(json.dumps([self.w.seed, *key]).encode()).digest()
        return np.random.default_rng(int.from_bytes(h[:8], "little"))

    # ---- pools
    @staticmethod
    def vendors(cat: str) -> list[str]:
        return [f"{cat}b{j:03d}" for j in range(VENDOR_POOL)]

    @staticmethod
    def pubs(cat: str) -> list[str]:
        return ([f"{cat}p{j:03d}.org" for j in range(PUB_POOL)]
                + [f"gp{j:03d}.net" for j in range(GLOBAL_PUB_POOL)])

    def prompts(self) -> list[dict]:
        out = []
        for k in range(self.w.n_b2b):
            out.append({"item_id": f"b2bn_{k + 1:02d}", "panel": "b2b_new",
                        "category": B2B_CATEGORIES[(k // 2) % len(B2B_CATEGORIES)],
                        "intent": INTENTS[k % 2]})
        for k in range(self.w.n_consumer):
            out.append({"item_id": f"con_{k + 1:02d}", "panel": "consumer",
                        "category": CONSUMER_CATEGORY, "intent": "consumer"})
        return out

    def part_c_items(self, prompts: list[dict]) -> list[dict]:
        b2b = [p for p in prompts if p["panel"] == "b2b_new"]
        order = sorted(b2b, key=lambda p: hashlib.sha256(
            f"{SEED}:class:{p['item_id']}".encode()).hexdigest())
        if self.w.n_c > len(order):
            raise ValueError(f"n_c={self.w.n_c} exceeds the {len(order)} b2b_new prompts")
        return order[:self.w.n_c]

    # ---- one answer
    def _sets_record(self, arm: str, item: dict, wave: int, run_date: date, rng,
                     r: list[str], mentions: list[str], cited: list[str], retrieved: list[str],
                     retrieved_present: bool, n_searches: int, model: str, attempt: int = 0,
                     extra: dict | None = None) -> dict:
        cats = {}
        for i, b in enumerate(r):
            cats[b] = "top_choice" if i == 0 and rng.random() < 0.6 else "one_of_many"
        for b in mentions:
            cats.setdefault(b, "generic_mention")
        order = list(cats)
        all_cats = dict(cats)
        if rng.random() < 0.5:  # an out-of-lexicon name, as the judge returns them
            all_cats[f"x:{item['category']}o{rng.integers(0, 8):02d}"] = (
                "one_of_many" if rng.random() < 0.5 else "generic_mention")
        empty = bool(rng.random() < self.w.empty_rate)
        rec = {
            "task_id": f"{arm}|{item['item_id']}|w{wave}" + (f"|a{attempt}" if attempt else ""),
            "arm": arm, "item_id": item["item_id"], "wave": wave,
            "run_date": run_date.isoformat(), "model": model, "attempt": attempt,
            "empty": empty, "refusal": False, "judge_ok": bool(rng.random() >= self.w.judge_fail),
            "order": [] if empty else order, "cats": {} if empty else cats,
            "all_order": [] if empty else list(all_cats), "all_cats": {} if empty else all_cats,
            "cited_urls": [] if empty else [_url(d, k) for k, d in enumerate(cited)],
            "retrieved_urls": [] if empty else [_url(d, k) for k, d in enumerate(retrieved)],
            "retrieved_present": retrieved_present, "n_searches": n_searches,
            "search_claim": False, "stop_reason": "end_turn",
            "n_doc_citations": 0, "n_outside_links": 0, "n_docs": 0,
        }
        rec["link_urls"] = list(rec["cited_urls"])
        rec.update(extra or {})
        self.records.append(rec)
        return rec

    def _vendor_domains(self, cat: str, brands: list[str], share: float, rng) -> list[str]:
        out = []
        for b in brands:
            if rng.random() < share:
                d = f"{b}.com"
                self.vendor_domain[(cat, d)] = 1
                out.append(d)
        return out

    def _third(self, cat: str, domains: list[str]) -> list[str]:
        for d in domains:
            self.vendor_domain.setdefault((cat, d), 0)
        return domains

    # ---- parts A and B
    def part_ab(self, prompts: list[dict]) -> None:
        w = self.w
        for item in prompts:
            cat, iid = item["category"], item["item_id"]
            arms = ["dfs_chatgpt", "dfs_gemini", "opus55_plain"]
            if item["panel"] == "b2b_new":
                arms += ["openai_search"]
            rp = self.rng("prof", iid)
            # Part A answers mix two latent modes half and half, which lowers expected
            # retention by a factor 1 - s/2; profiles are inflated so the targets hold.
            def comp(ret_size, s, a):
                if a not in ("dfs_chatgpt", "dfs_gemini", "opus55_plain"):
                    return ret_size
                return (min(0.95, ret_size[0] / (1 - 0.5 * s)), ret_size[1])

            prof_r = {a: Prof(rp, *comp(w.r_prof[a], w.couple_r, a), self.vendors(cat),
                              w.prompt_sd) for a in arms}
            prof_ret3 = {a: Prof(rp, *comp(w.ret3_prof[a], w.couple_src, a), self.pubs(cat),
                                 w.prompt_sd) for a in arms if a in w.ret3_prof}
            prof_third = {a: Prof(rp, *comp(w.third_prof[a], w.couple_src, a), self.pubs(cat),
                                  w.prompt_sd) for a in arms}
            for a in ("dfs_chatgpt", "dfs_gemini", "opus55_plain"):
                prof_r[a].mask("mode", w.couple_r)
                for pr, prof_ret in ((prof_third[a], w.third_prof[a][0]),
                                     (prof_ret3.get(a), w.ret3_prof.get(a, (0.0,))[0])):
                    if pr is None:
                        continue
                    pr.mask("mode", w.couple_src)
                    for d in range(3):
                        pr.mask(f"day{d}", day_share(w.gap_h7.get(a, 0.0), prof_ret))
            prof_r["opus55_plain"].mask("h3", swap_share(w.gap_h3, w.r_prof["opus55_plain"][0]))
            if "openai_search" in prof_r:
                prof_r["openai_search"].mask(
                    "h3b", swap_share(w.gap_h3b, w.r_prof["openai_search"][0]))
            ra = self.rng("answers", iid)
            for wave in range(1, w.runs_a + 1):
                day = (wave - 1) // 2
                run_date = BASE_DATE + timedelta(days=day)
                for a in arms:
                    if a == "openai_search":
                        self._openai(item, wave, run_date, prof_r[a], prof_ret3[a],
                                     prof_third[a], ra)
                        continue
                    mode = ("mode",) if ra.random() < 0.5 else ()
                    src_active = mode + (f"day{day}",)
                    r = prof_r[a].draw(ra, mode)
                    mentions = [b for b in prof_r[a].draw(ra, mode) if b not in r][:2]
                    third = self._third(cat, prof_third[a].draw(ra, src_active))
                    cited = self._vendor_domains(cat, r, w.echo[a], ra) + third
                    if a == "dfs_gemini" and ra.random() < w.gemini_no_source:
                        cited = []
                    retrieved, present = [], False
                    if a in prof_ret3:
                        present = not (a == "dfs_chatgpt" and ra.random() < w.chatgpt_no_sr)
                        if present:
                            retrieved = (self._third(cat, prof_ret3[a].draw(ra, src_active))
                                         + self._vendor_domains(cat, r, 0.5, ra))
                    if a == "dfs_gemini":
                        self._gemini(item, wave, run_date, r, mentions, cited, ra)
                        continue
                    self._sets_record(a, item, wave, run_date, ra, r, mentions, cited, retrieved,
                                      present, 5 if a == "dfs_chatgpt" else 2,
                                      MODELS[a])
                    if a == "opus55_plain" and item["panel"] == "b2b_new":
                        r_off = prof_r[a].draw(ra, ("h3",))
                        self._sets_record("opus55_nosearch", item, wave, run_date, ra, r_off,
                                          [], [], [], False, 0, MODELS["opus55_nosearch"])

    def _gemini(self, item, wave, run_date, r, mentions, cited, rng) -> None:
        for attempt in range(3):  # first try plus up to two resends (the collector's rule)
            hydrogen = rng.random() >= self.w.gemini_other
            self._sets_record("dfs_gemini", item, wave, run_date, rng, r, mentions, cited, [],
                              False, 0, HYDROGEN if hydrogen else OTHER_GEMINI, attempt=attempt)
            if hydrogen:
                return

    def _openai(self, item, wave, run_date, pr, pret3, pthird, rng) -> None:
        cat = item["category"]
        r = pr.draw(rng)
        third = self._third(cat, pthird.draw(rng))
        cited = self._vendor_domains(cat, r, self.w.echo["openai_search"], rng) + third
        retrieved = self._third(cat, pret3.draw(rng)) + self._vendor_domains(cat, r, 0.9, rng)
        self._sets_record("openai_search", item, wave, run_date, rng, r, [], cited, retrieved,
                          True, 3, MODELS["openai_search"])
        r_off = pr.draw(rng, ("h3b",))
        self._sets_record("openai_nosearch", item, wave, run_date, rng, r_off, [], [], [],
                          False, 0, MODELS["openai_nosearch"])

    # ---- part C
    def part_c(self, items: list[dict]) -> None:
        w = self.w
        for n_item, item in enumerate(items):
            cat, iid = item["category"], item["item_id"]
            rp = self.rng("partc", iid)
            prof = Prof(rp, *w.r_prof["c_set_a"], self.vendors(cat), w.prompt_sd)
            ret = w.r_prof["c_set_a"][0]
            prof.mask("setb", swap_share(w.gap_h5, ret))
            prof.mask("none", swap_share(w.gap_none, ret))
            cls = "well_known" if n_item % 2 == 0 else "lesser_known"
            target = f"{cat}t{int(iid.split('_')[1]):03d}"
            m, eff = w.h6[cls]
            kappa = w.h6_kappa
            p_a = float(rp.beta(max(m * kappa, 1e-3), max((1 - m) * kappa, 1e-3)))
            r_red = min(1.0, eff / m) if m > 0 else 0.0
            p_red = p_a * (1 - r_red)
            rates = {"c_none": w.none_rate[cls], "c_set_a": p_a, "c_set_b": p_a,
                     "c_set_a_redacted": p_red, "c_set_a_nameonly": p_red}
            # supplied documents: 10 target pages per set, a share of domains shared
            pubs = [d for d in self.pubs(cat) if not d.startswith("gp")]
            dom_a = list(rp.choice(pubs, 7, replace=False)) + [f"{b}.com" for b in prof.ids[:3]]
            n_shared = int(round(w.set_overlap * 10))
            rest = [d for d in pubs if d not in dom_a]
            dom_b = dom_a[:n_shared] + list(rp.choice(rest, 10 - n_shared, replace=False))
            for d in dom_a + dom_b:
                self.vendor_domain.setdefault((cat, d), int(d.endswith(".com")))
            fa, fb = int(rp.binomial(10, w.fetch_ok)), int(rp.binomial(10, w.fetch_ok))
            dom_a, dom_b = dom_a[:fa], dom_b[:fb]
            named_a = [str(b) for b in prof.ids if rp.random() >= w.h9_unnamed] + [target]
            self.partc[iid] = {
                "target": target, "target_class": cls, "class_swapped": False,
                "stats": {"set_a": {"targets": 10, "n_docs": fa, "coverage": fa / 10},
                          "set_b": {"targets": 10, "n_docs": fb, "coverage": fb / 10}},
                "audit_g": {"rule_pass": True, "hits_after_redacted": 0,
                            "hits_after_nameonly": 0, "removed_sentences": int(rp.integers(1, 40)),
                            "docs_on_target_domain": int(rp.random() < 0.2)},
                "named": {"set_a": named_a, "set_b": named_a,
                          "set_a_redacted": [b for b in named_a if b != target],
                          "set_a_nameonly": [b for b in named_a if b != target]},
                "supplied_domains": {"set_a": dom_a, "set_b": dom_b,
                                     "set_a_redacted": dom_a, "set_a_nameonly": dom_a},
                "shared_pages": 0,
            }
            ra = self.rng("partc-answers", iid)
            active = {"c_none": ("none",), "c_set_a": (), "c_set_b": ("setb",),
                      "c_set_a_redacted": (), "c_set_a_nameonly": ()}
            for wave in range(1, w.runs_c + 1):
                for arm in ("c_none", "c_set_a", "c_set_b", "c_set_a_redacted",
                            "c_set_a_nameonly"):
                    r = prof.draw(ra, active[arm])
                    lost = False
                    if ra.random() < rates[arm]:
                        r = [target] + r
                    elif arm == "c_set_a_nameonly" and p_red < 1 and (
                            ra.random() < (p_a - p_red) / (1 - p_red)):
                        lost = True  # recommended under the label instead of the name
                    rec_extra = {}
                    docs = ([] if arm == "c_none" else
                            self.partc[iid]["supplied_domains"][arm.removeprefix("c_")])
                    cited = [d for d in docs if ra.random() < w.doc_cite_share]
                    if docs and not cited:
                        cited = docs[:1]
                    rec_extra = {"n_docs": len(docs),
                                 "n_doc_citations": int(1 + ra.poisson(27)) if cited else 0,
                                 "n_outside_links": int(ra.poisson(w.outside_link_rate))}
                    rec = self._sets_record(arm, item, wave, PART_C_DATE, ra, r, [], cited, docs,
                                            bool(docs), 0, MODELS["opus55_plain"],
                                            extra=rec_extra)
                    rec["link_urls"] = [f"https://memory{k}.example.com/x"
                                        for k in range(rec["n_outside_links"])]
                    if lost and ra.random() < w.label_frac and not rec["empty"]:
                        rec["all_cats"]["x:vendorx"] = "one_of_many"
                        rec["all_order"].append("x:vendorx")

    # ---- the rest
    def scramble(self) -> None:
        """broken_join: every Part A/B answer filed under a random prompt of its wave."""
        rng = self.rng("scramble")
        groups: dict[tuple, list[dict]] = {}
        for r in self.records:
            if r["arm"].startswith("c_"):
                continue
            groups.setdefault((r["arm"], r["wave"]), []).append(r)
        for g in groups.values():
            ids = [r["item_id"] for r in g]
            rng.shuffle(ids)
            for r, i in zip(g, ids):
                r["item_id"] = i

    def rejudge(self) -> list[dict]:
        rng = self.rng("rejudge")
        ok = [r for r in self.records if r["judge_ok"] and not r["empty"]]
        ordered = sorted(ok, key=lambda r: hashlib.sha256(
            f"{SEED}:rejudge:{r['task_id']}".encode()).hexdigest())
        out = []
        for r in ordered[:int(round(0.10 * len(ok)))]:
            cats = {}
            for b, c in r["cats"].items():
                cats[b] = (str(rng.choice(["top_choice", "one_of_many", "generic_mention"]))
                           if rng.random() < self.w.rejudge_flip else c)
            out.append({"task_id": r["task_id"], "cats": cats})
        return out


def generate(w: World, parts: tuple[str, ...] = ("A", "B", "C")) -> dict:
    g = Gen(w)
    prompts = g.prompts()
    if "A" in parts or "B" in parts:
        g.part_ab(prompts)
    items_c = g.part_c_items(prompts)
    if "C" in parts:
        g.part_c(items_c)
    if w.broken_join:
        g.scramble()
    rng = g.rng("automap")
    dmap = [{"category": c, "domain": d, "vendor": v,
             "auto_vendor": (1 - v) if rng.random() < w.automap_error else v}
            for (c, d), v in sorted(g.vendor_domain.items())]
    return {"prompts": prompts, "records": g.records, "domain_map": dmap, "partc": g.partc,
            "rejudge": g.rejudge(), "world": asdict(w)}


def write_world(name: str, raw: Path) -> dict:
    """Write a world's inputs under ``raw`` (the files 20_answers.py --synthetic reads)."""
    if name not in WORLDS:
        raise SystemExit(f"unknown synthetic world {name!r}; choose from {', '.join(WORLDS)}")
    data = generate(WORLDS[name])
    raw.mkdir(parents=True, exist_ok=True)
    with (raw / "prompts.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["item_id", "panel", "category", "intent"])
        wr.writeheader()
        wr.writerows(data["prompts"])
    with (raw / "answers.jsonl").open("w") as f:
        for r in data["records"]:
            f.write(json.dumps(r) + "\n")
    with (raw / "judged_rejudge.jsonl").open("w") as f:
        for r in data["rejudge"]:
            f.write(json.dumps(r) + "\n")
    dmap = raw / "domain_map_signed.csv"
    with dmap.open("w", newline="") as f:
        # vendor_broad / vendor_named (spec deviation 5): copies of the main label here,
        # so the label-set bracket path runs and agrees with the main result.
        wr = csv.DictWriter(f, fieldnames=["category", "domain", "vendor", "auto_vendor",
                                           "vendor_broad", "vendor_named"])
        wr.writeheader()
        wr.writerows([r | {"vendor_broad": r["vendor"], "vendor_named": r["vendor"]}
                      for r in data["domain_map"]])
    sha = hashlib.sha256(dmap.read_bytes()).hexdigest()
    (raw / "audit_d_signoff.json").write_text(json.dumps({
        "signed_by": "synthetic", "date": "2027-01-08", "n_domains": 100, "precision": 0.95,
        "recall": 0.93, "domain_map_sha256": sha}, indent=1))
    (raw / "partc.json").write_text(json.dumps(data["partc"], indent=1))
    items = sorted(data["partc"])
    docs = [{"item_id": items[k % len(items)], "document": k // max(1, len(items)),
             "leftover_clue": k == 0} for k in range(30)] if items else []
    (raw / "audit_g_signoff.json").write_text(json.dumps({
        "signed_by": "synthetic", "date": "2027-01-15", "documents": docs}, indent=1))
    (raw / "world.json").write_text(json.dumps(data["world"], indent=1))
    return data
