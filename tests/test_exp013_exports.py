"""Experiment 013 export checker (harness/exports.py): what a parsing bug could silently break.

The Gemini .docx fixtures are built here with zipfile, in the paragraph structure of a real
Gemini -> Google Docs -> Word export (title, chat link, italic "User prompt:", "Response:",
answer with heading, numbered items and a table, "Sources" with hyperlinked items, then a
second turn). The Copilot fixtures follow the real CSV and Markdown files of
2026-11-17.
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


# ---------------------------------------------------------------- Copilot .csv + .md
# Fixtures follow the real files of 2026-11-17: the "Copilot Chat activity history" CSV
# (CreatedAt,MessageContent,Author,ChatName; per chat a user row, an empty api_tool row,
# a "Searching for solutions..." placeholder, then the answer with private-use citation
# markers) and Word's Markdown of one answer (sources as [[Short ti...tle]](url)).

CITE = "citeturn1search7"
CITE2 = "citeturn1search2turn1search7"
VOCAB = ("ledger invoice pipeline quota forecast churn renewal seat workflow onboarding "
         "dashboard export audit vendor billing contract tier upgrade sync calendar inbox "
         "report template webhook sandbox region backup archive license partner reseller "
         "segment cohort funnel trial discount bundle widget portal").split()


def answer(seed, words=90):
    """A distinct answer of ~600 characters: two answers share almost no 3-grams."""
    import random

    rng = random.Random(seed)
    return " ".join(rng.choice(VOCAB) for _ in range(words)) + "."


def csv_bytes(rows, bom=False):
    """``rows``: [CreatedAt, MessageContent, Author, ChatName]."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["CreatedAt", "MessageContent", "Author", "ChatName"])
    w.writerows(rows)
    return (("﻿" if bom else "") + buf.getvalue()).encode("utf-8")


def cp_chat(name, when, prompt, text, cite=CITE):
    """The four rows of one chat, as the real export has them. ``when``: "MM/DD HH:MM"."""
    day, hm = when.split()
    t = f"{day}/2026 {hm}:%02d +00:00"
    return [[t % 0, prompt, "user", name], [t % 0, "", "api_tool", name],
            [t % 6, "Searching for solutions...", "bot", name],
            [t % 9, f"{text} {cite}" if cite else text, "bot", name]]


def cp_md(text, sources=(("Best CRMs", "https://www.g2.com/categories/crm"),)):
    chips = ", ".join(f"[[{t}]]({u})" for t, u in sources)
    return f"{text} {chips}\n".encode() if sources else f"{text}\n".encode()


A1, A9, A9_ERR, A14, A22 = answer(1), answer(9), "Something went wrong. Please try again.", answer(14), answer(22)
A_PILOT = answer(100)


def copilot_rows():
    return (
        # a practice chat (not a study prompt): ignored but counted
        cp_chat("Tallest Building In Pittsburgh", "11/24 14:50", "What is the tallest building in Pittsburgh?", "The U.S. Steel Tower.")
        # pilot day, same prompt as a w1 chat: another date
        + cp_chat("CRM For Small Teams", "11/19 15:00", P1, A_PILOT)
        # w1: a multi-line answer with an inline link and two citation markers
        + cp_chat("CRM For Small Teams", "11/24 15:01", P1,
                  f"Here are options:\n\n1. **HubSpot** [G2](https://www.g2.com/products/hubspot)\n{A1}", cite=CITE2)
        # curly apostrophe: normalized match; a question back
        + cp_chat("Billing Integration", "11/24 15:03", P14.replace("'", "’"),
                  "Which billing system do you use today?", cite=None)
        # an error answer, then the redo in a new chat (duplicate: the newest is kept)
        + cp_chat("Accounting Software", "11/24 15:05", P9, A9_ERR, cite=None)
        + cp_chat("Accounting Software", "11/24 15:10", P9, A9)
        # a study prompt that is not on this sheet
        + cp_chat("Other Prompt", "11/24 15:12", PROMPTS["b2b_22"], A22)
    )


SHEET = ["b2b_01", "b2b_14", "b2b_09", "b2b_06"]


def test_parse_copilot_csv_real_structure():
    parsed = exports.parse_copilot_csv(csv_bytes(copilot_rows(), bom=True), PROMPTS,
                                       "America/New_York")
    assert parsed["ignored"] == 1  # the practice chat
    assert parsed["authors"] == {"user": 6} and parsed["n_turns"] == 7
    assert not parsed["day_first"] and not parsed["newest_first"]
    w1 = [c for c in parsed["chats"] if c["item_id"] == "b2b_01" and c["date"] == "2026-11-24"][0]
    assert w1["match"] == "exact" and w1["answer_author"] == "bot"
    assert w1["placeholders"] == ["Searching for solutions..."]  # skipped, not the answer
    assert "" not in w1["response_text"] and "cite" not in w1["response_text"]
    assert w1["response_text"].startswith("Here are options:\n\n1. **HubSpot**")  # whole
    assert w1["response_raw"].endswith(CITE2)
    assert w1["cite_refs"] == ["turn1search2", "turn1search7"] and w1["n_cite_refs"] == 2
    assert w1["answer_links"] == [{"title": "G2", "url": "https://www.g2.com/products/hubspot"}]
    assert w1["sources"] == []  # sources come from the Markdown file
    assert w1["time_raw"] == "11/24/2026 15:01:00 +00:00"
    assert w1["time"] == "2026-11-24T15:01:00+00:00"
    q = [c for c in parsed["chats"] if c["item_id"] == "b2b_14"][0]
    assert q["match"] == "normalized" and q["response_text"] == "Which billing system do you use today?"


def test_clean_copilot_text_markers():
    clean, refs, other = exports.clean_copilot_text(f"A list. {CITE}\n\nNext {CITE2}.")
    assert clean == "A list.\n\nNext." and refs == ["turn1search7", "turn1search2"] and other == 0
    # another marker keeps its words, and is counted
    clean, refs, other = exports.clean_copilot_text("Try entityPipedrive today")
    assert clean == "Try Pipedrive today" and refs == [] and other == 1


def test_parse_copilot_md_sources_and_links():
    md = ("Intro with [a guide](https://example.com/guide) here. "
          "[[Manage you...dashboard]](https://support.microsoft.com/a), "
          "[[Wiki ar...ticle]](https://en.wikipedia.org/wiki/CRM_(software))\n"
          "### Heading\n"
          "1. **Bold** item [[Manage you...dashboard]](https://support.microsoft.com/a)\n"
          "\n  - nested item\n")
    doc = exports.parse_copilot_md(md)
    assert doc["sources"] == [
        {"title": "Manage you...dashboard", "url": "https://support.microsoft.com/a"},
        {"title": "Wiki ar...ticle", "url": "https://en.wikipedia.org/wiki/CRM_(software)"}]
    assert doc["answer_links"] == [{"title": "a guide", "url": "https://example.com/guide"}]
    assert doc["response_text"] == ("Intro with a guide here.\n## Heading\n- Bold item\n"
                                    "- nested item")


def test_parse_copilot_docx_bracketed_links_are_sources():
    rels = {"rId5": "https://support.microsoft.com/a", "rId6": "https://example.com/guide"}
    body = [_p(_run("Intro with "), _link("rId6", "a guide"), _run(". "),
               _link("rId5", "[Manage you...dashboard]")),
            _p(_run("Second paragraph."))]
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{"".join(body)}</w:body></w:document>')
    rel_xml = "".join(f'<Relationship Id="{k}" Type="{R}/hyperlink" Target="{v}" '
                      f'TargetMode="External"/>' for k, v in rels.items())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   f'relationships">{rel_xml}</Relationships>')
    out = exports.parse_copilot_docx(buf.getvalue())
    assert out["sources"] == [{"title": "Manage you...dashboard", "url": "https://support.microsoft.com/a"}]
    assert out["answer_links"] == [{"title": "a guide", "url": "https://example.com/guide"}]
    assert out["response_text"] == "Intro with a guide.\nSecond paragraph."


def test_text_similarity_same_answer_vs_different_answer():
    md = exports.parse_copilot_md(cp_md("1. " + A1, [("S", "https://s.example/x")]).decode())
    assert exports.text_similarity(f"1. {A1} {CITE}", md["response_text"]) > 0.95
    assert exports.text_similarity(A1, A9) < 0.1
    assert exports.text_similarity("", A1) == 0.0


def _w1_folder(tmp_path, with_docs=True):
    (tmp_path / "copilot-chat-activity.csv").write_bytes(csv_bytes(copilot_rows()))
    if with_docs:
        (tmp_path / "CRM For Small Teams 1.md").write_bytes(
            cp_md(f"Here are options:\n\n1. **HubSpot** [G2](https://www.g2.com/products/hubspot)\n{A1}",
                  [("G2 CRM", "https://www.g2.com/categories/crm"), ("Pipedrive", "https://www.pipedrive.com/")]))
        (tmp_path / "Billing Integration 1.md").write_bytes(cp_md("Which billing system do you use today?", ()))
        (tmp_path / "Accounting Software 1.md").write_bytes(cp_md(A9))
        (tmp_path / "Tallest Building In Pittsburgh 1.md").write_bytes(cp_md("The U.S. Steel Tower is tallest."))
    return tmp_path


def test_check_copilot_folder_joins_markdown_and_reports(tmp_path):
    rep = exports.check_folder("copilot", "w1", _w1_folder(tmp_path), PROMPTS, SHEET,
                               day_date="2026-11-24", tz_name="America/New_York")
    rows = {r["item_id"]: r for r in rep["rows"]}
    assert rep["n_found"] == 3 and not rep["complete"]
    assert [r["row"] for r in rep["rows"] if not r["found"]] == [4]  # b2b_06
    assert rows["b2b_01"]["duplicates"] == []  # the pilot chat is another date
    assert rep["other_days"] == {"2026-11-19": 1}
    assert [s["url"] for s in rows["b2b_01"]["chat"]["sources"]] == [
        "https://www.g2.com/categories/crm", "https://www.pipedrive.com/"]
    assert rows["b2b_01"]["doc"]["name"] == "CRM For Small Teams 1" and rows["b2b_01"]["doc"]["score"] > 0.9
    assert rows["b2b_14"]["doc"] is not None  # a question back has its file too
    assert "clarifying" in rows["b2b_14"]["flags"] and "normalized" in rows["b2b_14"]["flags"]
    # the redo is newer than the error answer, so it is kept and the row is fine
    assert rows["b2b_09"]["chat"]["time_raw"] == "11/24/2026 15:10:00 +00:00"
    assert len(rows["b2b_09"]["duplicates"]) == 1 and "error_answer" not in rows["b2b_09"]["flags"]
    assert rep["extra"] == ["b2b_22"] and rep["ignored"] == 1
    assert rep["docs"] == {"found": 4, "joined": 3, "other": 1, "extra_copies": 0}
    assert rep["same_name"] == []  # the redo's twin is a duplicate, not another row
    text = exports.format_report(rep)
    assert text.startswith("Copilot, w1: 3 of 4 chats found.")
    assert "Checked: copilot-chat-activity.csv, chats from 2026-11-24." in text
    assert "Markdown files: 3 of 3 answers have theirs." in text
    assert "Missing: row 4 (b2b_06). Redo it in a new chat (export the answer to Word" in text
    assert "Left out: 1 Markdown file that matches no chat on this page" in text
    assert "Question back: row 2 (b2b_14)" in text
    assert "More than one chat for row 3 (b2b_09)" in text
    assert "Not complete yet" in text
    shown = exports.format_row(rep, 1)
    assert "Chat name: CRM For Small Teams" in shown
    assert "Citations marked in the activity file: 2" in shown
    assert "Markdown file: CRM For Small Teams 1.md (text match" in shown
    assert "https://www.pipedrive.com/" in shown
    # without a date, the pilot chat becomes a duplicate of row 1
    rep2 = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, SHEET)
    assert len({r["item_id"]: r for r in rep2["rows"]}["b2b_01"]["duplicates"]) == 1


def test_copilot_answer_without_markdown_is_not_complete(tmp_path):
    rows = cp_chat("CRM For Small Teams", "11/24 15:01", P1, A1)
    (tmp_path / "a.csv").write_bytes(csv_bytes(rows))
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_01"], day_date="2026-11-24")
    assert not rep["complete"] and rep["rows"][0]["flags"] == ["no_source_file"]
    assert "No Copilot Markdown files found in" in exports.format_report(rep)
    (tmp_path / "other.md").write_bytes(cp_md(A9))  # a file, but not this chat's
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_01"], day_date="2026-11-24")
    text = exports.format_report(rep)
    assert "No Markdown file for row 1 (b2b_01, chat “CRM For Small Teams”). In Copilot" in text
    (tmp_path / "CRM For Small Teams 1.md").write_bytes(cp_md(A1))
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_01"], day_date="2026-11-24")
    assert rep["complete"] and "The chat is there. Nothing to redo." in exports.format_report(rep)


def test_error_answer_needs_no_markdown_and_blocks_completion(tmp_path):
    (tmp_path / "a.csv").write_bytes(csv_bytes(cp_chat("X", "11/24 15:05", P9, A9_ERR, cite=None)))
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_09"], day_date="2026-11-24")
    assert rep["n_found"] == 1 and not rep["complete"]
    assert rep["rows"][0]["flags"] == ["error_answer"]  # no "no_source_file" on top
    assert "Error answer: row 1 (b2b_09)" in exports.format_report(rep)


def test_placeholder_only_chat_is_an_error_answer():
    rows = cp_chat("X", "11/24 15:05", P9, A9)[:3]  # the answer row never came
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    rep = exports.check_day("copilot", "w1", parsed, ["b2b_09"], PROMPTS, day_date="2026-11-24")
    assert parsed["chats"][0]["response_text"] == "" and "error_answer" in rep["rows"][0]["flags"]


def test_newest_first_file_is_read_in_time_order():
    rows = cp_chat("A", "11/24 15:01", P1, A1) + cp_chat("B", "11/24 15:03", P14, A14)
    parsed = exports.parse_copilot_csv(csv_bytes(list(reversed(rows))), PROMPTS)
    assert parsed["newest_first"]
    by = {c["item_id"]: c for c in parsed["chats"]}
    assert by["b2b_01"]["response_text"] == A1 and by["b2b_14"]["response_text"] == A14
    assert by["b2b_01"]["placeholders"] == ["Searching for solutions..."]


def test_unparseable_times_warn_and_do_not_filter():
    rows = [["yesterday", P1, "user", "a"], ["yesterday", LONG, "bot", "a"],
            ["later", P1, "user", "b"], ["later", LONG, "bot", "b"]]
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    rep = exports.check_day("copilot", "w1", parsed, ["b2b_01"], PROMPTS, day_date="2026-11-24")
    assert rep["n_found"] == 1
    assert any("could not be read" in w for w in rep["warnings"])
    assert rep["rows"][0]["chat"]["conversation"] == "b"  # no times: the last in file order
    assert len(rep["rows"][0]["duplicates"]) == 1


def test_rows_sharing_a_chat_name_are_noted():
    rows = cp_chat("CRM Options", "11/24 15:00", P1, A1) + cp_chat("CRM Options", "11/24 15:02", P6, A9)
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    rep = exports.check_day("copilot", "w1", parsed, ["b2b_06", "b2b_01"], PROMPTS,
                            day_date="2026-11-24")
    assert [r["found"] for r in rep["rows"]] == [True, True]  # each its own chat
    assert rep["rows"][1]["chat"]["response_text"] == A1  # replies stay with their prompt
    assert rep["rows"][0]["chat"]["response_text"] == A9
    assert rep["same_name"] == [{"name": "CRM Options", "rows": [(2, "b2b_01"), (1, "b2b_06")]}]
    assert ("Rows 2 (b2b_01) and 1 (b2b_06) have the same chat name in Copilot's file "
            "(“CRM Options”)") in exports.format_report(rep)


def test_markdown_of_a_replaced_chat_is_left_out(tmp_path):
    rows = cp_chat("X", "11/24 15:05", P9, A14) + cp_chat("X", "11/24 15:10", P9, A9)
    (tmp_path / "a.csv").write_bytes(csv_bytes(rows))
    (tmp_path / "X 1.md").write_bytes(cp_md(A14))  # the first try was exported
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_09"], day_date="2026-11-24")
    assert rep["rows"][0]["flags"] == ["no_source_file"] and rep["docs"]["other"] == 1
    (tmp_path / "X 2.md").write_bytes(cp_md(A9))
    (tmp_path / "X 2 (1).md").write_bytes(cp_md(A9) + b"\n")  # a second download of it
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_09"], day_date="2026-11-24")
    assert rep["complete"] and rep["rows"][0]["doc"]["name"] == "X 2"
    assert rep["docs"]["extra_copies"] == 1


def test_parse_time_formats():
    pt = exports.parse_time
    assert pt("2026-11-24T15:01:00Z").utcoffset().total_seconds() == 0
    assert pt("2026-11-24T10:01:00.1234567-05:00").hour == 10
    assert pt("2026-11-24 15:01:00").tzinfo is None
    assert pt("11/24/2026 3:01:00 PM").hour == 15
    assert pt("11/24/2026 15:01").minute == 1
    assert pt("24/11/2026 15:01:00").month == 11  # day-first only when it cannot be US
    real = pt("11/17/2026 15:05:45 +00:00")  # the real Copilot export
    assert (real.month, real.day, real.hour, real.utcoffset().total_seconds()) == (11, 17, 15, 0)
    assert pt("12/02/2026 15:05:45 +00:00").month == 12
    assert pt("12/02/2026 15:05:45 +00:00", day_first=True).month == 2
    assert pt("12/02/2026 10:05:45 -05:00").utcoffset().total_seconds() == -5 * 3600
    assert pt("1795532460") is not None
    assert pt("not a time") is None
    assert exports.local_date(pt("2026-11-25T02:00:00Z"), "America/New_York").isoformat() == "2026-11-24"
    assert exports.local_date(pt("11/25/2026 02:00:00 +00:00"), "America/New_York").isoformat() == "2026-11-24"


def test_day_first_file_is_detected():
    rows = (cp_chat("A", "11/24 15:01", P1, A1) + cp_chat("B", "11/24 15:03", P14, A14))
    for r in rows:  # rewrite as day first: 24/11/2026
        r[0] = r[0].replace("11/24/2026", "24/11/2026")
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS, "UTC")
    assert parsed["day_first"] and {c["date"] for c in parsed["chats"]} == {"2026-11-24"}


def test_copilot_csv_wrong_export_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        exports.parse_copilot_csv(b"a,b\n1,2\n", PROMPTS)
    # the other export link on the privacy page (seen header-only on 2026-11-17)
    (tmp_path / "x.csv").write_bytes(b"Conversation,Time,Author,Message\r\n")
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_01"])
    text = exports.format_report(rep)
    assert not rep["complete"] and "Export all Copilot Chat activity history" in text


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
    assert "export button at the top right of the chat window, then download the Docs folder again" in text
    assert "Another study prompt was sent inside the chat of row 3 (b2b_09)" in text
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

    old = tmp_path / "copilot-chat-activity.csv"
    new = tmp_path / "copilot-chat-activity (1).csv"
    old.write_bytes(csv_bytes(cp_chat("A", "11/24 15:00", P1, A1)[:1]))
    new.write_bytes(csv_bytes(cp_chat("A", "11/24 15:00", P1, A1)))
    (tmp_path / "A 1.md").write_bytes(cp_md(A1))
    os.utime(old, (1_700_000_000, 1_700_000_000))
    rep = exports.check_folder("copilot", "w1", tmp_path, PROMPTS, ["b2b_01"],
                               day_date="2026-11-24", tz_name="America/New_York")
    assert rep["files"]["used"] == ["copilot-chat-activity (1).csv"] and rep["files"]["found"] == 2
    assert rep["complete"]


def test_one_folder_for_both_apps_and_a_drive_folder_zip(tmp_path):
    """The kit's exports/<day>/ holds Copilot's CSV and .md files next to Gemini's zip;
    the study computer may get it all back as one Drive folder zip (zips inside)."""
    gem = io.BytesIO()
    with zipfile.ZipFile(gem, "w") as z:
        z.writestr("gemini docs/a.docx", make_docx([(P1, rich_answer(), SOURCES)], chat_id="g1"))
        z.writestr("gemini docs/b.md", "")  # an empty file Drive made: unreadable, not Gemini
    loose = tmp_path / "loose"
    loose.mkdir()
    (loose / "gemini docs.zip").write_bytes(gem.getvalue())
    (loose / "copilot-chat-activity.csv").write_bytes(csv_bytes(cp_chat("A", "11/24 15:00", P1, A1)))
    (loose / "A 1.md").write_bytes(cp_md(A1))
    drive = tmp_path / "drive"
    drive.mkdir()
    with zipfile.ZipFile(drive / "w1-20261124T2000Z-001.zip", "w") as z:
        for f in loose.iterdir():
            z.writestr(f"w1/exports/{f.name}", f.read_bytes())
    for folder in (loose, drive):
        cp = exports.check_folder("copilot", "w1", folder, PROMPTS, ["b2b_01"],
                                  day_date="2026-11-24", tz_name="America/New_York")
        assert cp["complete"], exports.format_report(cp)
        # the Gemini Doc is not taken for a Copilot file; the empty .md is unreadable
        assert cp["docs"]["found"] == 2 and cp["docs"]["joined"] == 1
        assert [u.endswith("gemini docs/b.md") for u in cp["unreadable"]] == [True]
        gm = exports.check_folder("gemini", "w1", folder, PROMPTS, ["b2b_01"])
        assert gm["complete"], exports.format_report(gm)
        assert gm["not_gemini"] == 2 and gm["files"]["found"] == 1
        assert "Could not read" not in exports.format_report(gm)


# ---------------------------------------------------------------- questions back (pilot, 2026-11-19)
# Copilot sometimes asks a question back (an input card) instead of answering. The CSV then
# has the prompt with an empty answer; the collector's reply is another user row in the
# same chat, then the final answer follows.

FOLLOW = exp013.FOLLOWUP_TEXT


def test_followup_text_is_the_same_everywhere():
    assert exports.FOLLOWUP_TEXT == exp013.FOLLOWUP_TEXT == "No preference. Please give me your recommendations."
    assert exports.is_followup_text("  no preference.  Please give me your recommendations. ") is False
    assert exports.is_followup_text("No preference.  Please give me your\nrecommendations.")
    assert exports.is_followup_text("No preference. Please give me your recommendations\u200b.")


def asked_back(name, start, prompt, final, replies=(FOLLOW,), question="", cite=CITE):
    """One chat asked back: prompt, tool row, placeholder, the question (often empty),
    then per follow-up a user row, a tool row and a placeholder, and at the end the final
    answer. ``start``: "MM/DD HH:MM"; each follow-up comes one minute after the last."""
    day, hm = start.split()
    h, m = map(int, hm.split(":"))

    def t(k, sec):
        mm = h * 60 + m + k
        return f"{day}/2026 {mm // 60:02d}:{mm % 60:02d}:{sec:02d} +00:00"

    rows = [[t(0, 0), prompt, "user", name], [t(0, 0), "", "api_tool", name],
            [t(0, 5), "Searching for solutions...", "bot", name], [t(0, 8), question, "bot", name]]
    for k, reply in enumerate(replies, start=1):
        rows += [[t(k, 0), reply, "user", name], [t(k, 0), "", "api_tool", name],
                 [t(k, 5), "Searching for solutions...", "bot", name]]
        if k < len(replies):
            rows.append([t(k, 8), "", "bot", name])  # asked again, as a card
    rows.append([t(len(replies), 9), f"{final} {cite}" if cite else final, "bot", name])
    return rows


def test_copilot_question_back_with_the_followup_is_one_chat(tmp_path):
    rows = asked_back("Payroll Help", "12/07 18:00", P1, A1) + cp_chat("Next", "12/07 18:05", P6, A9)
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS, "America/Los_Angeles")
    assert parsed["ignored"] == 0 and parsed["n_turns"] == 2 and parsed["orphans"] == 0
    c = {x["item_id"]: x for x in parsed["chats"]}["b2b_01"]
    assert c["response_text"] == A1 and c["followups"] == [FOLLOW]
    assert c["flags"] == ["asked_back"]  # no several_reply_rows, no followup_not_fixed_text
    assert c["first_reply"] == "" and c["cite_refs"] == ["turn1search7"]
    assert c["placeholders"] == ["Searching for solutions...", "Searching for solutions..."]
    assert c["answer_time_raw"] == "12/07/2026 18:01:09 +00:00"
    (tmp_path / "a.csv").write_bytes(csv_bytes(rows))
    (tmp_path / "Payroll Help 1.md").write_bytes(cp_md(A1))  # the final answer's Markdown
    (tmp_path / "Next 1.md").write_bytes(cp_md(A9))
    rep = exports.check_folder("copilot", "w1d1", tmp_path, PROMPTS, ["b2b_06", "b2b_01"],
                               day_date="2026-12-07", tz_name="America/Los_Angeles")
    assert rep["complete"], exports.format_report(rep)
    row = rep["rows"][1]
    assert row["flags"] == ["asked_back"] and row["doc"]["name"] == "Payroll Help 1"
    text = exports.format_report(rep)
    assert ("Asked back and answered: row 2 (b2b_01). The app asked a question, you replied, "
            "and its final answer is used. This is not an error. Nothing to do.") in text
    assert "Error answer" not in text and "Ignored" not in text and "Different follow-up" not in text
    assert "Follow-ups sent (1): " + FOLLOW in exports.format_row(rep, 2)


def test_pilot_row_7_style_replies_are_followups_not_chats(tmp_path):
    # The pilot's collector answered the question in her own words, twice.
    rows = asked_back("Payroll Software", "11/19 18:00", P1, A1, replies=("Workday", "Payroll only"))
    (tmp_path / "a.csv").write_bytes(csv_bytes(rows))
    (tmp_path / "Payroll Software 1.md").write_bytes(cp_md(A1))
    rep = exports.check_folder("copilot", "pilot", tmp_path, PROMPTS, ["b2b_01"],
                               day_date="2026-11-19", tz_name="America/Los_Angeles")
    assert rep["complete"] and rep["ignored"] == 0, exports.format_report(rep)
    row = rep["rows"][0]
    assert row["flags"] == ["asked_back", "followup_not_fixed_text"]
    assert row["chat"]["followups"] == ["Workday", "Payroll only"]
    assert row["chat"]["response_text"] == A1
    text = exports.format_report(rep)
    assert "Asked back and answered: row 1 (b2b_01)" in text
    assert ("Different follow-up: on row 1 (b2b_01) your reply to the question was not the "
            "follow-up text from the page. Nothing to redo.") in text
    assert "The chat is there. Nothing to redo." in text


def test_earlier_reply_does_not_make_several_reply_rows():
    question = "Which payroll system do you use today?"
    rows = asked_back("Q", "12/07 18:00", P1, A1, question=question)
    c = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)["chats"][0]
    assert c["flags"] == ["asked_back"] and c["first_reply"] == question
    assert c["response_text"] == A1
    # two real replies after the follow-up: flagged, the last is the answer
    rows.append([rows[-1][0].replace(":09 +", ":30 +"), A14, "bot", "Q"])
    c = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)["chats"][0]
    assert c["flags"] == ["asked_back", "several_reply_rows"] and c["response_text"] == A14


def test_a_late_non_study_message_is_its_own_chat():
    rows = asked_back("Q", "12/07 18:00", P1, A1)
    # the follow-up comes 13 hours after the prompt (past FOLLOWUP_WINDOW): not a follow-up
    for r in rows[4:]:
        r[0] = r[0].replace("12/07/2026 18:01:", "12/08/2026 07:01:")
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    assert parsed["ignored"] == 1
    c = parsed["chats"][0]
    assert c["followups"] == [] and c["response_text"] == "" and "asked_back" not in c["flags"]
    rep = exports.check_day("copilot", "w1d1", parsed, ["b2b_01"], PROMPTS)
    assert "error_answer" in rep["rows"][0]["flags"]
    assert "do not redo it: paste the follow-up text" in exports.format_report(rep)


def test_a_followup_after_the_usage_limit_wait_is_still_a_followup():
    rows = asked_back("Q", "12/07 18:00", P1, A1)
    # Copilot's limit hit before the reply; the reply comes after it lifts, 4 hours later
    for r in rows[4:]:
        r[0] = r[0].replace("12/07/2026 18:01:", "12/07/2026 22:01:")
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    c = parsed["chats"][0]
    assert parsed["ignored"] == 0 and "asked_back" in c["flags"] and c["followups"] == [FOLLOW]


def test_still_asking_after_two_followups_needs_no_redo(tmp_path):
    rows = asked_back("Q", "12/07 18:00", P1, "", replies=(FOLLOW, FOLLOW), cite=None)
    (tmp_path / "a.csv").write_bytes(csv_bytes(rows))
    rep = exports.check_folder("copilot", "w1d1", tmp_path, PROMPTS, ["b2b_01"],
                               day_date="2026-12-07")
    assert rep["rows"][0]["flags"] == ["asked_back", "still_asking"]
    assert rep["complete"], exports.format_report(rep)  # no Markdown needed, no redo
    assert "Still asking: row 1 (b2b_01)" in exports.format_report(rep)


def test_a_second_study_prompt_in_the_chat_is_still_a_new_chat():
    rows = cp_chat("Same", "12/07 18:00", P1, A1) + cp_chat("Same", "12/07 18:02", P6, A9)
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS)
    assert [c["item_id"] for c in parsed["chats"]] == ["b2b_01", "b2b_06"]
    assert all(c["followups"] == [] for c in parsed["chats"])


def test_copilot_rows_run_over_to_a_second_date():
    # the daily limit: rows 1 and 2 on Dec 7, row 3 on Dec 8
    rows = (cp_chat("A", "12/07 18:00", P1, A1) + cp_chat("B", "12/07 18:05", P6, A9)
            + cp_chat("C", "12/08 18:00", P9, A14))
    parsed = exports.parse_copilot_csv(csv_bytes(rows), PROMPTS, "America/Los_Angeles")
    sheet = ["b2b_01", "b2b_06", "b2b_09"]
    one = exports.check_day("copilot", "w1d1", parsed, sheet, PROMPTS, day_date="2026-12-07")
    assert one["n_found"] == 2 and one["other_days"] == {"2026-12-08": 1}
    two = exports.check_day("copilot", "w1d1", parsed, sheet, PROMPTS,
                            day_date=["2026-12-08", "2026-12-07"])
    assert two["n_found"] == 3 and two["other_days"] == {}
    assert two["day_date"] == "2026-12-07, 2026-12-08"
    two["files"] = {"used": ["a.csv"], "found": 1}
    assert "chats from 2026-12-07 and 2026-12-08." in exports.format_report(two)


def test_gemini_top_right_export_with_a_followup_scores_the_last_response(tmp_path):
    turns = [(P1, simple_answer("Which CRM do you use today?"), []),
             (FOLLOW, rich_answer(), SOURCES)]
    (tmp_path / "a.docx").write_bytes(make_docx(turns, chat_id="g1"))
    rep = exports.check_folder("gemini", "w1d1", tmp_path, PROMPTS, ["b2b_01"])
    assert rep["complete"], exports.format_report(rep)
    row = rep["rows"][0]
    assert row["flags"] == ["asked_back"]
    c = row["chat"]
    assert c["followups"] == [FOLLOW] and c["first_reply"] == "Which CRM do you use today?"
    assert c["response_text"].startswith("Here are some options.") and LONG in c["response_text"]
    assert [s["url"] for s in c["sources"]] == [u for _t, u in SOURCES]
    assert rep["sent_inside"] == [] and "multi_turn" not in row["flags"]
    assert "Asked back and answered: row 1 (b2b_01)" in exports.format_report(rep)


def test_gemini_md_followup_not_fixed_text_and_still_asking():
    md = (GEMINI_MD + "\n---\n\n*User prompt: Workday*\n\nResponse: Which modules?\n\n---\n\n"
          "*User prompt: " + FOLLOW + "*\n\nResponse: " + LONG + "\n")
    doc = exports.parse_gemini_md(md)
    assert len(doc["turns"]) == 3
    recs = [{"file": "x.md", "inner_path": "", "sha256": "0" * 64, "kind": "md",
             "file_time": None, "doc": doc, "error": None}]
    rep = exports.check_day("gemini", "w1d1", recs, ["b2b_01"], PROMPTS)
    row = rep["rows"][0]
    assert row["flags"] == ["asked_back", "followup_not_fixed_text"]
    assert row["chat"]["followups"] == ["Workday", FOLLOW] and row["chat"]["response_text"] == LONG
    assert row["chat"]["sources"] == []  # the last response's own sources
    # still asking after the follow-ups
    doc["turns"][-1]["response_text"] = "Which payroll modules do you need?"
    rep = exports.check_day("gemini", "w1d1", recs, ["b2b_01"], PROMPTS)
    assert rep["rows"][0]["flags"] == ["asked_back", "followup_not_fixed_text", "still_asking"]
    assert rep["complete"]


def test_gemini_doc_without_a_prompt_explains_the_export_button(tmp_path):
    # "Export to Docs" under the answer: no "User prompt:" turn and no chat link.
    body = [_p(_run("CRM options"), style="Heading1"), _p(_run(LONG))]
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{"".join(body)}</w:body></w:document>')
    (tmp_path / "gemini docs.zip").write_bytes(_zip([("gemini docs/a.docx", _zip([("word/document.xml", doc)]))]))
    rep = exports.check_folder("gemini", "w1d1", tmp_path, PROMPTS, ["b2b_01"])
    assert not rep["complete"] and rep["no_prompt_docs"] == 1
    text = exports.format_report(rep)
    assert "1 Word file has no prompt in it" in text
    assert "export button at the top right of the chat window" in text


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
