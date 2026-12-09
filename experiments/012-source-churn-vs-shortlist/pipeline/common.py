"""Shared code for experiment 012's pre-registered pipeline (20_ to 23_, and 12_power).

Implements spec.md §2 to §7 (the spec is not frozen yet; this code is frozen with it).

Modes (every stage takes exactly one):

- confirmatory (default): the study collection under ``data/raw/study/``
  (``run_wave.py`` and the harness write it; ``EXP012_PHASE=study``). Gated: the judge pin, the signed domain map (Audit D at
  0.90 precision and recall, or a sign-off recording that it was not reached and
  that conclusions are bracketed across three label sets: spec deviation 5),
  the Audit G human read for Part C, and the full
  2,000 draws, before any metric is computed.
- ``--pilot``: the 5-prompt pilot under ``data/raw/pilot/``, read through the
  harness modules, read-only. A smoke test of the code, never a finding:
  outputs go to the gitignored ``results/synthetic/pilot_smoke/`` and every
  file says NON-CONFIRMATORY.
- ``--synthetic <world>``: answers with planted structure written by
  ``synthetic12.py`` under ``data/interim/synthetic/<world>/raw/`` and pushed
  through the same code as real data.

Inference (spec §5): pooled Dice retention, prompt-level cluster bootstrap
(prompts drawn with replacement; a pair inside one prompt carries the prompt's
drawn count, a pair across two prompts the product of their counts), 2,000
draws, seed 20261103, 90% percentile intervals, contrasts draw by draw.
Rates (H6, H8, H9) are pooled ratios of per-prompt sums under the same draws.

Module name: scripts load this file as ``e12_common`` (``load_common()``), so it
never shadows experiment 010's ``common`` that the harness imports by name.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# ----------------------------------------------------------------- paths

PIPELINE = Path(__file__).resolve().parent
EXP = PIPELINE.parent
EXPERIMENTS = EXP.parent
REPO = EXPERIMENTS.parent
RAW = EXP / "data" / "raw"
MAIN_RAW = RAW / "study"  # the harness's study phase (run_wave.py)
PILOT_RAW = RAW / "pilot"
INTERIM = EXP / "data" / "interim"
RESULTS = EXP / "results"
HARNESS = EXP / "harness"
JUDGE_PIN = HARNESS / "judge_pin.json"

# ------------------------------------------------------------- constants

SEED = 20261103          # spec header (proposed freeze seed)
N_BOOT = 2000            # spec §5
ALPHA = 0.10             # two-sided level of every reported interval (90%)
FAMILY_ALPHA = 0.05      # Holm, one-sided, over the primary family (as 010)
MARGIN = 0.10            # H1: R retention minus retrieved third-party retention > 0.10
EQ_BAND = 0.10           # H3, H3b, H5, H2, H_pla: the +/-0.10 band; the H6 decision table
H6_SESOI = 0.10          # H6 smallest effect of interest (shortlist rate)
H7_BAND = 0.05           # H7: same-day minus next-day source retention, +/-0.05
H_POS_MIN = 0.10         # H_pos: within minus cross-category retention
H_POS_C_DOC_SHARE = 0.80  # H_pos_C: document citations / all pointed-to sources
H_POS_C_OVERLAP = 0.30    # H_pos_C: set_a x set_b cited-domain overlap must be below

#: H1 on ChatGPT (Jim, 2026-12-01): an answer without ``search_results`` leaves
#: the retrieved-list contrast; a prompt with fewer than 4 of its 6 runs left
#: drops; fewer than 20 of 40 prompts left -> ChatGPT H1 "not tested". The same
#: rule is applied to the Claude API's retrieved list (``evaluated_urls``).
H1_MIN_RUNS = 4
H1_MIN_PROMPTS = 20

AUDIT_A_MIN_SHARE = 0.95  # 010: at least 38 of 40 tasks non-empty per platform and wave
AUDIT_D_MIN = 0.90        # precision and recall of the signed domain map
AUDIT_E_MIN = 0.90        # judge test-retest category agreement
AUDIT_E_SHARE = 0.10
AUDIT_G_SAMPLE = 30       # redacted documents read by a person
AUDIT_H_MIN_COVERAGE = 0.70
AUDIT_H_MAX_DOC_GAP = 2

#: Collection-side decisions recorded with the analysis (Jim, 2026-12-01).
DOC_CAP_TOKENS = 12000
SET_B_EXCLUDES_SET_A_PAGES = True

#: Gemini (Jim, 2026-12-01): only answers whose reported model is Gemini 4
#: "Hydrogen" are analyzed; the collector resends others; a slot never
#: answered by Hydrogen is dropped (Audit F reports the rate).
GEMINI_MODEL = re.compile(r"hydrogen", re.I)

#: The neutral label docsets.py writes for the redacted target ("Vendor X"),
#: as 010's build_rows keys an out-of-lexicon judge name.
LABEL_KEY = "x:vendorx"
#: Not a source (Gemini shopping cards link to google.com/search).
EXCLUDE_DOMAINS = {"google.com"}

CATS = ("top_choice", "one_of_many", "generic_mention", "cautioned_against")
REC = ("top_choice", "one_of_many")

# ------------------------------------------------------------------ arms

PART = {"dfs_chatgpt": "A", "dfs_gemini": "A", "opus55_plain": "A", "opus55_nosearch": "B",
        "openai_search": "B", "openai_nosearch": "B", "c_none": "C", "c_set_a": "C",
        "c_set_b": "C", "c_set_a_redacted": "C", "c_set_a_nameonly": "C"}
PART_A_ARMS = ("dfs_chatgpt", "dfs_gemini", "opus55_plain")
SEARCH_ON = ("dfs_chatgpt", "dfs_gemini", "opus55_plain", "openai_search")
SEARCH_OFF = ("opus55_nosearch", "openai_nosearch", "c_none")
DOC_ARMS = ("c_set_a", "c_set_b", "c_set_a_redacted", "c_set_a_nameonly")
PART_C_ARMS = ("c_none",) + DOC_ARMS
LABEL = {"dfs_chatgpt": "ChatGPT", "dfs_gemini": "Gemini", "opus55_plain": "Claude API",
         "opus55_nosearch": "Claude API, search off", "openai_search": "OpenAI API",
         "openai_nosearch": "OpenAI API, search off", "c_none": "Part C none",
         "c_set_a": "Part C set A", "c_set_b": "Part C set B",
         "c_set_a_redacted": "Part C set A redacted", "c_set_a_nameonly": "Part C set A name-only"}
#: H1 platforms (spec §4): ChatGPT and the Claude API, on retrieved lists.
H1_ARMS = ("dfs_chatgpt", "opus55_plain")
#: Platforms with cited third-party sources (H2, H7, H_pos on third party).
SOURCE_ARMS = ("dfs_chatgpt", "dfs_gemini", "opus55_plain")
PRIMARY_PANEL = "b2b_new"
GENERAL_PANEL = "consumer"

#: Frame fields that hold sets (lists on disk).
SET_FIELDS = ("R", "R_all", "M", "M_all", "dom", "third", "vendor", "ret", "ret3", "retv",
              "third_auto", "ret3_auto", "third_broad", "ret3_broad", "third_named",
              "ret3_named", "url", "link_domains", "docs_named")

#: Spec deviation 5 (Jim, 2026-12-08): every confirmatory result that uses vendor or
#: third-party sets is computed under three label sets from ``domain_map_signed.csv``:
#: ``vendor`` (main), ``vendor_broad`` (adjacent-job tools also vendors) and
#: ``vendor_named`` (the original "named in answers" rule). Frame keys per set.
LABEL_SETS = {
    "main": {"third": "third", "ret3": "ret3"},
    "broad": {"third": "third_broad", "ret3": "ret3_broad"},
    "named": {"third": "third_named", "ret3": "ret3_named"},
}
LABEL_SET_COLUMNS = {"main": "vendor", "broad": "vendor_broad", "named": "vendor_named"}

# ------------------------------------------------------------------ modes


@dataclass(frozen=True)
class Mode:
    kind: str                 # confirmatory | pilot | synthetic
    world: str | None = None

    @property
    def confirmatory(self) -> bool:
        return self.kind == "confirmatory"

    @property
    def raw(self) -> Path:
        if self.kind == "synthetic":
            return INTERIM / "synthetic" / str(self.world) / "raw"
        return PILOT_RAW if self.kind == "pilot" else MAIN_RAW

    @property
    def interim(self) -> Path:
        if self.kind == "synthetic":
            return INTERIM / "synthetic" / str(self.world)
        return INTERIM / ("pilot_smoke" if self.kind == "pilot" else "main")

    @property
    def results(self) -> Path:
        if self.kind == "synthetic":
            return RESULTS / "synthetic" / str(self.world)
        if self.kind == "pilot":
            return RESULTS / "synthetic" / "pilot_smoke"
        return RESULTS

    @property
    def frame_path(self) -> Path:
        return self.interim / "answers.jsonl"

    @property
    def meta_path(self) -> Path:
        return self.interim / "meta.json"

    @property
    def tag(self) -> str:
        if self.kind == "synthetic":
            return f" (SYNTHETIC/{self.world})"
        if self.kind == "pilot":
            return " (PILOT SMOKE TEST: NON-CONFIRMATORY, 5 prompts, code check only)"
        return ""

    @property
    def h1_min_runs(self) -> int:
        # the pilot ran 3 Part A runs per prompt; the rule is scaled so the path runs
        return 2 if self.kind == "pilot" else H1_MIN_RUNS

    @property
    def h1_min_prompts(self) -> int:
        return 1 if self.kind == "pilot" else H1_MIN_PROMPTS


def add_mode_args(ap: argparse.ArgumentParser) -> None:
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--synthetic", default=None, metavar="WORLD",
                   help="run on a synthetic world (synthetic12.WORLDS)")
    g.add_argument("--pilot", action="store_true",
                   help="smoke test on the 5-prompt pilot (non-confirmatory)")


def mode_from_args(a: argparse.Namespace) -> Mode:
    if a.synthetic:
        return Mode("synthetic", a.synthetic)
    if a.pilot:
        return Mode("pilot")
    return Mode("confirmatory")


def refuse(problems: list[str], who: str, code: int = 3) -> None:
    print(f"{who}: REFUSING to run:", file=sys.stderr)
    for p in problems:
        print(f"  - {p}", file=sys.stderr)
    raise SystemExit(code)


# --------------------------------------------------------------------- io


def load_module(path: Path, name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def stage(name: str):
    """A numbered pipeline script as a module (``stage("22_model")``)."""
    return load_module(PIPELINE / f"{name}.py", f"e12_{name}")


def read_jsonl(path: Path) -> list[dict]:
    with Path(path).open() as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for r in rows:
            f.write(json.dumps(jsonable(r), ensure_ascii=False) + "\n")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, set):
        return sorted(jsonable(v) for v in x)
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(obj), indent=1, ensure_ascii=False) + "\n")


def rank_key(unit: str, seed: int = SEED) -> str:
    return hashlib.sha256(f"{seed}:{unit}".encode()).hexdigest()


def load_frame(mode: Mode, *, include_unusable: bool = False) -> list[dict]:
    if not mode.frame_path.exists():
        raise SystemExit(f"no answer frame at {mode.frame_path}; run 20_answers.py first")
    rows = read_jsonl(mode.frame_path)
    for r in rows:
        for k in SET_FIELDS:
            r[k] = set(r.get(k) or ())
    return rows if include_unusable else [r for r in rows if r["usable"]]


def by_arm(rows: list[dict], arm: str, panel: str | None = PRIMARY_PANEL,
           items: set[str] | None = None) -> list[dict]:
    return [r for r in rows if r["arm"] == arm and (panel is None or r["panel"] == panel)
            and (items is None or r["item_id"] in items)]


# ------------------------------------------------------------------ pairs

Pair = tuple[dict, dict]


def within_pairs(rows: list[dict]) -> list[Pair]:
    """Same prompt, same arm, different runs (waves)."""
    g: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        g[(r["arm"], r["item_id"])].append(r)
    out = []
    for grp in g.values():
        grp = sorted(grp, key=lambda r: (r["wave"], r["task_id"]))
        out += [(x, y) for x, y in itertools.combinations(grp, 2) if x["wave"] != y["wave"]]
    return out


def cross_arm_pairs(rows_a: list[dict], rows_b: list[dict]) -> list[Pair]:
    """Same prompt, one answer from each arm, any runs."""
    g: dict[str, list[dict]] = defaultdict(list)
    for r in rows_b:
        g[r["item_id"]].append(r)
    return [(x, y) for x in rows_a for y in g.get(x["item_id"], [])]


def cross_category_pairs(rows: list[dict]) -> list[Pair]:
    """H_pos: same arm, same wave, different categories."""
    g: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        g[(r["arm"], r["wave"])].append(r)
    out = []
    for grp in g.values():
        out += [(x, y) for x, y in itertools.combinations(grp, 2)
                if x["category"] != y["category"]]
    return out


def between_pairs(rows: list[dict]) -> list[Pair]:
    """Chance baseline (§7.4): same arm, same wave, same category, different prompts."""
    g: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        g[(r["arm"], r["wave"], r["category"])].append(r)
    out = []
    for grp in g.values():
        out += [(x, y) for x, y in itertools.combinations(grp, 2) if x["item_id"] != y["item_id"]]
    return out


def placebo_halves(rows: list[dict]) -> dict[str, str]:
    """H_pla: prompts split at random within intent (010 deviation 4), seeded order."""
    strata: dict[object, set[str]] = defaultdict(set)
    for r in rows:
        strata[r.get("intent")].add(r["item_id"])
    out = {}
    for items in strata.values():
        order = sorted(items, key=lambda i: rank_key(f"placebo:{i}"))
        half = len(order) // 2
        out.update({i: ("A" if k < half else "B") for k, i in enumerate(order)})
    return out


def dice_nd(a: set, b: set) -> tuple[int, int]:
    return 2 * len(a & b), len(a) + len(b)


def jaccard(a: set, b: set) -> float:
    u = a | b
    return len(a & b) / len(u) if u else float("nan")


# ------------------------------------------------------------- bootstrap


def boot_weights(strata: list[int], n_boot: int, seed: int = SEED) -> np.ndarray:
    """Cluster counts per draw: each stratum's clusters drawn with replacement."""
    rng = np.random.default_rng(seed)
    parts = [rng.multinomial(k, np.full(k, 1 / k), size=n_boot) for k in strata if k]
    if not parts:
        return np.zeros((n_boot, 0))
    return np.concatenate(parts, axis=1).astype(float)


@dataclass
class Est:
    """Point estimate plus bootstrap draws (NaN kept so contrasts align draw by draw)."""
    point: float
    raw: np.ndarray

    @property
    def draws(self) -> np.ndarray:
        return self.raw[~np.isnan(self.raw)]

    def ci(self, alpha: float = ALPHA) -> tuple[float, float]:
        d = self.draws
        if d.size == 0 or not np.isfinite(self.point):
            return float("nan"), float("nan")
        lo, hi = np.quantile(d, [alpha / 2, 1 - alpha / 2])
        return float(lo), float(hi)

    def __sub__(self, other: Est) -> Est:
        return Est(self.point - other.point, self.raw - other.raw)

    def __add__(self, other: Est) -> Est:
        return Est(self.point + other.point, self.raw + other.raw)

    def scale(self, k: float) -> Est:
        return Est(self.point * k, self.raw * k)

    @staticmethod
    def nan(n_boot: int) -> Est:
        return Est(float("nan"), np.full(n_boot, np.nan))


ValueFn = Callable[[dict, dict], tuple[float, float]]


def set_value(key: str) -> ValueFn:
    return lambda x, y: dice_nd(x[key], y[key])


class Panel:
    """One resampling frame over prompts: bootstrap counts and named statistics.

    ``add_pairs``: pooled ratio over answer pairs (Dice by default).
    ``add_rate``: pooled ratio of per-prompt numerators and denominators.
    ``add_mean``: mean of a per-prompt value over prompts where it is defined.
    Every statistic in one panel uses the same draws, so contrasts are draw by draw.
    """

    def __init__(self, strata: list[list[str]], *, n_boot: int = N_BOOT, seed: int = SEED):
        self.units = [u for s in strata for u in s]
        self.idx = {u: i for i, u in enumerate(self.units)}
        self.n = len(self.units)
        self.n_boot = n_boot
        self.W = boot_weights([len(s) for s in strata], n_boot, seed)
        self.stats: dict[str, tuple] = {}
        self.n_pairs: dict[str, int] = {}

    def add_pairs(self, name: str, pairs: list[Pair], value: ValueFn) -> None:
        n = self.n
        same = np.zeros((2, n))
        diff = np.zeros((2, n, n))
        has_diff = False
        kept = 0
        for x, y in pairs:
            i, j = self.idx.get(x["item_id"]), self.idx.get(y["item_id"])
            if i is None or j is None:
                continue
            num, den = value(x, y)
            kept += 1
            if i == j:
                same[0, i] += num
                same[1, i] += den
            else:
                diff[0, i, j] += num
                diff[1, i, j] += den
                has_diff = True
        self.stats[name] = ("ratio", same, diff if has_diff else None)
        self.n_pairs[name] = kept

    def add_rate(self, name: str, num: dict[str, float], den: dict[str, float]) -> None:
        same = np.zeros((2, self.n))
        for u, v in num.items():
            if u in self.idx:
                same[0, self.idx[u]] += v
        for u, v in den.items():
            if u in self.idx:
                same[1, self.idx[u]] += v
        self.stats[name] = ("ratio", same, None)
        self.n_pairs[name] = int(sum(den.values()))

    def add_mean(self, name: str, values: dict[str, float]) -> None:
        v = np.full(self.n, np.nan)
        for u, x in values.items():
            if u in self.idx:
                v[self.idx[u]] = x
        self.stats[name] = ("mean", v, None)
        self.n_pairs[name] = int(np.isfinite(v).sum())

    def _eval(self, name: str, W: np.ndarray) -> np.ndarray:
        kind, a, d = self.stats[name]
        if kind == "mean":
            ok = np.isfinite(a)
            if not ok.any():
                return np.full(W.shape[0], np.nan)
            num = W[:, ok] @ a[ok]
            den = W[:, ok].sum(1)
        else:
            num = W @ a[0]
            den = W @ a[1]
            if d is not None:
                num = num + np.einsum("bi,ij,bj->b", W, d[0], W)
                den = den + np.einsum("bi,ij,bj->b", W, d[1], W)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)

    def est(self, name: str) -> Est:
        if name not in self.stats or self.n == 0:
            return Est.nan(self.n_boot)
        return Est(float(self._eval(name, np.ones((1, self.n)))[0]), self._eval(name, self.W))


# ------------------------------------------------------------- decisions

MARGIN_LABELS = {
    "SUPPORTED": "Supported: larger by more than the margin",
    "SMALLER": "Larger, possibly by less than the margin",
    "NOT_SHOWN": "Not shown",
    "NA": "Not estimable",
    "NOT_TESTED": "Not tested",
}
EQ_LABELS = {
    "NULL": "Practically equivalent: publishable null",
    "NEGLIGIBLE": "Detectable but negligible",
    "REAL": "Real effect: report it, revise the thesis",
    "INCONCLUSIVE": "Inconclusive: do not claim a null",
    "OPPOSITE": "Opposite direction (interval below 0): not supported",
    "NA": "Not estimable",
    "NOT_TESTED": "Not tested",
}
DECISION_TABLE = """| Result | Conclusion |
|---|---|
| Interval inside the band | Practically equivalent: publishable null |
| Interval excludes 0, extends beyond the band | Real effect: report it, revise the thesis |
| Interval excludes 0, inside the band | Detectable but negligible |
| Interval wider than the band and includes 0 | Inconclusive: do not claim a null |

H1 is a margin test (one-sided, H0: gap <= 0.10): supported when the lower bound is above
0.10. H6 and H6b are one-sided (greater than 0): supported when the lower bound is above 0;
they also get the four-way reading above with the 0.10 SESOI, and an interval wholly below 0
reads "opposite direction" (not a real effect in the hypothesized direction)."""


def _nan(*xs: float) -> bool:
    return any(not np.isfinite(x) for x in xs)


def margin_verdict(lo: float, hi: float, margin: float = MARGIN) -> str:
    if _nan(lo, hi):
        return "NA"
    if lo > margin:
        return "SUPPORTED"
    return "SMALLER" if lo > 0 else "NOT_SHOWN"


def eq_verdict(lo: float, hi: float, band: float = EQ_BAND) -> str:
    """Spec §5 decision table."""
    if _nan(lo, hi):
        return "NA"
    inside = lo > -band and hi < band
    nonzero = lo > 0 or hi < 0
    if inside:
        return "NEGLIGIBLE" if nonzero else "NULL"
    return "REAL" if nonzero else "INCONCLUSIVE"


def pos_verdict(lo: float, hi: float, sesoi: float = H6_SESOI) -> str:
    """One-sided tests (H6, H6b): the §5 table read in the hypothesized direction.

    An interval wholly below 0 is OPPOSITE (not support, and not a REAL effect in
    the hypothesized direction); otherwise the four-way table at the SESOI.
    """
    if _nan(lo, hi):
        return "NA"
    if hi < 0:
        return "OPPOSITE"
    return eq_verdict(lo, hi, sesoi)


def p_margin(e: Est, margin: float = MARGIN) -> float:
    """One-sided margin test p: share of draws at or below the margin."""
    d = e.draws
    return float((d <= margin).mean()) if d.size else float("nan")


def p_tost(e: Est, band: float = EQ_BAND) -> float:
    """TOST p: the larger of the two tail shares at the band edges."""
    d = e.draws
    return float(max((d <= -band).mean(), (d >= band).mean())) if d.size else float("nan")


def p_positive(e: Est) -> float:
    """One-sided p for 'greater than 0': share of draws at or below 0."""
    d = e.draws
    return float((d <= 0).mean()) if d.size else float("nan")


def holm(tests: list[dict]) -> list[dict]:
    """Holm step-down over the tested members of the primary family.

    Each test dict carries ``p`` (its one-sided or TOST p), ``est`` (Est) and
    ``kind`` (margin | eq | positive). Ranked by p; rank k gets alpha_k =
    FAMILY_ALPHA / (m - k + 1) and its verdict from the two-sided interval at
    level 1 - 2 alpha_k (010's convention). Untestable members (``p`` NaN,
    "not tested") are left out of m.
    """
    live = [t for t in tests if np.isfinite(t.get("p", float("nan")))]
    m = len(live)
    running = 0.0
    for rank, t in enumerate(sorted(live, key=lambda t: t["p"]), start=1):
        a_k = FAMILY_ALPHA / (m - rank + 1)
        lo, hi = t["est"].ci(2 * a_k)
        running = max(running, min(1.0, (m - rank + 1) * t["p"]))
        if t["kind"] == "margin":
            v = margin_verdict(lo, hi, MARGIN)
        elif t["kind"] == "positive":
            v = pos_verdict(lo, hi)
        else:
            v = eq_verdict(lo, hi, EQ_BAND)
        t.update({"holm_rank": rank, "holm_m": m, "holm_alpha": a_k, "ci_level": 1 - 2 * a_k,
                  "lo_holm": lo, "hi_holm": hi, "p_holm": running, "verdict": v})
        if t["kind"] == "positive":
            t["supported"] = bool(np.isfinite(lo) and lo > 0)
    for t in tests:
        t.setdefault("verdict", "NOT_TESTED")
    return tests


def fmt(x, nd: int = 2) -> str:
    try:
        return f"{x:.{nd}f}" if x is not None and np.isfinite(x) else "n/a"
    except TypeError:
        return "n/a"


def fmt_ci(est: float, lo: float, hi: float, nd: int = 2) -> str:
    return f"{fmt(est, nd)} [{fmt(lo, nd)}, {fmt(hi, nd)}]"


def label_of(v: str, kind: str) -> str:
    return (MARGIN_LABELS if kind == "margin" else EQ_LABELS).get(v, v)


# ------------------------------------------------------------------ gates


def instrument_problems(mode: Mode, need_part_c: bool = True) -> list[str]:
    """What must exist before a confirmatory metric is computed (spec §2, §5)."""
    if not mode.confirmatory:
        return []
    out = []
    if not JUDGE_PIN.exists():
        out.append(f"judge pin missing: {JUDGE_PIN}")
    sig = mode.raw / "audit_d_signoff.json"
    dmap = mode.raw / "domain_map_signed.csv"
    if not sig.exists() or not dmap.exists():
        out.append(f"Audit D: the signed domain map ({dmap.name}) and its sign-off "
                   f"({sig.name}) must exist under {mode.raw}")
    if need_part_c and not (mode.raw / "audit_g_signoff.json").exists():
        out.append("Audit G: the human read of 30 redacted documents (audit_g_signoff.json) "
                   "is missing")
    return out


def audit_d_signoff(raw: Path, dmap: Path) -> dict:
    """Read and check the Audit D sign-off. Raises SystemExit when absent or failing."""
    sig = raw / "audit_d_signoff.json"
    if not sig.exists():
        raise SystemExit(f"Audit D: no sign-off at {sig}. A person must label 100 held-back, "
                         "appearance-weighted domains blind and record precision and recall.")
    s = json.loads(sig.read_text())
    probs = []
    for k in ("signed_by", "date", "n_domains", "precision", "recall", "domain_map_sha256"):
        if s.get(k) in (None, ""):
            probs.append(f"field {k!r} missing")
    if not probs and s["domain_map_sha256"] != sha256_file(dmap):
        probs.append("domain map changed after sign-off (sha256 mismatch)")
    if probs:
        raise SystemExit("Audit D sign-off invalid: " + "; ".join(probs))
    s["passed"] = audit_d_gate(s)
    return s


def audit_d_gate(s: dict) -> bool | str:
    """The Audit D gate (spec §2, as replaced by spec deviation 5).

    ``True`` when precision and recall both reach 0.90. Otherwise ``"bracketed"``
    (truthy: the run proceeds) when the sign-off's ``gate`` field starts with
    "not passed" and mentions the bracket, i.e. the person recorded that the
    0.90 gate was not reached and every vendor / third-party conclusion is
    bracketed across the three label sets (``LABEL_SETS``). Any other failing
    sign-off is ``False`` and stops the confirmatory run.
    """
    if s["precision"] >= AUDIT_D_MIN and s["recall"] >= AUDIT_D_MIN:
        return True
    gate = str(s.get("gate") or "").strip().lower()
    if gate.startswith("not passed") and "bracket" in gate:
        return "bracketed"
    return False


def audit_g_signoff(raw: Path) -> dict:
    sig = raw / "audit_g_signoff.json"
    if not sig.exists():
        raise SystemExit(f"Audit G: no human read at {sig}. A person reads {AUDIT_G_SAMPLE} "
                         "redacted documents for leftover clues and records each verdict.")
    s = json.loads(sig.read_text())
    docs = s.get("documents") or []
    if not s.get("signed_by") or not s.get("date") or len(docs) < AUDIT_G_SAMPLE:
        raise SystemExit(f"Audit G sign-off invalid: needs signed_by, date and at least "
                         f"{AUDIT_G_SAMPLE} documents read (found {len(docs)})")
    return s


def load_common():
    """This module under its unique name (for scripts that load it by path)."""
    return sys.modules[__name__]
