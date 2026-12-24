"""Experiment 012 analysis pipeline: bootstrap, decision rules, the approved data rules, gates,
and an end-to-end synthetic run.

The pipeline's ``common.py`` is loaded as ``e12_common`` (never as ``common``, which 010's and
011's tests and the 012 harness use). Nothing here reads real answers; the synthetic worlds
use codes, not brand names, and write only under pytest's temporary directory.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

PIPELINE = (Path(__file__).resolve().parents[1] / "experiments" / "012-source-churn-vs-shortlist"
            / "pipeline")


def _load(name: str, file: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, PIPELINE / file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


C = _load("e12_common", "common.py")
A20 = C.stage("20_answers")
A21 = C.stage("21_audits")
M = C.stage("22_model")
S12 = C.load_module(PIPELINE / "synthetic12.py", "e12_synthetic")


def row(item, wave, R=(), arm="opus55_plain", **kw):
    base = {"task_id": f"{arm}|{item}|w{wave}", "item_id": item, "arm": arm, "wave": wave,
            "category": kw.pop("category", "c1"), "panel": "b2b_new", "intent": "shortlist",
            "run_date": kw.pop("run_date", "2027-01-04"), "R": set(R), "usable": True}
    for k in C.SET_FIELDS:
        base.setdefault(k, set())
    base.update(kw)
    return base


# ------------------------------------------------------------ bootstrap


def test_pooled_dice_point_and_seeded_draws():
    rows = [row("p1", 1, "ab"), row("p1", 2, "ac"), row("p2", 1, "xy"), row("p2", 2, "xy")]
    p = C.Panel([["p1", "p2"]], n_boot=200)
    p.add_pairs("w", C.within_pairs(rows), C.set_value("R"))
    e = p.est("w")
    # p1: 2*1 / 4, p2: 2*2 / 4 -> pooled (2 + 4) / 8
    assert e.point == pytest.approx(6 / 8)
    p2 = C.Panel([["p1", "p2"]], n_boot=200)
    p2.add_pairs("w", C.within_pairs(rows), C.set_value("R"))
    assert np.array_equal(e.raw, p2.est("w").raw)
    assert set(np.unique(np.round(e.draws, 6))) <= {0.5, 0.75, 1.0}


def test_cross_cluster_pairs_use_product_weights():
    rows = [row("p1", 1, "ab", category="c1"), row("p2", 1, "ab", category="c2")]
    p = C.Panel([["p1", "p2"]], n_boot=50)
    p.add_pairs("x", C.cross_category_pairs(rows), C.set_value("R"))
    assert p.est("x").point == pytest.approx(1.0)
    assert p.n_pairs["x"] == 1


def test_decision_rules():
    assert C.eq_verdict(-0.05, 0.05) == "NULL"
    assert C.eq_verdict(0.01, 0.05) == "NEGLIGIBLE"
    assert C.eq_verdict(0.02, 0.2) == "REAL"
    assert C.eq_verdict(-0.12, 0.05) == "INCONCLUSIVE"
    assert C.pos_verdict(-0.2, -0.01) == "OPPOSITE"
    assert C.pos_verdict(0.01, 0.3) == "REAL"
    assert C.margin_verdict(0.11, 0.3) == "SUPPORTED"
    assert C.margin_verdict(0.05, 0.3) == "SMALLER"
    assert C.margin_verdict(-0.01, 0.3) == "NOT_SHOWN"


def test_holm_levels_and_not_tested_members():
    rng = np.random.default_rng(0)
    big = C.Est(0.5, rng.normal(0.5, 0.02, 2000))
    eq = C.Est(0.0, rng.normal(0.0, 0.02, 2000))
    tests = [{"test": "a", "kind": "margin", "est": big, "p": C.p_margin(big)},
             {"test": "b", "kind": "eq", "est": eq, "p": C.p_tost(eq)},
             {"test": "c", "kind": "margin", "est": C.Est.nan(2000), "p": float("nan")}]
    C.holm(tests)
    assert tests[2]["verdict"] == "NOT_TESTED"
    assert {t["holm_m"] for t in tests[:2]} == {2}
    assert sorted(t["ci_level"] for t in tests[:2]) == pytest.approx([0.9, 0.95])
    assert tests[0]["verdict"] == "SUPPORTED" and tests[1]["verdict"] == "NULL"


# ------------------------------------------------------------ approved rules


def test_gemini_keeps_first_hydrogen_attempt_and_drops_slots_never_hydrogen():
    recs = [
        {"task_id": "g|p1|w1", "arm": "dfs_gemini", "item_id": "p1", "wave": 1,
         "model": "3.5 Flash-Lite", "attempt": 0},
        {"task_id": "g|p1|w1|a1", "arm": "dfs_gemini", "item_id": "p1", "wave": 1,
         "model": "4 Hydrogen", "attempt": 1},
        {"task_id": "g|p1|w1|a2", "arm": "dfs_gemini", "item_id": "p1", "wave": 1,
         "model": "4 Hydrogen", "attempt": 2},
        {"task_id": "g|p2|w1", "arm": "dfs_gemini", "item_id": "p2", "wave": 1,
         "model": "3.5 Flash-Lite", "attempt": 0},
        {"task_id": "c|p1|w1", "arm": "opus55_plain", "item_id": "p1", "wave": 1,
         "model": "claude-opus-5-5"},
    ]
    kept, meta = A20.gemini_filter(recs)
    ids = {r["task_id"] for r in kept}
    assert ids == {"g|p1|w1|a1", "c|p1|w1"}
    assert meta["slots"] == 2 and meta["slots_dropped"] == 1 and meta["drop_rate"] == 0.5
    assert meta["answers_other_model"] == 2


def test_h1_retrieved_list_rule():
    rows = []
    for i in range(25):
        for w in range(1, 7):
            # prompts 0-4 lose three runs' lists (3 of 6 left): they drop
            present = not (i < 5 and w <= 3)
            rows.append(row(f"p{i:02d}", w, "ab", arm="dfs_chatgpt", retrieved_present=present))
    e = M.h1_eligible(rows, C.H1_MIN_RUNS, C.H1_MIN_PROMPTS)
    assert e["prompts_kept"] == 20 and e["tested"]
    assert all(r["retrieved_present"] for r in e["rows"])
    e2 = M.h1_eligible([r for r in rows if r["item_id"] >= "p06"], C.H1_MIN_RUNS,
                       C.H1_MIN_PROMPTS)
    assert e2["prompts_kept"] == 19 and not e2["tested"]


def test_frame_row_labels_domains_and_the_redaction_label():
    rec = {"task_id": "c_set_a_nameonly|p1|w1", "arm": "c_set_a_nameonly", "item_id": "p1",
           "wave": 1, "run_date": "2027-01-14", "model": "m", "empty": False, "refusal": False,
           "judge_ok": True, "order": ["b1", "tg"], "cats": {"b1": "one_of_many",
                                                            "tg": "generic_mention"},
           "all_order": ["b1", "tg", C.LABEL_KEY],
           "all_cats": {"b1": "one_of_many", "tg": "generic_mention", C.LABEL_KEY: "one_of_many"},
           "cited_urls": ["https://pub.org/a", "https://b1.com/x", "https://www.google.com/s"],
           "retrieved_urls": [], "link_urls": [], "n_doc_citations": 3, "n_outside_links": 0,
           "n_docs": 2}
    prompt = {"item_id": "p1", "panel": "b2b_new", "category": "c1", "intent": "shortlist"}
    dmap = {("c1", "pub.org"): (0, 1), ("c1", "b1.com"): (1, 1)}
    partc = {"p1": {"target": "tg", "target_class": "lesser_known",
                    "named": {"set_a_nameonly": ["b1"]}}}
    from collections import Counter
    r = A20.frame_row(rec, prompt, dmap, partc, Counter())
    assert r["dom"] == {"pub.org", "b1.com"}          # google.com removed
    assert r["third"] == {"pub.org"} and r["vendor"] == {"b1.com"}
    assert r["third_auto"] == set()                    # automatic label differs
    assert r["target_in_R"] is False and r["label_in_R"] is True and r["described"] is True
    assert r["docs_named"] == {"b1"}


def test_h6_rates_and_classes():
    rows = []
    for i, cls in enumerate(["well_known", "lesser_known"]):
        for w in range(1, 5):
            rows.append(row(f"p{i}", w, arm="c_set_a", target="t", target_class=cls,
                            target_in_R=True, described=True))
            rows.append(row(f"p{i}", w, arm="c_set_a_redacted", target="t", target_class=cls,
                            target_in_R=(w == 1 and cls == "well_known"), described=False))
    h6 = M.h6_est(rows, 200)
    assert h6["all"]["diff"].point == pytest.approx(1 - 1 / 8)
    assert h6["well_known"]["diff"].point == pytest.approx(0.75)
    assert h6["lesser_known"]["diff"].point == pytest.approx(1.0)
    assert h6["h6b"].point == pytest.approx(0.25)


def test_h_pos_c_share_counts_urls_written_from_memory():
    a = [row("p1", w, arm="c_set_a", dom={"x.org", "y.org"}, n_doc_citations=8,
             n_outside_links=2) for w in (1, 2)]
    b = [row("p1", w, arm="c_set_b", dom={"z.org"}) for w in (1, 2)]
    hc = M.h_pos_c_est(a, b, 100)
    assert hc["share"].point == pytest.approx(0.8) and hc["passed_share"]
    assert hc["overlap"].point == 0 and hc["passed_overlap"]


# ------------------------------------------------------------ gates


def test_signoffs_fail_loudly(tmp_path):
    dmap = tmp_path / "domain_map_signed.csv"
    dmap.write_text("category,domain,vendor,auto_vendor\nc1,a.org,0,0\n")
    with pytest.raises(SystemExit, match="Audit D: no sign-off"):
        C.audit_d_signoff(tmp_path, dmap)
    (tmp_path / "audit_d_signoff.json").write_text(json.dumps({
        "signed_by": "x", "date": "d", "n_domains": 100, "precision": 0.95, "recall": 0.95,
        "domain_map_sha256": "0" * 64}))
    with pytest.raises(SystemExit, match="sha256 mismatch"):
        C.audit_d_signoff(tmp_path, dmap)
    with pytest.raises(SystemExit, match="Audit G: no human read"):
        C.audit_g_signoff(tmp_path)
    assert C.instrument_problems(C.Mode("synthetic", "zero")) == []


# ------------------------------------------------------------ end to end


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "INTERIM", tmp_path / "interim")
    monkeypatch.setattr(C, "RESULTS", tmp_path / "results")
    return tmp_path


def _run_world(world: str, n_boot: int = 400):
    mode = C.Mode("synthetic", world)
    rows, meta = A20.build_frame(A20.synthetic_inputs(mode))
    C.write_jsonl(mode.frame_path, rows)
    C.write_jsonl(mode.interim / "rejudge.jsonl", C.read_jsonl(mode.raw / "judged_rejudge.jsonl"))
    C.write_json(mode.meta_path, meta)
    audits = A21.run(mode)
    rep, code = M.run(mode, C.load_frame(mode), audits, n_boot)
    return rep, code, audits


def test_above_sesoi_world_returns_real_on_the_primary_family(sandbox):
    rep, code, audits = _run_world("above_sesoi")
    assert code == 0 and audits["gate_audit_d"] and audits["E"]["passed"]
    v = {r["id"]: r["verdict"] for r in rep.data["primary"]}
    assert v == {"H1_dfs_chatgpt": "SUPPORTED", "H1_opus55_plain": "SUPPORTED", "H3": "REAL",
                 "H5": "REAL", "H6": "REAL"}


def test_broken_join_world_stops_on_h_pos(sandbox):
    rep, code, _ = _run_world("broken_join")
    assert code == 1 and rep.data["h_pos_passed"] is False and "primary" not in rep.data


def test_synthetic_worlds_use_codes_only():
    data = S12.generate(S12.World("t", n_b2b=4, n_consumer=0, n_c=2, runs_a=2, runs_c=2))
    names = {b for r in data["records"] for b in r["order"]}
    assert names and all(n[:3] in ("cat", "h3-", "h3b", "mod", "set", "non") for n in names)


# ------------------------------------------------------------ spec deviation 5: label sets


def test_domain_map_label_sets_fall_back_to_main(tmp_path):
    old = tmp_path / "old.csv"
    old.write_text("category,domain,vendor,auto_vendor\nc1,a.org,0,1\nc1,b.com,1,1\n")
    assert A20.read_domain_map(old) == {("c1", "a.org"): (0, 1, 0, 0),
                                        ("c1", "b.com"): (1, 1, 1, 1)}
    new = tmp_path / "new.csv"
    new.write_text("category,domain,vendor,auto_vendor,vendor_broad,vendor_named\n"
                   "c1,a.org,0,0,1,0\nc1,b.com,1,1,1,0\nc1,c.io,1,1,,\n")
    assert A20.read_domain_map(new) == {("c1", "a.org"): (0, 0, 1, 0),
                                        ("c1", "b.com"): (1, 1, 1, 0),
                                        ("c1", "c.io"): (1, 1, 1, 1)}


def test_frame_row_label_set_variants():
    from collections import Counter
    rec = {"task_id": "dfs_chatgpt|p1|w1", "arm": "dfs_chatgpt", "item_id": "p1", "wave": 1,
           "run_date": "2027-01-04", "model": "m", "empty": False, "refusal": False,
           "judge_ok": True, "order": ["b1"], "cats": {"b1": "top_choice"}, "all_order": ["b1"],
           "all_cats": {"b1": "top_choice"},
           "cited_urls": ["https://pub.org/a", "https://tool.com/x", "https://b1.com/y"],
           "retrieved_urls": ["https://pub.org/b", "https://tool.com/z", "https://other.net/q"],
           "link_urls": []}
    prompt = {"item_id": "p1", "panel": "b2b_new", "category": "c1", "intent": "shortlist"}
    # a 2-tuple map (old shape): every variant equals the main label
    two = {("c1", "pub.org"): (0, 0), ("c1", "tool.com"): (0, 0), ("c1", "b1.com"): (1, 1)}
    unmapped = Counter()
    r = A20.frame_row(rec, prompt, two, {}, unmapped)
    assert r["third"] == r["third_broad"] == r["third_named"] == {"pub.org", "tool.com"}
    assert r["ret3"] == r["ret3_broad"] == r["ret3_named"] == {"pub.org", "tool.com",
                                                                 "other.net"}
    n_unmapped = unmapped["dfs_chatgpt"]
    # broad counts the adjacent tool as a vendor; named drops b1.com (never named)
    four = {("c1", "pub.org"): (0, 0, 0, 0), ("c1", "tool.com"): (0, 0, 1, 0),
            ("c1", "b1.com"): (1, 1, 1, 0)}
    unmapped2 = Counter()
    r = A20.frame_row(rec, prompt, four, {}, unmapped2)
    assert r["third"] == {"pub.org", "tool.com"}
    assert r["third_broad"] == {"pub.org"} and r["ret3_broad"] == {"pub.org", "other.net"}
    assert r["third_named"] == {"pub.org", "tool.com", "b1.com"}
    assert r["ret3_named"] == {"pub.org", "tool.com", "other.net"}
    # the variants do not add to the unmapped count (Audit D's unmapped share)
    assert unmapped2["dfs_chatgpt"] == n_unmapped == 3


def test_label_bracket_fields_and_disagreement(sandbox):
    mode = C.Mode("synthetic", "above_sesoi")
    rows, meta = A20.build_frame(A20.synthetic_inputs(mode))
    C.write_jsonl(mode.frame_path, rows)
    C.write_jsonl(mode.interim / "rejudge.jsonl", C.read_jsonl(mode.raw / "judged_rejudge.jsonl"))
    C.write_json(mode.meta_path, meta)
    audits = A21.run(mode)
    frame = C.load_frame(mode)
    base, _ = M.run(mode, [dict(r) for r in frame], audits, 200)
    # named labels: every retrieved domain a vendor (no retrieved third party at all)
    for r in frame:
        r["ret3_named"] = set()
    rep, code = M.run(mode, frame, audits, 200)
    assert code == 0
    # the main results are unchanged by the variant labels
    for k in ("h_pos", "h_pla", "primary", "secondary", "generalization", "descriptives"):
        assert json.dumps(C.jsonable(rep.data[k])) == json.dumps(C.jsonable(base.data[k]))
    b = {x["id"]: x for x in rep.data["label_bracket"]}
    assert {"H_pos_dfs_chatgpt_third", "H_pla_dfs_chatgpt", "H1_dfs_chatgpt", "H3",
            "H2_dfs_gemini", "H7_opus55_plain"} <= set(b)
    h1 = b["H1_dfs_chatgpt"]
    assert h1["keys"] == {"main": "ret3", "broad": "ret3_broad", "named": "ret3_named"}
    prim = {r["id"]: r for r in rep.data["primary"]}["H1_dfs_chatgpt"]
    assert h1["main"]["estimate"] == prim["estimate"] and h1["main"]["verdict"] == "SUPPORTED"
    assert h1["broad"]["verdict"] == "SUPPORTED" and h1["broad"]["estimate"] == prim["estimate"]
    assert h1["named"]["verdict"] == "NOT_TESTED"   # no retrieved third party: not estimable
    assert h1["holds_under_all_three"] is False
    assert b["H2_dfs_chatgpt"]["keys"]["named"] == "third_named"
    assert b["H2_dfs_chatgpt"]["holds_under_all_three"] is True   # cited sets untouched
    assert b["H3"]["label_free_estimate"] is True and b["H3"]["keys"] is None
    assert b["H_pla_dfs_chatgpt"]["holds_under_all_three"] is False
    md = "\n".join(rep.lines)
    assert "## Label-set bracket (spec deviation 5)" in md and "label sets disagree" in md


def test_audit_d_gate_accepts_a_bracketed_signoff_only(tmp_path):
    dmap = tmp_path / "domain_map_signed.csv"
    dmap.write_text("category,domain,vendor,auto_vendor,vendor_broad,vendor_named\n"
                    "c1,a.org,0,0,0,0\n")
    sha = C.sha256_file(dmap)

    def signoff(**kw):
        (tmp_path / "audit_d_signoff.json").write_text(json.dumps({
            "signed_by": "x", "date": "d", "n_domains": 100, "domain_map_sha256": sha} | kw))
        return C.audit_d_signoff(tmp_path, dmap)["passed"]

    assert signoff(precision=0.95, recall=0.92) is True
    assert signoff(precision=0.94, recall=0.86,
                   gate="Not passed (recall 0.86): conclusions bracketed across three label "
                        "sets") == "bracketed"
    assert signoff(precision=0.94, recall=0.86) is False
    assert signoff(precision=0.94, recall=0.86, gate="not passed") is False
    assert signoff(precision=0.94, recall=0.86, gate="bracket pending; not passed") is False
    # the sha256 check still applies to a bracketed sign-off
    (tmp_path / "audit_d_signoff.json").write_text(json.dumps({
        "signed_by": "x", "date": "d", "n_domains": 100, "precision": 0.94, "recall": 0.86,
        "gate": "not passed, bracketed", "domain_map_sha256": "0" * 64}))
    with pytest.raises(SystemExit, match="sha256 mismatch"):
        C.audit_d_signoff(tmp_path, dmap)


def test_audits_report_a_bracketed_audit_d(sandbox):
    _, _, _ = _run_world("zero", n_boot=50)
    mode = C.Mode("synthetic", "zero")
    dmap = mode.raw / "domain_map_signed.csv"
    sig = mode.raw / "audit_d_signoff.json"
    s = json.loads(sig.read_text())
    sig.write_text(json.dumps(s | {"precision": 0.94, "recall": 0.86,
                                   "gate": "not passed: bracketed across three label sets"}))
    res = A21.run(mode)
    assert res["gate_audit_d"] == "bracketed" and res["D"]["passed"] == "bracketed"
    assert set(res["D"]["label_sets"]) == {"main", "broad", "named"}
    text = "\n".join(A21.report(mode, res))
    assert "Audit D did not reach 0.90" in text and "bracketed across three label sets" in text
    sig.write_text(json.dumps(s | {"precision": 0.94, "recall": 0.86}))
    assert A21.run(mode)["gate_audit_d"] is False
    assert C.sha256_file(dmap) == s["domain_map_sha256"]
