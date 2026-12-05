"""Experiment 012 harness: the rules a bug could silently break."""

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "experiments" / "012-source-churn-vs-shortlist" / "harness"
sys.path.insert(0, str(HARNESS))

import arms12  # noqa: E402
import common12  # noqa: E402
import make_panels  # noqa: E402
import spend  # noqa: E402

LOC = {"type": "approximate", "city": "Pittsburgh", "region": "Pennsylvania", "country": "US"}
DOCS = [arms12.Doc("Title one", "one.example", "Body one."),
        arms12.Doc("Title two", "two.example", "Body two.")]


def test_search_off_is_opus55_plain_without_the_tool():
    on = arms12.build_params("opus55_plain", "Which CRM?", date(2026, 12, 1), LOC)
    off = arms12.build_params("opus55_nosearch", "Which CRM?", date(2026, 12, 1), LOC)
    assert on["tools"][0]["user_location"] == LOC
    assert "tools" not in off
    assert {k: v for k, v in on.items() if k != "tools"} == off
    assert off["model"] == "claude-opus-5-5"
    assert off["output_config"] == {"effort": "medium"}
    assert "system" not in off and "thinking" not in off


def test_part_c_none_is_the_search_off_request():
    a = arms12.build_params("c_none", "Q", date(2026, 12, 1), LOC)
    b = arms12.build_params("opus55_nosearch", "Q", date(2026, 12, 1), LOC)
    assert a == b


def test_document_arms_put_documents_first_with_one_cache_breakpoint():
    p = arms12.build_params("c_set_a", "Which CRM?", date(2026, 12, 1), LOC, DOCS)
    content = p["messages"][0]["content"]
    assert [b["type"] for b in content] == ["document", "document", "text"]
    assert content[-1]["text"] == "Which CRM?"  # the unchanged prompt, nothing added
    assert all(b["citations"] == {"enabled": True} for b in content[:2])
    assert "cache_control" not in content[0]
    assert content[1]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert "tools" not in p and "system" not in p
    with pytest.raises(ValueError):
        arms12.build_params("c_set_a", "Q", date(2026, 12, 1), LOC, None)
    with pytest.raises(ValueError):
        arms12.build_params("c_none", "Q", date(2026, 12, 1), LOC, DOCS)


def test_pilot_selection_is_seeded_distinct_and_mixed():
    prompts = [{"item_id": f"b2b_{i:02d}", "category": f"cat{(i - 1) // 2}",
                "intent": "shortlist" if i % 2 else "evaluate"} for i in range(1, 41)]
    a = make_panels.select_pilot(prompts)
    assert a == make_panels.select_pilot(list(reversed(prompts)))
    rows = {p["item_id"]: p for p in prompts}
    assert len(a) == 5 and len({rows[i]["category"] for i in a}) == 5
    assert {rows[i]["intent"] for i in a} == {"shortlist", "evaluate"}


def test_near_duplicate_rule():
    hit, _, _ = make_panels.near_dup("We need a CRM for 45 people. What should we consider?",
                                     "we need a CRM for 45 people, what should we consider")
    assert hit
    miss, _, _ = make_panels.near_dup("Our clinic needs payroll that handles shift differentials.",
                                      "Which observability tool tracks latency across services?")
    assert not miss


def test_openai_cost():
    usage = {"input_tokens": 1_000_000, "input_tokens_details": {"cached_tokens": 500_000},
             "output_tokens": 100_000}
    c = spend.openai_cost("gpt-5.6-terra", usage, 3)
    assert c["tokens"] == pytest.approx(0.5 * 2.0 + 0.5 * 0.2 + 0.1 * 12.0)
    assert c["web_search"] == pytest.approx(0.03)


def test_keys_only_from_this_repo():
    with pytest.raises(SystemExit):
        common12.env_value("OPENAI_API_KEY", ROOT.parent / "spyglasses" / ".env.local")


def test_norm_strips_the_out_of_lexicon_prefix():
    assert common12.norm("x:Help Box") == common12.norm("Help Box") == "helpbox"


def test_search_claim_regex():
    import answers12

    assert answers12.SEARCH_CLAIM.search("I searched for current pricing and found")
    assert answers12.SEARCH_CLAIM.search("Based on my search, the top options are")
    assert not answers12.SEARCH_CLAIM.search("You can search their docs for details.")
    assert not answers12.SEARCH_CLAIM.search("I can't browse the web, but from what I know")


def test_auto_vendor_rule():
    import answers12

    keys = {"acmepay", "zentrix", "helpbox"}
    assert answers12.auto_vendor("acmepay.example", keys) == "acmepay"
    assert answers12.auto_vendor("getacmepay.example", keys) == "acmepay"
    assert answers12.auto_vendor("zentrixhq.example", keys) == "zentrix"
    assert answers12.auto_vendor("reviewsite.example", keys) is None


LEX = common12.instrument010().LEXICON_V3


@pytest.mark.skipif(not LEX.exists(), reason="lexicon v3 is raw data (gitignored)")
def test_redaction_leaves_no_name_alias_or_domain():
    import docsets

    _, aliases, _, _ = common12.lexicon_v3()
    (cat, canon), names = next(((k, v) for k, v in sorted(aliases.items())
                                if len(k[1]) >= 5 and v), (None, None))
    name = sorted(names)[0]
    pats = docsets.term_patterns(cat, canon, {"vendor-site.example"})
    text = (f"Intro sentence. {name} is popular with small teams. See vendor-site.example for "
            f"pricing.\nAnother line without it. Teams like {name}'s reports.")
    red, removed = docsets.redact_sentences(text, pats)
    red = docsets.replace(red, pats)
    assert removed == 3
    assert docsets.hits(red, pats) == 0
    assert "Intro sentence." in red and "Another line without it." in red
    only = docsets.replace(text, pats)
    assert docsets.hits(only, pats) == 0 and docsets.LABEL in only


# ------------------------------------------------ pre-freeze decisions (2026-12-01)


def test_doc_cap_is_12000():
    import docsets

    assert common12.DOC_TOKEN_CAP == 12_000 == docsets.DEFAULT_CAP


def _cand(urls, cited=2):
    return [{"url": u, "cited": i < cited} for i, u in enumerate(urls)]


def test_set_b_excludes_common_pages_and_backfills_other_domains_first():
    import docsets

    a = _cand([f"https://a{i}.example/p" for i in range(10)] + ["https://shared.example/x"])
    b = _cand(["https://www.a0.example/p/", "https://shared.example/x"]  # common (normalized)
              + [f"https://b{i}.example/p" for i in range(8)]  # b's first 10 end here
              + ["https://a1.example/other", "https://c.example/q", "https://d.example/r"])
    sa, sb, info = docsets.plan_sets(a, b, "exclude_common")
    assert len(sa) == 10 and len(sb) == 10
    keys_a = {common12.urlkey(x["url"]) for x in a}
    assert not keys_a & {common12.urlkey(x["url"]) for x in sb}
    assert info["common_pages"] == 2 and info["backfilled"] == 2
    # backfill prefers domains not in set A (c, d) over a1.example
    assert [x["url"] for x in sb if x["backfill"]] == ["https://c.example/q", "https://d.example/r"]
    _, sb2, _ = docsets.plan_sets(a, b, "exclude_common_domains")
    doms_a = {common12.registered_domain(x["url"]) for x in sa}
    assert not doms_a & {common12.registered_domain(x["url"]) for x in sb2}
    _, sb3, _ = docsets.plan_sets(a, b, "as_run")
    assert [x["url"] for x in sb3] == [x["url"] for x in b[:10]]


def test_gemini_hydrogen_rule_resends_then_drops():
    import collect_gemini as g

    assert g.is_hydrogen("4 Hydrogen") and g.is_hydrogen("Gemini 4-hydrogen")
    assert not g.is_hydrogen("3.5 Flash-Lite") and not g.is_hydrogen(None)
    col = lambda m: {"status": "collected", "model": m}  # noqa: E731
    assert g.resolve({}) == ("unsent", 0, None)
    assert g.resolve({0: col("4 Hydrogen")})[0] == "accepted"
    assert g.resolve({0: col("3.5 Flash-Lite")})[:2] == ("resend", 1)
    assert g.resolve({0: col("x"), 1: {"status": "failed"}})[:2] == ("retry", 1)
    assert g.resolve({0: col("x"), 1: {"status": "submitted"}})[0] == "pending"
    assert g.resolve({i: col("x") for i in range(4)})[0] == "dropped"
    state, _, rec = g.resolve({0: col("x"), 1: col("4 Hydrogen"), 2: col("4 Hydrogen")})
    assert state == "accepted" and rec is not None
    assert g.attempt_key("i1", 2, 1) != g.attempt_key("i1", 2, 0)


def test_consumer_draw_excludes_exploration_prompts():
    rows = [{"item_id": f"hp_{i:03d}"} for i in range(60)]
    used = {f"hp_{i:03d}" for i in range(0, 60, 2)}
    pick = make_panels.draw_consumer(rows, used, n=40)
    assert len(pick) == 30 and not {r["item_id"] for r in pick} & used  # all eligible if < n
    pick10 = make_panels.draw_consumer(rows, used, n=10)
    assert {r["item_id"] for r in pick10} <= {r["item_id"] for r in pick}


def test_bridge_sample_is_seeded_per_platform():
    import bridge010

    tasks = [{"task_id": f"{p}|{i}", "platform": p} for p in ("openai", "gemini", "claude")
             for i in range(280)]
    s = bridge010.sample(tasks)
    assert len(s) == 84 and {t["platform"] for t in s} == {"openai", "gemini", "claude"}
    assert s == bridge010.sample(list(reversed(tasks)))


def test_run_schedule_is_twice_daily_new_york(monkeypatch):
    import importlib.util

    monkeypatch.setenv("EXP012_PHASE", "pilot")  # run_wave sets "study"; undone after the test
    spec = importlib.util.spec_from_file_location("run_wave_012", HARNESS.parent / "run_wave.py")
    rw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rw)
    s = {"start": "2026-12-14", "timezone": "America/New_York", "run_times": ["09:00", "21:00"],
         "runs": 6}
    t = rw.run_times(s)
    assert [x.strftime("%m-%d %H:%M") for x in t.values()] == [
        "12-14 09:00", "12-14 21:00", "12-15 09:00", "12-15 21:00", "12-16 09:00", "12-16 21:00"]
    assert all(x.utcoffset().total_seconds() == -5 * 3600 for x in t.values())


def test_cached_part_c_runs_use_the_lower_prior():
    assert spend.claude_batch_prior("c_set_a", 2) < spend.claude_batch_prior("c_set_a", 1)
    assert spend.claude_batch_prior("opus55_plain", 2) == spend.claude_batch_prior("opus55_plain")


def _rows(n_short, n_eval):
    return ([{"item_id": f"s{i:02d}", "prompt_intent": "shortlist"} for i in range(n_short)]
            + [{"item_id": f"e{i:02d}", "prompt_intent": "evaluate"} for i in range(n_eval)])


def test_part_c_draw_alternates_intents_in_seed_order():
    rows = _rows(20, 20)
    allids = {r["item_id"] for r in rows}
    pick = common12.draw_part_c(rows, allids, n=30)
    assert len(pick) == 30 and sum(i.startswith("s") for i in pick) == 15
    # only eligible prompts, and the draw from a superset keeps the seed order
    elig = {i for i in allids if not i.endswith("3")}
    pick2 = common12.draw_part_c(rows, elig, n=30)
    assert set(pick2) <= elig and len(pick2) == 30
    assert common12.draw_part_c(rows, allids, n=10) == common12.draw_part_c(
        list(reversed(rows)), allids, n=10)


def test_part_c_draw_fills_from_the_other_intent_and_takes_all_when_short():
    rows = _rows(20, 20)
    elig = {f"s{i:02d}" for i in range(20)} | {f"e{i:02d}" for i in range(5)}
    pick = common12.draw_part_c(rows, elig, n=20)
    assert len(pick) == 20 and sum(i.startswith("e") for i in pick) == 5
    few = {"s01", "e02", "e03"}
    assert common12.draw_part_c(rows, few, n=30) == sorted(few)
    assert common12.draw_part_c(rows, set(), n=30) == []


def test_part_c_items_refuses_without_eligibility_and_pilot_is_unchanged(monkeypatch, tmp_path):
    monkeypatch.setattr(common12, "PHASE", "study")
    with pytest.raises(SystemExit, match="eligibility"):
        common12.part_c_items(eligibility=tmp_path / "missing.json")
    monkeypatch.setattr(common12, "PHASE", "pilot")
    if common12.PILOT_ITEMS.exists():
        assert common12.part_c_items() == common12.pilot_items()


def test_feasible_is_the_default_pair_rule():
    import docsets

    assert docsets.DEFAULT_PAIR_RULE == "feasible" and docsets.DEFAULT_SETB == "exclude_common"


# ------------------------------------------------ panel lexicons (consumer = 005 headphones)


def _answers(monkeypatch, items):
    """build_tasks over synthetic answers; prompts stubbed (no raw prompt files)."""
    import answers12

    monkeypatch.setattr(common12, "panel_prompts",
                        lambda phase=None: {i: {"text": "Q"} for i, _, _ in items})
    ans = [{"task_id": f"t{i}", "arm": "dfs_chatgpt", "item_id": i, "category": cat,
            "wave": 1, "platform": "openai", "answer": text} for i, cat, text in items]
    return {t["item_id"]: t for t in answers12.build_tasks(ans)}


def test_headphone_lexicon_is_pinned():
    import hashlib

    got = hashlib.sha256(common12.HEADPHONE_LEXICON_FILE.read_bytes()).hexdigest()
    assert got == common12.HEADPHONE_LEXICON_SHA256
    assert len(common12.headphone_lexicon()) == 29


def test_consumer_answer_gets_headphone_tracked_brands(monkeypatch):
    lex = common12.headphone_lexicon()
    (b1, al1), (b2, al2) = list(lex.items())[:2]
    text = f"First pick: {al1[-1].upper()}. Also good: [{b2}](https://x.example/{b1})."
    t = _answers(monkeypatch, [("hp_1", common12.CONSUMER_CATEGORY, text)])["hp_1"]
    assert t["brands"] == [b1, b2]
    assert t["tracked"] == [{"canonical": b1, "aliases": al1}, {"canonical": b2, "aliases": al2}]
    assert common12.lexicon_name(common12.CONSUMER_CATEGORY) == "headphones_005"


@pytest.mark.skipif(not LEX.exists(), reason="lexicon v3 is raw data (gitignored)")
def test_b2b_answer_still_gets_lexicon_v3(monkeypatch):
    import answers12

    _, aliases, cs, _ = common12.lexicon_v3()
    (cat, canon), names = next(((k, v) for k, v in sorted(aliases.items())
                                if len(k[1]) >= 5 and v and not cs.get(k)), (None, None))
    hp = next(iter(common12.headphone_lexicon()))
    t = _answers(monkeypatch, [("b2bn_01", cat, f"We suggest {canon}. Not {hp}.")])["b2bn_01"]
    assert t["brands"] == common12.extract_brands(f"We suggest {canon}.", cat) and canon in t["brands"]
    assert hp not in t["brands"]
    assert t["tracked"][t["brands"].index(canon)]["aliases"] == sorted(names)
    assert common12.lexicon_name(cat) == "v3"
    mapper = answers12.lexicon_mapper(answers12.common010())
    assert mapper({"category": common12.CONSUMER_CATEGORY}, hp) == [hp]
    assert canon in mapper({"category": cat}, canon)


def test_target_class_bounds_scale_with_runs():
    """Spec (2026-12-01): well-known >= 3/4 of none runs, lesser-known <= 1/4."""
    import importlib
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                           / "experiments/012-source-churn-vs-shortlist/harness"))
    docsets = importlib.import_module("docsets")
    assert docsets.target_class_bounds(8) == (6, 2)
    assert docsets.target_class_bounds(4) == (3, 1)


def test_dfs_keyword_encoding_and_length_rule():
    """DataForSEO keyword: % -> %25 first, + -> %2B; over 2000 chars is excluded."""
    import importlib
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                           / "experiments/012-source-churn-vs-shortlist/harness"))
    c = importlib.import_module("common12")
    assert c.dfs_keyword("50% off + more") == "50%25 off %2B more"
    assert c.DFS_MAX_KEYWORD_CHARS == 2000
