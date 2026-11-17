"""Experiment 013 collectors: SerpApi (cp_search) and DataForSEO (gm_free), offline.

``SMOKE`` is trimmed from the real smoke response (2026-11-17, a non-study prompt, the
SerpApi ``bing_copilot`` engine): ``search_metadata`` without its endpoint URLs, 5 of 11
text blocks, 6 of 10 references with snippets cut. It holds no key. Fake openers stand in
for the network; nothing here sends a request.
"""

import json
import sys
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "experiments" / "013-scraper-vs-subscriber" / "harness"
sys.path.insert(0, str(HARNESS))

import collect_dataforseo as cd  # noqa: E402
import collect_serpapi as cs  # noqa: E402
import exp013  # noqa: E402

SMOKE = json.loads(r"""
{
 "search_metadata": {
  "id": "6afc87aa895c9cf810c72617",
  "status": "Success",
  "created_at": "2026-11-17 16:58:18 UTC",
  "processed_at": "2026-11-17 16:58:18 UTC",
  "total_time_taken": 18.42
 },
 "search_parameters": {
  "engine": "bing_copilot",
  "location_requested": "Pittsburgh,Pennsylvania,United States",
  "location_used": "Pittsburgh,Pennsylvania,United States",
  "q": "What is the tallest building in Pittsburgh?"
 },
 "header": "The U.S. Steel Tower is Pittsburgh’s tallest building, rising 841 feet (256 meters) across 64 stories.",
 "text_blocks": [
  {
   "level": 3,
   "snippet": "🏙️ Key facts",
   "type": "heading"
  },
  {
   "reference_indexes": [
    0,
    3
   ],
   "snippet": "The U.S. Steel Tower stands at 600 Grant Street in Downtown Pittsburgh and was completed in 1970. It has remained the city’s tallest building since then and is ranked as Pittsburgh’s tallest completed structure by architectural height, excluding antenna masts. Wikipedia+1",
   "type": "paragraph"
  },
  {
   "list": [
    {
     "snippet": "Building: U.S. Steel Tower"
    },
    {
     "snippet": "Height: 841 feet (256.3 meters)"
    },
    {
     "reference_indexes": [
      0
     ],
     "snippet": "Notable occupants: U.S. Steel and UPMC have corporate offices in the building. 1"
    }
   ],
   "type": "list"
  },
  {
   "reference_indexes": [
    6
   ],
   "snippet": "The tower was designed by Harrison & Abramovitz and became a defining symbol of Pittsburgh’s industrial and corporate history. Its height reflects the major downtown construction boom of the late 1960s and 1970s, when Pittsburgh added several of its most prominent skyscrapers.",
   "type": "paragraph"
  },
  {
   "formatted": [
    {
     "building": "U.S. Steel Tower",
     "completed": "1970",
     "height": "841 ft / 256 m",
     "rank": "1"
    },
    {
     "building": "BNY Mellon Center",
     "completed": "1983",
     "height": "725 ft / 221 m",
     "rank": "2"
    }
   ],
   "headers": [
    "Rank",
    "Building",
    "Height",
    "Completed"
   ],
   "table": [
    [
     "1",
     "U.S. Steel Tower",
     "841 ft / 256 m",
     "1970"
    ],
    [
     "2",
     "BNY Mellon Center",
     "725 ft / 221 m",
     "1983"
    ]
   ],
   "type": "table"
  }
 ],
 "references": [
  {
   "index": 0,
   "link": "https://en.wikipedia.org/wiki/List_of_tallest_buildings_in_Pittsburgh",
   "snippet": "At 545 feet (166 m), Tower at PNC Plaza, distinguished by it",
   "source": "Wikipedia",
   "title": "List of tallest buildings in Pittsburgh - Wikipedia"
  },
  {
   "index": 1,
   "link": "https://www.wikiwand.com/en/List_of_tallest_buildings_in_Pittsburgh",
   "snippet": "At 545 feet (166 m), Tower at PNC Plaza, distinguished by it",
   "source": "Wikiwand",
   "title": "List of tallest buildings in Pittsburgh - Wikiwand"
  },
  {
   "index": 2,
   "link": "https://www.worldatlas.com/articles/tallest-buildings-in-pittsburgh.html",
   "snippet": "The U.S. Steel Tower is the tallest building in Pittsburgh a",
   "source": "WorldAtlas",
   "title": "Tallest Buildings in Pittsburgh - WorldAtlas"
  },
  {
   "index": 3,
   "link": "https://www.pittsburghbeautiful.com/2023/04/24/tallest-buildings-in-pittsburgh/",
   "snippet": "There are 32 buildings in Pittsburgh over 300 feet tall. The",
   "source": "Pittsburgh Beautiful",
   "title": "What are the Tallest Buildings in Pittsburgh?"
  },
  {
   "index": 6,
   "link": "https://kids.kiddle.co/List_of_tallest_buildings_in_Pittsburgh",
   "snippet": "There are over 125 buildings that are at least 115 feet (35 ",
   "source": "Kids encyclopedia",
   "title": "List of tallest buildings in Pittsburgh Facts for Kids"
  },
  {
   "index": 9,
   "link": "https://profilpelajar.com/en/List_of_tallest_buildings_in_Pittsburgh",
   "snippet": "At 545 feet (166 m), Tower at PNC Plaza, distinguished by it",
   "source": "Portal Informasi Profil Pelajar Kampus",
   "title": "List of tallest buildings in Pittsburgh - profilpelajar.com"
  }
 ],
 "search_information": {}
}
""")

TEXTS = exp013.prompt_texts()
BY_TEXT = {t: i for i, t in TEXTS.items()}


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setenv("EXP013_RAW", str(tmp_path))
    monkeypatch.setattr(exp013, "env_value", lambda name, path=None: f"TESTKEY-{name}")
    monkeypatch.setattr(cd, "POLL_SLEEP_S", 0)
    return tmp_path


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.body).encode()


# ---------------------------------------------------------------- SerpApi normalizer


def test_normalize_serpapi_on_the_smoke_shape():
    n = cs.normalize_serpapi(SMOKE)
    assert n["text"].split("\n") == [
        SMOKE["header"],
        "## 🏙️ Key facts",
        "The U.S. Steel Tower stands at 600 Grant Street in Downtown Pittsburgh and was "
        "completed in 1970. It has remained the city’s tallest building since then and is "
        "ranked as Pittsburgh’s tallest completed structure by architectural height, "
        "excluding antenna masts.",
        "- Building: U.S. Steel Tower",
        "- Height: 841 feet (256.3 meters)",
        "- Notable occupants: U.S. Steel and UPMC have corporate offices in the building.",
        SMOKE["text_blocks"][3]["snippet"],  # cites a reference but shows no chip: kept whole
        "Rank | Building | Height | Completed",
        "1 | U.S. Steel Tower | 841 ft / 256 m | 1970",
        "2 | BNY Mellon Center | 725 ft / 221 m | 1983",
    ]
    assert n["chips"] == ["Wikipedia+1", "1"]
    assert "Wikipedia+1" in n["text_raw"] and "Wikipedia+1" not in n["text"]
    assert [s["url"] for s in n["sources"]] == [r["link"] for r in SMOKE["references"]]
    assert n["sources"][0]["title"] == "List of tallest buildings in Pittsburgh - Wikipedia"
    # cited = references whose 0-based index a block points to (0, 3, 6; not 1, 2 or 9)
    by_index = {r["index"]: r["link"] for r in SMOKE["references"]}
    assert n["cited_urls"] == [by_index[0], by_index[3], by_index[6]]


def test_chip_is_only_stripped_when_it_names_a_reference():
    refs = {0: {"source": "G2"}}
    assert cs._strip_chip("Try HubSpot. G2+2", [0], refs) == ("Try HubSpot.", "G2+2")
    assert cs._strip_chip("Try HubSpot. Salesforce", [0], refs) == ("Try HubSpot. Salesforce", None)
    assert cs._strip_chip("Try HubSpot. G2+2", [], refs) == ("Try HubSpot. G2+2", None)
    assert cs._strip_chip("Prices start at 15", [0], refs) == ("Prices start at 15", None)


def test_assess_usable_rules():
    assert cs.assess(200, SMOKE)[:2] == (True, "")
    assert cs.assess(500, SMOKE)[0] is False
    assert cs.assess(200, None)[1] == "no json body"
    assert cs.assess(200, {"error": "Invalid API key"})[1].startswith("serpapi error")
    bad = dict(SMOKE, search_metadata={"status": "Error"})
    assert cs.assess(200, bad)[1] == "serpapi status Error"
    empty = dict(SMOKE, header="", text_blocks=[])
    assert cs.assess(200, empty)[1] == "empty text"
    err = dict(SMOKE, header="Something went wrong.", text_blocks=[])
    assert cs.assess(200, err)[1] == "error answer"


# ---------------------------------------------------------------- SerpApi runs


class FakeSerpApi:
    """account.json -> ``left``; search.json -> ``plan[item]`` (a list of statuses, one per
    attempt; the last repeats). Records every search's parameters."""

    def __init__(self, left=1000, plan=None):
        self.left, self.plan, self.searches = left, plan or {}, []

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        q = dict(urllib.parse.parse_qsl(url.query))
        if url.path.endswith("account.json"):
            return Resp({"total_searches_left": self.left, "api_key": q["api_key"]})
        self.searches.append(q)
        item = BY_TEXT.get(q["q"], "smoke")
        steps = self.plan.get(item, ["ok"])
        n = sum(1 for s in self.searches if s["q"] == q["q"])
        step = steps[min(n, len(steps)) - 1]
        if step == "500":
            return Resp({"error": "server"}, status=500)
        if step == "error":
            return Resp(dict(SMOKE, header="Something went wrong.", text_blocks=[]))
        return Resp(SMOKE)


def _set_location(raw):
    exp013.write_json(raw / "config.json", {"serpapi_location": "Pittsburgh,Pennsylvania,United States"})


def test_search_once_request_and_ledger_hold_no_key(raw):
    fake = FakeSerpApi()
    rec = cs.search_once("pilot", "b2b_01", TEXTS["b2b_01"], 1, "Pittsburgh,Pennsylvania,United States",
                         "TESTKEY-SERPAPI_API_KEY", opener=fake, log=lambda *_: None)
    q = fake.searches[0]
    assert q == {"engine": "bing_copilot", "q": TEXTS["b2b_01"],
                 "location": "Pittsburgh,Pennsylvania,United States", "no_cache": "true",
                 "api_key": "TESTKEY-SERPAPI_API_KEY"}
    assert rec["usable"] and rec["http_status"] == 200 and rec["serpapi_status"] == "Success"
    assert rec["search_id"] == SMOKE["search_metadata"]["id"]
    assert Path(rec["path"]).name == "b2b_01_a1.json"
    for path in (cs.ledger_path(), Path(rec["path"])):
        assert "TESTKEY" not in path.read_text()


def test_run_day_retries_up_to_three_attempts(raw):
    _set_location(raw)
    items = exp013.items_for("pilot")
    flaky, broken = items[0], items[1]
    fake = FakeSerpApi(plan={flaky: ["500", "error", "ok"], broken: ["error"]})
    summary = cs.run_day("pilot", opener=fake, log=lambda *_: None, pause_s=0)
    att = cs.attempts_by_item("pilot")
    assert len(att[flaky]) == 3 and att[flaky][-1]["usable"]
    assert len(att[broken]) == 3 and not any(r["usable"] for r in att[broken])
    assert all(len(att[i]) == 1 for i in items[2:])
    assert summary == {"day": "pilot", "usable": 9, "expected": 10, "open": 0}
    assert cs.study_searches_used() == 14
    # a usable prompt is never searched again
    before = len(fake.searches)
    cs.run_day("pilot", opener=fake, log=lambda *_: None, pause_s=0)
    assert len(fake.searches) == before


def test_serpapi_guards_refuse_before_any_search(raw):
    _set_location(raw)
    for n in range(exp013.SERPAPI_SEARCH_CAP - 5):
        exp013.append_jsonl(cs.ledger_path(), {"day": "w1", "item_id": f"x{n}", "attempt": 1})
    fake = FakeSerpApi()
    with pytest.raises(cs.SerpApiRefused, match="study cap"):
        cs.run_day("pilot", opener=fake, log=lambda *_: None, pause_s=0)
    assert fake.searches == []
    cs.ledger_path().unlink()
    low = FakeSerpApi(left=15)  # 10 planned + 10 reserve > 15
    with pytest.raises(cs.SerpApiRefused, match="searches left"):
        cs.run_day("pilot", opener=low, log=lambda *_: None, pause_s=0)
    assert low.searches == []


def test_serpapi_needs_a_location(raw):
    with pytest.raises(cs.SerpApiRefused, match="serpapi_location"):
        cs.run_day("pilot", opener=FakeSerpApi(), log=lambda *_: None)


def test_smoke_paths_refuse_study_prompts(raw):
    with pytest.raises(SystemExit, match="study prompt"):
        cs.smoke(prompt=TEXTS["b2b_05"].replace("'", "’"), location="X", opener=FakeSerpApi())
    with pytest.raises(SystemExit, match="study prompt"):
        cd.smoke(prompt=TEXTS["b2b_05"])


def test_find_location_matches_the_canonical_name():
    rows = [{"canonical_name": "Pittsburgh,Pennsylvania,United States", "id": "1"},
            {"canonical_name": "Pittsburgh,Texas,United States", "id": "2"}]
    opener = lambda req, timeout=None: Resp(rows)  # noqa: E731
    assert cs.find_location("pittsburgh, pennsylvania, united states", opener=opener)["id"] == "1"
    with pytest.raises(SystemExit, match="Candidates"):
        cs.find_location("Pittsburgh,Kansas,United States", opener=opener)


# ---------------------------------------------------------------- DataForSEO


class FakeDfs:
    """task_post accepts every task; task_get returns ``plan[item]`` per submission
    ("ok", "error" for the app's error wording, "pending")."""

    def __init__(self, plan=None, cost=0.0024):
        self.plan, self.cost, self.tasks, self.posts, self.gets = plan or {}, cost, {}, [], []

    def __call__(self, req, timeout=None):
        url = req.full_url
        if url.endswith("/task_post"):
            body = json.loads(req.data)
            self.posts.append(body)
            out = []
            for t in body:
                tid = f"t{len(self.tasks)}"
                item = BY_TEXT.get(t["keyword"], "smoke")
                n = sum(1 for v in self.tasks.values() if v[0] == item)
                self.tasks[tid] = (item, n)
                out.append({"id": tid, "status_code": 20100, "status_message": "Task Created.",
                            "cost": self.cost})
            return Resp({"status_code": 20000, "tasks": out})
        tid = url.rsplit("/", 1)[1]
        self.gets.append(tid)
        item, n = self.tasks[tid]
        steps = self.plan.get(item, ["ok"])
        step = steps[min(n, len(steps) - 1)]
        if step == "pending":
            return Resp({"status_code": 20000, "tasks": [{"status_code": 40602, "result": None}]})
        md = "Something went wrong." if step == "error" else "HubSpot and Salesforce. " * 20
        return Resp({"status_code": 20000, "tasks": [{"status_code": 20000, "cost": 0, "result": [
            {"markdown": md, "model": "3.5 Flash-Lite", "sources": [{"url": "https://g2.com"}]}]}]})


def test_dataforseo_payload_is_productions_without_force_web_search(raw):
    fake = FakeDfs()
    assert cd.submit("pilot", opener=fake, log=lambda *_: None) == 10
    posted = fake.posts[0]
    assert [BY_TEXT[t["keyword"]] for t in posted] == exp013.auto_order("pilot", "gemini")
    for t in posted:
        assert "force_web_search" not in t
        assert (t["language_code"], t["location_code"], t["device"], t["os"], t["priority"],
                t["tag"]) == ("en", 2840, "desktop", "windows", 2, "aeo-exp013-pilot")
    recs = exp013.read_jsonl(cd.ledger_path())
    assert len(recs) == 10 and {r["status"] for r in recs} == {"submitted"}
    assert {r["wave"] for r in recs} == {"pilot"} and all(r["intent"] == "b2b" for r in recs)
    assert "TESTKEY" not in cd.ledger_path().read_text()
    # 004's tooling reads the ledger: same record shape
    from aeo_research.dataforseo import Ledger, ledger_stats

    assert len(Ledger(cd.ledger_path()).pending()) == 10
    assert ledger_stats(Ledger(cd.ledger_path())).cost == pytest.approx(0.024)
    # nothing is submitted twice while tasks are live
    assert cd.submit("pilot", opener=fake, log=lambda *_: None) == 0


def test_dataforseo_error_answers_are_resubmitted_at_most_three_times(raw):
    items = exp013.auto_order("pilot", "gemini")
    once, always = items[0], items[1]
    fake = FakeDfs(plan={once: ["error", "ok"], always: ["error"], items[2]: ["pending"]})
    quiet = lambda *_: None  # noqa: E731
    cd.submit("pilot", opener=fake, log=quiet)
    assert cd.collect_once(opener=fake, log=quiet) == 1  # items[2] still pending
    assert cd.open_items("pilot") == [once, always]
    for _ in range(4):
        cd.submit("pilot", opener=fake, log=quiet)
        cd.collect_once(opener=fake, log=quiet)
    subs = cd.submissions("pilot")
    assert subs[once] == 2 and subs[always] == 3
    assert cd.open_items("pilot") == []
    got = cd.collected("pilot")
    assert once in got and always not in got and items[2] not in got
    assert got[once]["model"] == "3.5 Flash-Lite"
    assert Path(got[once]["result_path"]).parent.name == "pilot"
    assert len(cd.pending()) == 1


def test_dataforseo_cost_guard(raw):
    for n in range(10):
        exp013.append_jsonl(cd.ledger_path(), {"task_id": f"old{n}", "wave": "w1", "item_id": f"x{n}",
                                               "status": "collected", "cost": 1.499})
    fake = FakeDfs()
    with pytest.raises(cd.CostCapRefused):
        cd.submit("pilot", opener=fake, log=lambda *_: None)
    assert fake.posts == []
