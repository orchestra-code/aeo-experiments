"""Experiment 013 export checker (harness/exports.py): what a parsing bug could silently break.

The Gemini .docx fixtures are built here with zipfile, in the paragraph structure of a real
Gemini -> Google Docs -> Word export (title, chat link, italic "User prompt:", "Response:",
answer with heading, numbered items and a table, "Sources" with hyperlinked items, then a
second turn). The Copilot CSV fixtures follow the one real header we have seen.
"""

import ast
import csv
import io
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "experiments" / "013-scraper-vs-subscriber" / "harness"
sys.path.insert(0, str(HARNESS))

import exp013  # noqa: E402
import exports  # noqa: E402

PROMPTS = exp013.prompt_texts()
P1, P6, P9, P14 = (PROMPTS[i] for i in ("b2b_01", "b2b_06", "b2b_09", "b2b_14"))
LONG = ("HubSpot, Salesforce and Pipedrive are worth a look. " * 8).strip()

# ---------------------------------------------------------------- docx builder

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _run(text, italic=False):
    rpr = "<w:rPr><w:i/></w:rPr>" if italic else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{_esc(text)}</w:t></w:r>'


def _p(*runs, style=None, numbered=False):
    ppr = ""
    if style or numbered:
        inner = f'<w:pStyle w:val="{style}"/>' if style else ""
        if numbered:
            inner += '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
        ppr = f"<w:pPr>{inner}</w:pPr>"
    return f"<w:p>{ppr}{''.join(runs)}</w:p>"


def _link(rid, text):
    return f'<w:hyperlink r:id="{rid}">{_run(text)}</w:hyperlink>'


def make_docx(turns, chat_id="abc123", title="CRM options"):
    """``turns``: [(prompt, [answer paragraphs xml], [(title, url)])]."""
    rels = {"rId1": f"https://gemini.google.com/app/{chat_id}"}
    body = [
        _p(_run(title), style="Heading1"),
        _p(_link("rId1", rels["rId1"])),
        _p(),
    ]
    for n, (prompt, answer, sources) in enumerate(turns):
        body.append(_p(_run("User prompt: ", italic=True), _run(prompt, italic=True)))
        body += answer
        if sources:
            body.append(_p(_run("Sources")))
            for k, (stitle, url) in enumerate(sources):
                rid = f"rId{10 + 10 * n + k}"
                rels[rid] = url
                body.append(_p(_link(rid, stitle), numbered=True))
        body.append(_p())
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{"".join(body)}'
           f"<w:sectPr/></w:body></w:document>")
    rel_xml = "".join(
        f'<Relationship Id="{k}" Type="{R}/hyperlink" Target="{_esc(v)}" TargetMode="External"/>'
        for k, v in rels.items())
    rels_doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f"{rel_xml}</Relationships>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", rels_doc)
    return buf.getvalue()


def rich_answer(first="Here are some options."):
    table = ("<w:tbl>"
             "<w:tr><w:tc>" + _p(_run("Tool")) + "</w:tc><w:tc>" + _p(_run("Price")) + "</w:tc></w:tr>"
             "<w:tr><w:tc>" + _p(_run("Pipedrive")) + "</w:tc><w:tc>" + _p(_run("$15")) + "</w:tc></w:tr>"
             "</w:tbl>")
    return [
        _p(_run("Response: "), _run(first)),
        _p(_run("Top picks"), style="Heading3"),
        _p(_run("HubSpot: easy billing sync."), numbered=True),
        _p(_run("Salesforce"), numbered=True),
        table,
        _p(_run(LONG)),
    ]


def simple_answer(text):
    return [_p(_run("Response: " + text))]


SOURCES = [("Best CRMs - G2", "https://www.g2.com/categories/crm"),
           ("CRM guide", "https://example.com/crm_guide?a=1&b=2")]


# ---------------------------------------------------------------- normalization


def test_normalize_prompt_and_match_kinds():
    curly = P1.replace("'", "’")
    assert curly != P1
    assert exports.normalize_prompt(curly) == exports.normalize_prompt(P1)
    assert exports.match_prompt(P1, PROMPTS) == ("b2b_01", "exact")
    assert exports.match_prompt("  " + P1 + "\n", PROMPTS) == ("b2b_01", "exact")
    assert exports.match_prompt(curly, PROMPTS) == ("b2b_01", "normalized")
    assert exports.match_prompt(P1.replace(" ", " ", 3), PROMPTS) == ("b2b_01", "normalized")
    assert exports.match_prompt(P1.replace(" and ", "  and\n"), PROMPTS)[1] == "normalized"
    escaped = P1.replace("$", "\\$").replace("-", "\\-").replace(".", "\\.")
    assert exports.match_prompt(escaped, PROMPTS) == ("b2b_01", "normalized")
    # a lost character is not a match, but is reported as a near miss
    typo = P1.replace("billing", "biling")
    assert exports.match_prompt(typo, PROMPTS) == (None, None)
    assert exports.PromptIndex(PROMPTS).near_miss(typo) == "b2b_01"
    assert exports.PromptIndex(PROMPTS).near_miss("What is the tallest building?") is None


def test_error_answer_rule_is_004s():
    assert exports.is_error_answer("")
    assert exports.is_error_answer("Something went wrong. Please try again.")
    assert exports.is_error_answer("Sorry, something went wrong")
    assert exports.is_error_answer("I’m having a hard time fulfilling your request.")
    assert not exports.is_error_answer(LONG)
    # long text that starts with the wording is an answer (300-char rule)
    assert not exports.is_error_answer("Something went wrong with legacy CRMs. " + LONG)


# ---------------------------------------------------------------- Gemini .docx and .md


def test_parse_gemini_docx_structure():
    data = make_docx([(P1, rich_answer(), SOURCES),
                      (P6, simple_answer("Second answer."), [])])
    doc = exports.parse_gemini_docx(data)
    assert doc["title"] == "CRM options"
    assert doc["chat_url"] == "https://gemini.google.com/app/abc123"
    assert doc["chat_id"] == "abc123"
    assert len(doc["turns"]) == 2
    t = doc["turns"][0]
    assert t["prompt"] == P1
    assert t["response_text"].split("\n") == [
        "Here are some options.", "## Top picks", "- HubSpot: easy billing sync.",
        "- Salesforce", "Tool | Price", "Pipedrive | $15", LONG]
    assert t["sources"] == [{"title": "Best CRMs - G2", "url": "https://www.g2.com/categories/crm"},
                            {"title": "CRM guide", "url": "https://example.com/crm_guide?a=1&b=2"}]
    assert doc["turns"][1] == {"prompt": P6, "response_text": "Second answer.", "sources": [],
                               "answer_links": []}


def test_docx_without_sources_and_sources_word_in_answer():
    answer = [_p(_run("Response: Intro.")), _p(_run("Sources")),
              _p(_run("Vendor docs are the best sources here."))]
    doc = exports.parse_gemini_docx(make_docx([(P1, answer, [])]))
    t = doc["turns"][0]
    assert t["sources"] == []
    assert t["response_text"] == "Intro.\nSources\nVendor docs are the best sources here."


def test_docx_rejects_non_word_file():
    with pytest.raises(ValueError):
        exports.parse_gemini_docx(b"not a zip")


GEMINI_MD = (
    "# **CRM options**\n\n"
    "[https\\://gemini.google.com/app/abc123](https://gemini.google.com/app/abc123)\n\n"
    "*User prompt: " + P1.replace("$", "\\$").replace("-", "\\-") + "*\n\n"
    "Response: Here are some options\\.\n\n"
    "### **Top picks**\n\n"
    "> 1. **HubSpot**: easy billing sync\\.\n"
    "> 2. Salesforce\n\n"
    "| Tool | Price |\n| :---- | :---- |\n| Pipedrive | \\$15 |\n\n"
    + LONG + "\n\n"
    "**Sources**\n\n"
    "> 1. [Best CRMs \\- G2](https://www.g2.com/categories/crm)\n"
    "> 2. [CRM guide](https://example.com/crm_guide?a=1&b=2)\n"
)


def test_parse_gemini_md_matches_docx():
    md = exports.parse_gemini_md(GEMINI_MD)
    docx = exports.parse_gemini_docx(make_docx([(P1, rich_answer(), SOURCES)]))
    assert md["title"] == "CRM options"
    assert md["chat_url"] == docx["chat_url"]
    assert md["turns"][0]["prompt"] == P1  # escapes undone: an exact match
    assert exports.match_prompt(md["turns"][0]["prompt"], PROMPTS) == ("b2b_01", "exact")
    assert md["turns"][0]["response_text"] == docx["turns"][0]["response_text"]
    assert md["turns"][0]["sources"] == docx["turns"][0]["sources"]


def test_parse_gemini_md_rule_between_turns_is_not_a_source():
    # Drive's real Markdown export puts "---" after each turn's sources (seen 2026-11-17).
    md = exports.parse_gemini_md(GEMINI_MD + "\n---\n\n*User prompt: second*\n\nResponse: Two.\n\n---\n")
    assert md["turns"][0]["sources"] == exports.parse_gemini_md(GEMINI_MD)["turns"][0]["sources"]
    assert all(s["url"] for t in md["turns"] for s in t["sources"])
    assert md["turns"][1]["response_text"] == "Two."


def _zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    return buf.getvalue()


def test_load_gemini_exports_zip_nested_loose_md_and_dedupe(tmp_path):
    d1 = make_docx([(P1, rich_answer(), SOURCES)], chat_id="c1")
    d2 = make_docx([(P6, simple_answer(LONG), [])], chat_id="c2")
    z = _zip([("gemini docs/", b""), ("gemini docs/w1/first.docx", d1),
              ("gemini docs/second.docx", d2), ("__MACOSX/gemini docs/._first.docx", b"junk")])
    (tmp_path / "gemini docs-20261124.zip").write_bytes(z)
    (tmp_path / "gemini docs-20261124 (1).zip").write_bytes(z)  # the same zip left twice
    (tmp_path / "third.md").write_text(GEMINI_MD.replace("abc123", "c3").replace(P1, P9))
    (tmp_path / ".keep").write_text("")
    (tmp_path / "notes.txt").write_text("ignored")
    recs = exports.load_gemini_exports(tmp_path)
    assert sorted(r["doc"]["chat_id"] for r in recs) == ["c1", "c2", "c3"]
    inner = {r["doc"]["chat_id"]: r["inner_path"] for r in recs}
    assert inner["c1"] == "gemini docs/w1/first.docx" and inner["c3"] == ""
    assert all(len(r["sha256"]) == 64 and r["error"] is None for r in recs)


def test_same_chat_exported_twice_is_one_doc(tmp_path):
    # Same chat, same content, different bytes (e.g. two downloads): kept once, silently.
    d1 = make_docx([(P1, rich_answer(), SOURCES)], chat_id="same")
    d1b = make_docx([(P1, rich_answer(), SOURCES)], chat_id="same", title="CRM options ")
    assert d1 != d1b
    (tmp_path / "a.zip").write_bytes(_zip([("gemini docs/a.docx", d1)]))
    (tmp_path / "b.zip").write_bytes(_zip([("gemini docs/a.docx", d1b)]))
    recs = exports.load_gemini_exports(tmp_path)
    assert len(recs) == 1
    report = exports.check_day("gemini", "w1", recs, ["b2b_01"], PROMPTS)
    assert report["rows"][0]["duplicates"] == []


# ---------------------------------------------------------------- Copilot .csv


def csv_bytes(rows, bom=True):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Conversation", "Time", "Author", "Message"])
    w.writerows(rows)
    return (("﻿" if bom else "") + buf.getvalue()).encode("utf-8")


ANSWER_ML = (f"Here are options:\n\n1. **HubSpot** [G2](https://www.g2.com/products/hubspot)\n"
             f"2. Salesforce, see https://www.salesforce.com/crm/.\n\n{LONG}")


def copilot_rows():
    return [
        # a practice chat (not a study prompt): ignored but counted
        ["conv-practice", "2026-11-24T14:50:00Z", "user", "What is the tallest building in Pittsburgh?"],
        ["conv-practice", "2026-11-24T14:50:20Z", "Copilot", "The U.S. Steel Tower."],
        # pilot day, same prompt as a w1 chat: another date
        ["conv-pilot", "2026-11-19T15:00:00Z", "user", P1],
        ["conv-pilot", "2026-11-19T15:00:30Z", "Copilot", LONG],
        # w1: multi-line quoted answer with links
        ["conv-1", "2026-11-24T15:01:00Z", "user", P1],
        ["conv-1", "2026-11-24T15:01:40Z", "Copilot", ANSWER_ML],
        # curly apostrophe: normalized match; a clarifying question as the first reply
        ["conv-2", "2026-11-24T15:03:00Z", "user", P14.replace("'", "’")],
        ["conv-2", "2026-11-24T15:03:10Z", "Copilot", "Which billing system do you use today?"],
        ["conv-2", "2026-11-24T15:04:00Z", "user", "Stripe"],
        ["conv-2", "2026-11-24T15:04:20Z", "Copilot", LONG],
        # an error answer, then the redo in a new chat (duplicate: the newest is kept)
        ["conv-3", "2026-11-24T15:05:00Z", "user", P9],
        ["conv-3", "2026-11-24T15:05:05Z", "Copilot", "Something went wrong. Please try again."],
        ["conv-4", "2026-11-24T15:10:00Z", "user", P9],
        ["conv-4", "2026-11-24T15:10:40Z", "Copilot", LONG],
        # a study prompt that is not on this sheet
        ["conv-5", "2026-11-24T15:12:00Z", "user", PROMPTS["b2b_22"]],
        ["conv-5", "2026-11-24T15:12:40Z", "Copilot", LONG],
    ]


SHEET = ["b2b_01", "b2b_14", "b2b_09", "b2b_06"]


def test_parse_copilot_csv_rules():
    parsed = exports.parse_copilot_csv(csv_bytes(copilot_rows()), PROMPTS, "America/New_York")
    assert parsed["ignored"] == 1  # the practice chat
    assert parsed["authors"] == {"user": 6}
    by_conv = {c["conversation"]: c for c in parsed["chats"]}
    c1 = by_conv["conv-1"]
    assert c1["item_id"] == "b2b_01" and c1["match"] == "exact"
    assert c1["response_text"] == ANSWER_ML.strip()  # the multi-line quoted field is whole
    assert [s["url"] for s in c1["sources"]] == ["https://www.g2.com/products/hubspot",
                                                 "https://www.salesforce.com/crm/"]
    assert c1["date"] == "2026-11-24" and c1["time_raw"] == "2026-11-24T15:01:00Z"
    c2 = by_conv["conv-2"]
    assert c2["match"] == "normalized"
    assert c2["response_text"] == "Which billing system do you use today?"  # first reply only
    assert by_conv["conv-pilot"]["date"] == "2026-11-19"


def test_check_day_copilot_date_filter_duplicates_errors_extra():
    parsed = exports.parse_copilot_csv(csv_bytes(copilot_rows()), PROMPTS, "America/New_York")
    rep = exports.check_day("copilot", "w1", parsed, SHEET, PROMPTS, day_date="2026-11-24")
    rows = {r["item_id"]: r for r in rep["rows"]}
    assert rep["n_found"] == 3 and not rep["complete"]
    assert [r["row"] for r in rep["rows"] if not r["found"]] == [4]  # b2b_06
    assert rows["b2b_01"]["duplicates"] == []  # the pilot chat is another date
    assert rep["other_days"] == {"2026-11-19": 1}
    assert "clarifying" in rows["b2b_14"]["flags"] and "normalized" in rows["b2b_14"]["flags"]
    # the redo is newer than the error answer, so it is kept and the row is fine
    assert rows["b2b_09"]["chat"]["conversation"] == "conv-4"
    assert [d["conversation"] for d in rows["b2b_09"]["duplicates"]] == ["conv-3"]
    assert "error_answer" not in rows["b2b_09"]["flags"]
    assert rep["extra"] == ["b2b_22"] and rep["ignored"] == 1
    text = exports.format_report(rep)
    assert text.startswith("Copilot, w1: 3 of 4 chats found.")
    assert "Missing: row 4 (b2b_06). Redo it in a new chat, then take a new export." in text
    assert "Question back: row 2 (b2b_14)" in text
    assert "Small differences only: row 2 (b2b_14)" in text
    assert "More than one chat for row 3 (b2b_09)" in text
    assert "Not on this page: 1 chat for" in text and "Ignored: 1 chat that is not" in text
    assert "Not complete yet" in text
    # without a date, the pilot chat becomes a duplicate of row 1
    rep2 = exports.check_day("copilot", "w1", parsed, SHEET, PROMPTS)
    assert len({r["item_id"]: r for r in rep2["rows"]}["b2b_01"]["duplicates"]) == 1


def test_error_answer_kept_when_it_is_the_only_chat():
    rows = [["c", "2026-11-24T15:05:00Z", "user", P9],
            ["c", "2026-11-24T15:05:05Z", "Copilot", "Something went wrong."]]
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    rep = exports.check_day("copilot", "w1", parsed, ["b2b_09"], PROMPTS, day_date="2026-11-24")
    assert rep["n_found"] == 1 and not rep["complete"]
    assert "error_answer" in rep["rows"][0]["flags"]
    assert "Error answer: row 1 (b2b_09)" in exports.format_report(rep)


def test_unparseable_times_warn_and_do_not_filter():
    rows = [["a", "yesterday", "You", P1], ["a", "yesterday", "Copilot", LONG],
            ["b", "later", "You", P1], ["b", "later", "Copilot", LONG]]
    parsed = exports.parse_copilot_csv(csv_bytes(rows, bom=False), PROMPTS)
    rep = exports.check_day("copilot", "w1", parsed, ["b2b_01"], PROMPTS, day_date="2026-11-24")
    assert rep["n_found"] == 1
    assert any("could not be read" in w for w in rep["warnings"])
    # no times: the last in file order is kept
    assert rep["rows"][0]["chat"]["conversation"] == "b"
    assert len(rep["rows"][0]["duplicates"]) == 1


def test_newest_first_conversation_is_read_in_time_order():
    rows = [["a", "11/24/2026 10:02:30 AM", "Copilot", LONG],
            ["a", "11/24/2026 10:02:00 AM", "Jane", P14]]
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    assert parsed["chats"][0]["response_text"] == LONG
    assert parsed["chats"][0]["date"] == "2026-11-24"
    assert parsed["warnings"]


def test_second_prompt_in_same_chat_does_not_count():
    rows = [["a", "2026-11-24 10:00:00", "u", P1], ["a", "2026-11-24 10:00:30", "c", LONG],
            ["a", "2026-11-24 10:01:00", "u", P6], ["a", "2026-11-24 10:01:30", "c", LONG]]
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    rep = exports.check_day("copilot", "w1", parsed, ["b2b_01", "b2b_06"], PROMPTS,
                            day_date="2026-11-24")
    assert [r["found"] for r in rep["rows"]] == [True, False]
    assert "multi_turn" in rep["rows"][0]["flags"]
    assert "Row 2 (b2b_06) was asked inside the chat of row 1" in exports.format_report(rep)


def test_parse_time_formats():
    pt = exports.parse_time
    assert pt("2026-11-24T15:01:00Z").utcoffset().total_seconds() == 0
    assert pt("2026-11-24T10:01:00.1234567-05:00").hour == 10
    assert pt("2026-11-24 15:01:00").tzinfo is None
    assert pt("11/24/2026 3:01:00 PM").hour == 15
    assert pt("11/24/2026 15:01").minute == 1
    assert pt("24/11/2026 15:01:00").month == 11  # day-first only when it cannot be US
    assert pt("1795532460") is not None
    assert pt("not a time") is None
    assert exports.local_date(pt("2026-11-25T02:00:00Z"), "America/New_York").isoformat() == "2026-11-24"


def test_copilot_csv_wrong_header_is_an_error():
    with pytest.raises(ValueError):
        exports.parse_copilot_csv(b"a,b\n1,2\n", PROMPTS)


# ---------------------------------------------------------------- Gemini check_day


def test_check_day_gemini_missing_duplicate_multi_turn_extra(tmp_path):
    good = make_docx([(P1, rich_answer(), SOURCES)], chat_id="g1")
    redo_old = make_docx([(P6, simple_answer("Something went wrong."), [])], chat_id="g2")
    redo_new = make_docx([(P6, simple_answer(LONG), [])], chat_id="g3")
    multi = make_docx([(P9, simple_answer(LONG), []), (P14, simple_answer(LONG), [])], chat_id="g4")
    other = make_docx([(PROMPTS["b2b_22"], simple_answer(LONG), [])], chat_id="g5")
    practice = make_docx([("What is the tallest building in Pittsburgh?", simple_answer("Tower."), [])],
                         chat_id="g6")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data, when in [("d/a.docx", good, (2026, 11, 24, 11, 0, 0)),
                                 ("d/b.docx", redo_old, (2026, 11, 24, 11, 5, 0)),
                                 ("d/c.docx", redo_new, (2026, 11, 24, 11, 9, 0)),
                                 ("d/d.docx", multi, (2026, 11, 24, 11, 12, 0)),
                                 ("d/e.docx", other, (2026, 11, 24, 11, 14, 0)),
                                 ("d/f.docx", practice, (2026, 11, 24, 11, 15, 0))]:
            z.writestr(zipfile.ZipInfo(name, date_time=when), data)
    (tmp_path / "gemini docs.zip").write_bytes(buf.getvalue())
    sheet = ["b2b_01", "b2b_06", "b2b_09", "b2b_14", "b2b_17"]
    rep = exports.check_folder("gemini", "w1", tmp_path, PROMPTS, sheet)
    rows = {r["item_id"]: r for r in rep["rows"]}
    assert rep["n_found"] == 3 and not rep["complete"]
    assert rows["b2b_06"]["chat"]["chat_id"] == "g3"  # newest file kept
    assert "error_answer" not in rows["b2b_06"]["flags"]
    assert "multi_turn" in rows["b2b_09"]["flags"]
    assert not rows["b2b_14"]["found"] and not rows["b2b_17"]["found"]
    assert rep["sent_inside"] == [{"row": 4, "item_id": "b2b_14", "inside_row": 3,
                                   "inside_item": "b2b_09"}]
    assert rep["extra"] == ["b2b_22"] and rep["ignored"] == 1
    text = exports.format_report(rep)
    assert "Gemini, w1: 3 of 5 chats found." in text
    assert "Missing: rows 4 (b2b_14), 5 (b2b_17)." in text
    assert "export it to Docs, then download the Docs folder again" in text
    shown = exports.format_row(rep, 1)
    assert "https://gemini.google.com/app/g1" in shown and "Best CRMs - G2" in shown
    assert LONG in shown


def test_complete_and_empty_folder_reports(tmp_path):
    rep = exports.check_folder("gemini", "pilot", tmp_path, PROMPTS, ["b2b_01"])
    assert not rep["complete"]
    assert "no Gemini Docs" in exports.format_report(rep)
    (tmp_path / "x.docx").write_bytes(make_docx([(P1, rich_answer(), SOURCES)]))
    rep = exports.check_folder("gemini", "pilot", tmp_path, PROMPTS, ["b2b_01"])
    assert rep["complete"]
    assert "The chat is there. Nothing to redo." in exports.format_report(rep)


def test_newest_csv_is_used(tmp_path):
    import os

    old = tmp_path / "copilot-old.csv"
    new = tmp_path / "copilot-new.csv"
    old.write_bytes(csv_bytes([["a", "2026-11-24T15:00:00Z", "u", P1]]))
    new.write_bytes(csv_bytes([["a", "2026-11-24T15:00:00Z", "u", P1],
                               ["a", "2026-11-24T15:00:30Z", "c", LONG]]))
    os.utime(old, (1_700_000_000, 1_700_000_000))
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_01"],
                               day_date="2026-11-24", tz_name="America/New_York")
    assert rep["files"]["used"] == ["copilot-new.csv"] and rep["files"]["found"] == 2
    assert rep["complete"]


# ---------------------------------------------------------------- kit tools stay stdlib-only


def _imported_modules(path):
    tree = ast.parse(path.read_text(), feature_version=(3, 8))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.parametrize("name", ["exports.py", "check_exports.py"])
def test_kit_tools_import_only_the_stdlib(name):
    allowed = set(sys.stdlib_module_names) | {"__future__", "exports"}
    mods = _imported_modules(HARNESS / name)
    assert mods <= allowed, mods - allowed
    if name == "exports.py":
        assert "exports" not in mods
