"""Read and check the collector's exports for experiment 013 (arms ``cp_paid``, ``gm_paid``).

STDLIB ONLY. This file is copied into the collector's kit (``tools/exports.py``) and runs
with a plain ``python3`` (3.8 or newer) on the collector's computer, with no packages
installed. Keep it that way: no pandas, no ``aeo_research``, nothing outside the standard
library. ``tests/test_exp013_exports.py`` checks the imports.

What it reads (spec, A0 "Exports"):

- **Gemini**: one Google Doc per chat, exported with the export button at the top right
  of the chat window (the whole chat; "Export to Docs" under an answer leaves the prompt
  out, pilot 2026-11-19), downloaded from Drive as a folder zip of ``.docx`` files, as
  loose ``.docx`` files, or as Markdown (``.md``, e.g. through the Drive API). Each Doc
  holds a title, the chat's URL, then per turn ``User prompt: ...``, ``Response: ...``,
  the answer, and an optional ``Sources`` list.
- **Copilot**, two parts (seen on real files, 2026-11-17):

  1. The "Copilot Chat activity history" CSV from the account's privacy page: every
     chat on the account, header ``CreatedAt,MessageContent,Author,ChatName``, times
     in UTC (``11/17/2026 15:05:45 +00:00``). Per chat: a ``user`` row, an empty
     ``api_tool`` row, a ``bot`` placeholder ("Searching for solutions..."), then the
     ``bot`` answer in Markdown. Citations are private-use markers
     (``\\ue200cite\\ue202turn1search7\\ue201``) with no links. There is no chat id,
     only the chat's auto title. This file is the record of prompt, time and answer.
  2. One Markdown file per answer: the answer exported to Word (saved to OneDrive),
     then Word for the web > File > Export > Download as Markdown. It holds the answer
     with its source links as ``[[Shortened ti...tle]](url)``, but no prompt and no
     time, so each file is joined to its CSV chat by answer text
     (:func:`text_similarity`) and supplies only the sources. A ``.docx`` of the same
     Word file is read too.

What it checks (spec, wave procedure 4 and Audit A): each row of the day's page has
exactly one chat whose user message equals its prompt (exactly, or after whitespace,
quote-mark and Markdown-escape normalization); no error answers; for Copilot, a
Markdown file for every answer; duplicates, short answers, questions back and
multi-prompt chats are reported. When an app asked a question back and the collector
replied (ideally with :data:`FOLLOWUP_TEXT`), the reply is a follow-up of the same chat,
not a new chat, and the final answer is the one scored (``asked_back``). :func:`format_report` writes the result in plain
English for the collector, by row number on their page.

Copilot and Gemini files may share a day's folder: a ``.md`` or ``.docx`` that holds a
Gemini chat (a ``User prompt:`` turn or a gemini.google.com link) is Gemini's, any
other is Copilot's.
"""

from __future__ import annotations

import csv
import difflib
import hashlib
import io
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone

try:  # 3.9+; without it, aware times are shown in the computer's local time
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

# ---------------------------------------------------------------- prompt normalization

_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
}
_SPACES = "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
_ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff"
_TRANSLATE = {ord(k): v for k, v in _QUOTES.items()}
_TRANSLATE.update({ord(c): " " for c in _SPACES})
_TRANSLATE.update({ord(c): None for c in _ZERO_WIDTH})
#: CommonMark: a backslash before any ASCII punctuation is an escape. Covers the ones
#: Google's Markdown export writes (\- \> \* \. \_ \# \( \) \[ \] \! \: \$ ...).
_MD_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")


def unescape_markdown(s: str) -> str:
    return _MD_ESCAPE.sub(r"\1", s or "")


def normalize_prompt(s: str) -> str:
    """NFC; curly quotes and apostrophes to straight; non-breaking and other odd spaces to
    a space; zero-width characters dropped; Markdown backslash escapes undone; runs of
    whitespace collapsed; ends stripped."""
    s = unicodedata.normalize("NFC", s or "")
    s = unescape_markdown(s)
    s = s.translate(_TRANSLATE)
    return re.sub(r"\s+", " ", s).strip()


class PromptIndex:
    """Look up which study prompt a user message is, and how closely it matches."""

    def __init__(self, prompts: dict):
        self.prompts = dict(prompts)  # item_id -> exact text
        self.by_norm = {}
        for item, text in self.prompts.items():
            self.by_norm.setdefault(normalize_prompt(text), item)

    def match(self, raw: str):
        """(item_id, "exact" | "normalized") or (None, None).

        "exact": the message is the prompt, character for character (only the ends
        trimmed). "normalized": equal after :func:`normalize_prompt`."""
        raw = raw or ""
        item = self.by_norm.get(normalize_prompt(raw))
        if item is None:
            return None, None
        return item, ("exact" if raw.strip() == self.prompts[item] else "normalized")

    def near_miss(self, raw: str, cutoff: float = 0.9):
        """The study prompt this message is almost (a typo or a lost character), else None."""
        norm = normalize_prompt(raw)
        if not norm or norm in self.by_norm:
            return None
        best = difflib.get_close_matches(norm, list(self.by_norm), n=1, cutoff=cutoff)
        return self.by_norm[best[0]] if best else None


def match_prompt(raw: str, prompts: dict):
    """(item_id, "exact" | "normalized") or (None, None). See :class:`PromptIndex`."""
    return PromptIndex(prompts).match(raw)


# ---------------------------------------------------------------- error answers
# Copied from 004 (``harness/answers.py``): the Gemini app's error wordings, seen in 004's
# smoke run. An answer that is empty, or short and starts with one of these, is no answer.

ERROR_ANSWER = re.compile(
    r"^\W*(?:sorry,?\s+)?(?:something went wrong|an error occurred|there was an error|"
    r"i encountered an error|"
    r"i(?:'|’)m having a hard time fulfilling your request|network error)",
    re.I,
)
ERROR_ANSWER_MAX_CHARS = 300
#: Audit A lists answers under 300 characters; the checker flags them for a look.
SHORT_ANSWER_CHARS = 300
#: A first reply that ends in "?" and is shorter than this is a question back (009, dev. 1).
CLARIFYING_MAX_CHARS = 600


#: What the collector pastes when an app asks a question back (the day page's "Copy
#: follow-up" button). Kept equal to ``exp013.FOLLOWUP_TEXT`` (a test checks); the kit
#: also carries it in ``kit_config.json``.
FOLLOWUP_TEXT = "No preference. Please give me your recommendations."
#: A Copilot user message that is not a study prompt, in the chat of a study prompt sent
#: at most this long before, is a follow-up of that prompt (an answer to a question back).
#: Long enough to span Copilot's usage-limit wait (pilot: limit at 12:57, lifted 16:00);
#: the account is used for nothing else, so a later message in the same chat is a reply.
FOLLOWUP_WINDOW = timedelta(hours=12)


def is_followup_text(text: str, followup_text=None) -> bool:
    """True when ``text`` is the fixed follow-up, after :func:`normalize_prompt`."""
    fixed = normalize_prompt(followup_text or FOLLOWUP_TEXT)
    return normalize_prompt(text) == fixed


def is_error_answer(text: str) -> bool:
    text = (text or "").strip()
    return not text or (len(text) <= ERROR_ANSWER_MAX_CHARS and bool(ERROR_ANSWER.search(text)))


def is_clarifying(text: str) -> bool:
    text = (text or "").strip()
    return bool(text) and text.endswith("?") and len(text) < CLARIFYING_MAX_CHARS


# ---------------------------------------------------------------- shared turn parser
# Both Gemini formats are turned into the same "blocks" (one per paragraph or table row:
# kind p | heading | list | table_row, text, links [(text, url)]) and then read by one
# state machine, so the .docx and .md routes cannot drift apart.

_PROMPT_RE = re.compile(r"^\s*User prompt:\s*(.*)$", re.S | re.I)
_RESPONSE_RE = re.compile(r"^\s*Response:\s*(.*)$", re.S | re.I)
_GEMINI_URL = re.compile(r"https?://gemini\.google\.com/\S+")
_CHAT_ID = re.compile(r"/app/([A-Za-z0-9_-]+)")


def _gemini_url(block: dict):
    for _text, url in block.get("links") or []:
        if url and _GEMINI_URL.match(url):
            return url
    m = _GEMINI_URL.search(block.get("text") or "")
    return m.group(0) if m else None


def _render(block: dict) -> str:
    text = (block.get("text") or "").strip()
    kind = block.get("kind")
    if kind == "heading":
        return "## " + text
    if kind == "list":
        return "- " + text
    return text


def _turns_from_blocks(blocks: list) -> dict:
    title = None
    chat_url = None
    turns = []
    cur = None
    mode = None  # None (preamble) | prompt | response | sources
    for b in blocks:
        text = (b.get("text") or "").strip()
        m = _PROMPT_RE.match(text)
        if m:
            cur = {"prompt_parts": [m.group(1).strip()] if m.group(1).strip() else [],
                   "response": [], "sources": [], "sources_marker": None}
            turns.append(cur)
            mode = "prompt"
            continue
        if cur is None:
            if not text:
                continue
            url = _gemini_url(b)
            if url and chat_url is None:
                chat_url = url
            elif title is None:
                title = text
            continue
        if mode == "prompt":
            m = _RESPONSE_RE.match(text)
            if m:
                mode = "response"
                first = m.group(1).strip()
                if first:
                    cur["response"].append(dict(b, text=first, kind="p"))
            elif text:
                cur["prompt_parts"].append(text)
            continue
        if mode == "response":
            if text.rstrip(":").strip().lower() == "sources" and b.get("kind") != "list":
                mode = "sources"
                cur["sources_marker"] = b
            elif text:
                cur["response"].append(b)
            continue
        if mode == "sources":
            if not text:
                continue
            links = [(t, u) for t, u in (b.get("links") or []) if u]
            if links:
                for link_text, url in links:
                    shown = link_text.strip() if len(links) > 1 else text
                    cur["sources"].append({"title": shown, "url": url})
            elif not cur["sources"]:
                # "Sources" was a line of the answer after all: put it back.
                cur["response"].append(cur["sources_marker"])
                cur["response"].append(b)
                cur["sources_marker"] = None
                mode = "response"
            else:
                cur["sources"].append({"title": text, "url": None})
    out_turns = []
    for t in turns:
        answer_links = []
        for b in t["response"]:
            answer_links += [{"title": x, "url": u} for x, u in (b.get("links") or []) if u]
        out_turns.append({
            "prompt": "\n".join(t["prompt_parts"]),
            "response_text": "\n".join(_render(b) for b in t["response"] if (b.get("text") or "").strip()),
            "sources": t["sources"],
            "answer_links": answer_links,
        })
    m = _CHAT_ID.search(chat_url or "")
    return {"title": title, "chat_url": chat_url, "chat_id": m.group(1) if m else None,
            "turns": out_turns}


# ---------------------------------------------------------------- Gemini .docx

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PR = "http://schemas.openxmlformats.org/package/2006/relationships"
_HEADING_STYLE = re.compile(r"^(?:heading\s*([1-9])|title|subtitle)$", re.I)
_FIELD_URL = re.compile(r'HYPERLINK\s+"([^"]+)"', re.I)


def _w(tag: str) -> str:
    return "{%s}%s" % (_W, tag)


def _on(el) -> bool:
    """A Word on/off property (``<w:i/>`` is on; ``w:val="0"`` / ``false`` is off)."""
    if el is None:
        return False
    return el.get(_w("val"), "true").lower() not in ("0", "false", "off", "none")


def _docx_rels(z: zipfile.ZipFile) -> dict:
    try:
        root = ET.fromstring(z.read("word/_rels/document.xml.rels"))
    except KeyError:
        return {}
    return {r.get("Id"): r.get("Target") for r in root.iter("{%s}Relationship" % _PR)}


def _paragraph(p, rels: dict) -> dict:
    ppr = p.find(_w("pPr"))
    style = ""
    numbered = False
    if ppr is not None:
        ps = ppr.find(_w("pStyle"))
        style = ps.get(_w("val"), "") if ps is not None else ""
        numbered = ppr.find(_w("numPr")) is not None
    segments = []  # [text, url, italic]
    field = {"url": None, "in_instr": False, "instr": ""}

    def add(text, url, italic):
        segments.append([text, url or field["url"], italic])

    def run(r, url):
        rpr = r.find(_w("rPr"))
        italic = _on(rpr.find(_w("i"))) if rpr is not None else False
        for c in r:
            tag = c.tag
            if tag == _w("t"):
                add(c.text or "", url, italic)
            elif tag == _w("tab"):
                add("\t", url, italic)
            elif tag in (_w("br"), _w("cr")):
                add("\n", url, italic)
            elif tag == _w("noBreakHyphen"):
                add("-", url, italic)
            elif tag == _w("instrText"):
                field["instr"] += c.text or ""
            elif tag == _w("fldChar"):
                kind = c.get(_w("fldCharType"))
                if kind == "begin":
                    field["instr"] = ""
                elif kind == "separate":
                    m = _FIELD_URL.search(field["instr"])
                    field["url"] = m.group(1) if m else None
                elif kind == "end":
                    field["url"] = None
                    field["instr"] = ""

    def walk(el, url):
        for c in el:
            tag = c.tag
            if tag == _w("pPr") or tag == _w("del"):
                continue
            if tag == _w("r"):
                run(c, url)
            elif tag == _w("hyperlink"):
                rid = c.get("{%s}id" % _R)
                target = rels.get(rid) if rid else None
                if not target and c.get(_w("anchor")):
                    target = None  # a link inside the document, not a URL
                walk(c, target or url)
            elif tag == _w("fldSimple"):
                m = _FIELD_URL.search(c.get(_w("instr"), ""))
                walk(c, m.group(1) if m else url)
            else:  # ins, smartTag, sdt, sdtContent, customXml, ...
                walk(c, url)

    walk(p, None)
    text = "".join(s[0] for s in segments)
    links = []
    for seg_text, url, _it in segments:
        if url and links and links[-1][1] == url:
            links[-1] = (links[-1][0] + seg_text, url)
        elif url:
            links.append((seg_text, url))
    italic = next((s[2] for s in segments if s[0].strip()), False)
    m = _HEADING_STYLE.match(style or "")
    kind = "heading" if m else ("list" if numbered else "p")
    return {"kind": kind, "style": style, "text": text, "links": links, "italic": italic}


def _docx_blocks(el, rels: dict, out: list) -> list:
    for c in el:
        tag = c.tag
        if tag == _w("p"):
            out.append(_paragraph(c, rels))
        elif tag == _w("tbl"):
            for tr in c.findall(_w("tr")):
                cells, links = [], []
                for tc in tr.findall(_w("tc")):
                    paras = [_paragraph(p, rels) for p in tc.iter(_w("p"))]
                    cells.append(" ".join(x["text"].strip() for x in paras if x["text"].strip()))
                    for x in paras:
                        links += x["links"]
                out.append({"kind": "table_row", "style": "", "text": " | ".join(cells),
                            "links": links, "italic": False})
        elif tag == _w("sectPr"):
            continue
        else:  # sdt, sdtContent, customXml ...: look inside
            _docx_blocks(c, rels, out)
    return out


def parse_gemini_docx(data: bytes) -> dict:
    """A Gemini chat exported to Google Docs and downloaded as Word.

    Returns ``{title, chat_url, chat_id, turns: [{prompt, response_text, sources:
    [{title, url}], answer_links}]}``. ``response_text`` is plain text, one line per
    paragraph, headings as ``## ``, list items as ``- ``, table rows as cells joined by
    `` | ``. Raises ``ValueError`` when the file is not a Word document."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        xml = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as e:
        raise ValueError("not a Word (.docx) file") from e
    rels = _docx_rels(z)
    root = ET.fromstring(xml)
    body = root.find(_w("body"))
    blocks = _docx_blocks(body if body is not None else root, rels, [])
    return _turns_from_blocks(blocks)


# ---------------------------------------------------------------- Gemini .md

_PLACE = 0xE000  # private-use code points stand in for escaped characters
_MD_LINK = re.compile(
    r"\[((?:\\.|[^\]\\])*)\]\(\s*(<[^>]*>|(?:\\.|[^()\s\\]|\([^()\s]*\))*)(?:\s+\"[^\"]*\")?\s*\)")
_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
_EMPH = [
    re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1"),
    re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])"),
    re.compile(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])"),
    re.compile(r"~~(?=\S)(.+?)(?<=\S)~~"),
]


def _protect(s: str) -> str:
    return _MD_ESCAPE.sub(lambda m: chr(_PLACE + ord(m.group(1))), s)


def _restore(s: str) -> str:
    return re.sub("[\ue000-\ue07f]", lambda m: chr(ord(m.group(0)) - _PLACE), s)


def _strip_emphasis(s: str) -> str:
    for _ in range(3):  # nested emphasis
        before = s
        s = _EMPH[0].sub(lambda m: m.group(2), s)
        for rx in _EMPH[1:]:
            s = rx.sub(lambda m: m.group(1), s)
        if s == before:
            break
    return s


def _md_inline(s: str):
    """(plain text, [(link text, url)]) of one line of Markdown."""
    s = _protect(s)
    links = []

    def link(m):
        text = _restore(_strip_emphasis(m.group(1)))
        url = m.group(2).strip()
        if url.startswith("<") and url.endswith(">"):
            url = url[1:-1]
        url = _restore(url)
        links.append((text, url))
        return m.group(1)

    s = _MD_LINK.sub(link, s)
    s = _AUTOLINK.sub(lambda m: (links.append((_restore(m.group(1)), _restore(m.group(1)))) or m.group(1)), s)
    s = _strip_emphasis(s)
    return _restore(s), links


_MD_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_MD_LIST = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+(.*)$")
_MD_TABLE_SEP = re.compile(r"^\s*:?-{2,}:?\s*$")
_MD_QUOTE = re.compile(r"^\s*>\s?")
_MD_RULE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")


def _md_cells(line: str) -> list:
    s = _protect(line.strip())
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [_restore(c) for c in s.split("|")]


#: A Copilot source link in Word's Markdown: ``[[Manage you...dashboard]](https://...)``
#: (the link text is the shortened title in square brackets). Several are joined by
#: ", ". URLs may hold balanced parentheses.
_CHIP_URL = r"<?((?:[^\s()<>]|\([^\s()<>]*\))+)>?"
_CHIP = re.compile(r"\[\[((?:\\.|[^\]\\])*)\]\]\(\s*" + _CHIP_URL + r"\s*\)")
_CHIP_NC = r"\[\[(?:\\.|[^\]\\])*\]\]\(\s*<?(?:[^\s()<>]|\([^\s()<>]*\))+>?\s*\)"
_CHIP_RUN = re.compile(r"[ \t]*" + _CHIP_NC + r"(?:[ \t]*,[ \t]*" + _CHIP_NC + r")*")


def parse_gemini_md(text: str) -> dict:
    """The same Gemini Doc exported as Markdown. Same return shape as
    :func:`parse_gemini_docx`; escapes undone, emphasis markers removed."""
    return _turns_from_blocks(_md_blocks(text))


def _md_blocks(text: str, chips=None) -> list:
    """Markdown as blocks (see the shared turn parser). With a list ``chips``, Copilot
    source links (:data:`_CHIP`) are taken out of each line first and appended to it as
    ``{"title", "url"}``."""
    blocks = []
    for raw in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        while _MD_QUOTE.match(line):
            line = _MD_QUOTE.sub("", line, count=1)
        if chips is not None and "[[" in line:
            for m in _CHIP.finditer(line):
                chips.append({"title": unescape_markdown(m.group(1)).strip(),
                              "url": m.group(2)})
            line = _CHIP_RUN.sub("", line).rstrip()
            if not line.strip():
                continue
        # A thematic break (Drive's Markdown export puts "---" between turns) is a
        # separator, like an empty paragraph, never an answer line or a source.
        if not line.strip() or _MD_RULE.match(line):
            blocks.append({"kind": "p", "text": "", "links": []})
            continue
        m = _MD_HEADING.match(line)
        if m:
            plain, links = _md_inline(m.group(2))
            blocks.append({"kind": "heading", "text": plain, "links": links})
            continue
        if line.lstrip().startswith("|"):
            cells = _md_cells(line)
            if all(_MD_TABLE_SEP.match(c) for c in cells if c.strip()):
                continue
            parts = [_md_inline(c) for c in cells]
            blocks.append({"kind": "table_row", "text": " | ".join(p[0].strip() for p in parts),
                           "links": [x for p in parts for x in p[1]]})
            continue
        m = _MD_LIST.match(line)
        if m:
            plain, links = _md_inline(m.group(1))
            blocks.append({"kind": "list", "text": plain, "links": links})
            continue
        plain, links = _md_inline(line)
        blocks.append({"kind": "p", "text": plain, "links": links})
    return blocks


# ---------------------------------------------------------------- Copilot answer files

_BRACKETED = re.compile(r"^\s*\[(.*)\]\s*$", re.S)


def _copilot_answer(blocks: list, sources: list) -> dict:
    answer_links = []
    for b in blocks:
        answer_links += [{"title": t.strip(), "url": u} for t, u in (b.get("links") or []) if u]
    seen, unique = set(), []
    for s in sources:
        if s["url"] and s["url"] not in seen:
            seen.add(s["url"])
            unique.append(s)
    return {"response_text": "\n".join(_render(b) for b in blocks if (b.get("text") or "").strip()),
            "sources": unique, "answer_links": answer_links}


def parse_copilot_md(text: str) -> dict:
    """One Copilot answer exported to Word and downloaded as Markdown.

    Returns ``{response_text, sources: [{title, url}], answer_links}``: the answer as
    plain text (as :func:`parse_gemini_docx` renders it), with the source links taken
    out into ``sources`` (each URL once, in order) and its other links in
    ``answer_links``."""
    chips = []
    blocks = _md_blocks(text, chips)
    return _copilot_answer(blocks, chips)


def parse_copilot_docx(data: bytes) -> dict:
    """The same Word file as a ``.docx`` (not seen yet: links whose text is in square
    brackets are taken as sources, as in the Markdown). Same return shape as
    :func:`parse_copilot_md`."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        xml = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as e:
        raise ValueError("not a Word (.docx) file") from e
    root = ET.fromstring(xml)
    body = root.find(_w("body"))
    blocks, sources = [], []
    for b in _docx_blocks(body if body is not None else root, _docx_rels(z), []):
        text, keep = b["text"], []
        for link_text, url in b["links"]:
            m = _BRACKETED.match(link_text)
            if m and url:
                sources.append({"title": m.group(1).strip(), "url": url})
                text = text.replace(link_text, "", 1)
            else:
                keep.append((link_text, url))
        if len(keep) != len(b["links"]):
            text = re.sub(r"[ \t]*(?:,[ \t]*)+$", "", text.rstrip())
            text = re.sub(r"[ \t]*(?:,[ \t]*){2,}", ", ", text)
        if not text.strip() and len(keep) != len(b["links"]):
            continue
        blocks.append(dict(b, text=text, links=keep))
    return _copilot_answer(blocks, sources)


def _is_gemini_doc(doc) -> bool:
    return bool(doc and (doc.get("turns") or doc.get("chat_url")))


_WORDS = re.compile(r"[0-9a-z]+")
_LINE_MARK = re.compile(r"^\s*(?:#{1,6}|[-*+]|\d{1,3}[.)])\s+", re.M)
_ANY_URL = re.compile(r"https?://[^\s)\]>]+")


def _shingles(text: str, n: int = 3) -> frozenset:
    t = _LINE_MARK.sub(" ", _ANY_URL.sub(" ", text or ""))
    words = _WORDS.findall(unicodedata.normalize("NFKC", t).lower())
    if len(words) < n:
        return frozenset([" ".join(words)]) if words else frozenset()
    return frozenset(" ".join(words[i:i + n]) for i in range(len(words) - n + 1))


def text_similarity(a: str, b: str) -> float:
    """Jaccard similarity of two answers' word 3-grams (0 to 1), after dropping URLs,
    Markdown line marks, punctuation and case. The same answer read from the CSV and
    from its Markdown file scores near 1; two different answers to one prompt score far
    lower."""
    return _jaccard(_shingles(a), _shingles(b))


def _jaccard(sa, sb) -> float:
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


#: A Markdown file is joined to the CSV chat it is most similar to, if at least this.
DOC_MATCH_MIN = 0.5


# ---------------------------------------------------------------- reading a folder

_SKIP_PARTS = ("__MACOSX",)


def _skip_name(name: str) -> bool:
    parts = re.split(r"[\\/]", name)
    base = parts[-1]
    return (not base or base.startswith(".") or base.startswith("~$")
            or any(p in _SKIP_PARTS for p in parts))


def _iter_zip(z, exts, prefix="", depth=0):
    for info in z.infolist():
        if info.is_dir() or _skip_name(info.filename):
            continue
        ext = os.path.splitext(info.filename)[1].lower()
        if ext == ".zip" and depth < 2:  # a zip inside a zip (a Drive folder download)
            try:
                inner = zipfile.ZipFile(io.BytesIO(z.read(info)))
            except zipfile.BadZipFile:
                continue
            with inner:
                yield from _iter_zip(inner, exts, prefix + info.filename + "/", depth + 1)
        elif ext in exts:
            try:
                when = datetime(*info.date_time)
            except ValueError:
                when = None
            yield prefix + info.filename, z.read(info), when


def iter_export_files(folder, exts):
    """Yield ``(file name, inner path, bytes, file time)`` for files with one of ``exts``
    (lower-case, with the dot) in ``folder`` (any depth), including inside ``.zip`` files
    and zips inside those. ``inner path`` is ``""`` for a loose file. ``file time`` is
    the zip entry's time or the file's modification time (local, naive)."""
    folder = str(folder)
    if not os.path.isdir(folder):
        return
    paths = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not _skip_name(d))
        for f in sorted(filenames):
            if not _skip_name(f):
                paths.append(os.path.join(dirpath, f))
    for path in paths:
        name = os.path.relpath(path, folder)
        ext = os.path.splitext(path)[1].lower()
        if ext == ".zip":
            try:
                z = zipfile.ZipFile(path)
            except zipfile.BadZipFile:
                yield name, "", None, None
                continue
            with z:
                for inner, data, when in _iter_zip(z, exts):
                    yield name, inner, data, when
        elif ext in exts:
            with open(path, "rb") as f:
                data = f.read()
            yield name, "", data, datetime.fromtimestamp(os.path.getmtime(path))


def _doc_fingerprint(doc: dict) -> str:
    parts = [doc.get("chat_url") or ""]
    for t in doc.get("turns") or []:
        parts += [t["prompt"], t["response_text"]] + [s.get("url") or "" for s in t["sources"]]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def load_gemini_exports(folder) -> list:
    """One record per Gemini export file in ``folder``: loose ``.docx`` / ``.md`` files and
    ``.docx`` / ``.md`` inside ``.zip`` files (a Drive folder download), at any depth.

    Record: ``{file, inner_path, sha256, kind, file_time, doc, error}``. The same Doc
    found twice (byte-identical, or the same chat with the same content, e.g. an older
    zip left next to a newer one) is kept once."""
    out, seen_bytes, seen_docs = [], set(), set()
    for name, inner, data, when in iter_export_files(folder, (".docx", ".md")):
        if data is None:
            out.append({"file": name, "inner_path": inner, "sha256": None, "kind": "zip",
                        "file_time": None, "doc": None, "error": "not a readable zip file"})
            continue
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen_bytes:
            continue
        seen_bytes.add(digest)
        kind = "md" if (inner or name).lower().endswith(".md") else "docx"
        rec = {"file": name, "inner_path": inner, "sha256": digest, "kind": kind,
               "file_time": when.isoformat(timespec="seconds") if when else None,
               "doc": None, "error": None}
        try:
            if kind == "md":
                rec["doc"] = parse_gemini_md(data.decode("utf-8-sig", errors="replace"))
            else:
                rec["doc"] = parse_gemini_docx(data)
        except (ValueError, ET.ParseError) as e:
            rec["error"] = str(e) or type(e).__name__
        if rec["doc"] is not None and rec["doc"].get("turns"):  # a file with no chat is never a copy
            fp = _doc_fingerprint(rec["doc"])
            if fp in seen_docs:
                continue
            seen_docs.add(fp)
        out.append(rec)
    return out


_COPY_SUFFIX = re.compile(r"(?:\s*\(\d+\))+$")


def load_copilot_docs(folder) -> list:
    """One record per Copilot answer file in ``folder``: ``.md`` and ``.docx``, loose or
    in zips, that are not Gemini chats. Record: ``{file, inner_path, sha256, kind,
    file_time, name, doc, error}``; ``name`` is the file name without extension or a
    download's " (1)" suffix. Byte-identical files are kept once."""
    out, seen = [], set()
    for name, inner, data, when in iter_export_files(folder, (".docx", ".md")):
        if data is None:
            continue  # an unreadable zip: Gemini's report lists it
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        path = inner or name
        kind = "md" if path.lower().endswith(".md") else "docx"
        rec = {"file": name, "inner_path": inner, "sha256": digest, "kind": kind,
               "file_time": when.isoformat(timespec="seconds") if when else None,
               "name": _COPY_SUFFIX.sub("", os.path.splitext(re.split(r"[\\/]", path)[-1])[0]),
               "doc": None, "error": None}
        try:
            if kind == "md":
                text = data.decode("utf-8-sig", errors="replace")
                if _is_gemini_doc(parse_gemini_md(text)):
                    continue
                rec["doc"] = parse_copilot_md(text)
            else:
                if _is_gemini_doc(parse_gemini_docx(data)):
                    continue
                rec["doc"] = parse_copilot_docx(data)
        except (ValueError, ET.ParseError) as e:
            rec["error"] = str(e) or type(e).__name__
        out.append(rec)
    return out


# ---------------------------------------------------------------- times

_ISO = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{1,2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?)?"
    r"\s*(Z|UTC|GMT|[+-]\d{2}(?::?\d{2})?)?$", re.I)
_TIME_FORMATS = (
    "%m/%d/%Y %I:%M:%S %p",
    "%m/%d/%Y %I:%M %p",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",  # day-first last: 03/04 reads as March 4 unless it cannot
    "%d/%m/%Y %H:%M",
)


_OFFSET = re.compile(r"^(.*?)\s*(?:UTC|GMT)?([+-])(\d{1,2}):?(\d{2})$", re.I)


def parse_time(raw: str, day_first: bool = False):
    """A datetime from an export's time text, or None. Aware when the text has a zone
    (``Z``, ``UTC``, or an offset such as ``+00:00``). Slash dates are read month first
    (``11/24/2026``) unless ``day_first``, or unless month first cannot be right."""
    s = (raw or "").strip()
    m = _OFFSET.match(s)
    if m and "/" in m.group(1):
        base = parse_time(m.group(1), day_first)
        if base is None:
            return None
        sign = -1 if m.group(2) == "-" else 1
        off = timezone(sign * timedelta(hours=int(m.group(3)), minutes=int(m.group(4))))
        return base.replace(tzinfo=off)
    if day_first and "/" in s:
        for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M:%S %p",
                    "%d/%m/%Y %I:%M %p"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
    if not s:
        return None
    m = _ISO.match(s)
    if m:
        y, mo, d, hh, mm, ss, frac, zone = m.groups()
        micro = int((frac or "0")[:6].ljust(6, "0"))
        try:
            dt = datetime(int(y), int(mo), int(d), int(hh or 0), int(mm or 0), int(ss or 0), micro)
        except ValueError:
            return None
        if zone:
            z = zone.upper()
            if z in ("Z", "UTC", "GMT"):
                return dt.replace(tzinfo=timezone.utc)
            sign = -1 if z[0] == "-" else 1
            digits = z[1:].replace(":", "")
            hours, mins = int(digits[:2]), int(digits[2:4] or 0)
            return dt.replace(tzinfo=timezone(sign * timedelta(hours=hours, minutes=mins)))
        return dt
    if re.fullmatch(r"\d{10}(?:\d{3})?", s):
        secs = int(s) / (1000 if len(s) == 13 else 1)
        return datetime.fromtimestamp(secs, tz=timezone.utc)
    zone = None
    m2 = re.match(r"^(.*?)\s*(Z|UTC|GMT)$", s, re.I)
    if m2:
        s, zone = m2.group(1), timezone.utc
    for fmt in _TIME_FORMATS:
        try:
            dt = datetime.strptime(s, fmt)
        except ValueError:
            continue
        return dt.replace(tzinfo=zone) if zone else dt
    return None


def local_date(dt, tz_name=None):
    """The calendar date of ``dt`` where the collector is: aware times are converted to
    ``tz_name`` (or the computer's own zone); naive times are taken as local already."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.date()
    if tz_name and ZoneInfo is not None:
        try:
            return dt.astimezone(ZoneInfo(tz_name)).date()
        except Exception:  # noqa: BLE001  unknown zone name: fall back to local
            pass
    return dt.astimezone().date()


def _sort_value(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.timestamp()  # local
    return dt.timestamp()


# ---------------------------------------------------------------- Copilot .csv

def _decode(data) -> str:
    if isinstance(data, str):
        return data.lstrip("\ufeff")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


_MD_URL_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
_BARE_URL = re.compile(r"https?://[^\s<>()\[\]\"'`]+")


def extract_links(text: str) -> list:
    """Markdown links and bare URLs in an answer, in order, each URL once."""
    out, seen = [], set()
    spans = []
    for m in _MD_URL_LINK.finditer(text or ""):
        url = m.group(2)
        spans.append(m.span())
        if url not in seen:
            seen.add(url)
            out.append({"title": m.group(1).strip(), "url": url})
    for m in _BARE_URL.finditer(text or ""):
        if any(a <= m.start() < b for a, b in spans):
            continue
        url = m.group(0).rstrip(".,;:!?")
        if url not in seen:
            seen.add(url)
            out.append({"title": "", "url": url})
    return out


#: The "Copilot Chat activity history" columns (matched case-insensitively).
_CP_COLUMNS = {"time": "CreatedAt", "message": "MessageContent", "author": "Author",
               "chat": "ChatName"}
#: Copilot's inline markers: U+E200 name U+E202 payload (U+E202 payload ...) U+E201.
_MARKER = re.compile(r"[ \t]*\ue200([A-Za-z_]+)\ue202(.*?)\ue201", re.S)
_CITE_REF = re.compile(r"turn\d+[a-z_]+\d+", re.I)
_PUA = re.compile(r"[\ue200-\ue2ff]")
#: A bot row this short that ends in "..." is a placeholder ("Searching for solutions...").
INTERIM_MAX_CHARS = 80
_SLASH_DATE = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/\d{4}")


def clean_copilot_text(text: str):
    """``(answer, cite_refs, n_other_markers)`` for one answer from the CSV.

    Citation markers are removed (with the space before them) and their refs
    (``turn1search7``) listed, each once. Any other marker keeps its payload as text, so
    no words are lost, and is counted so the pilot sees it. Stray marker characters are
    dropped."""
    refs, other = [], [0]

    def sub(m):
        if m.group(1).lower().endswith("cite"):
            for ref in _CITE_REF.findall(m.group(2)):
                if ref not in refs:
                    refs.append(ref)
            return ""
        other[0] += 1
        return " " + _PUA.sub(" ", m.group(2)).strip()

    out = _PUA.sub("", _MARKER.sub(sub, text or ""))
    return out.strip(), refs, other[0]


def _is_interim(message: str) -> bool:
    s = (message or "").strip()
    return bool(s) and len(s) <= INTERIM_MAX_CHARS and s.endswith(("...", "…"))


def _day_first(raws) -> bool:
    """True when the file's slash dates can only be day first (some first field over 12,
    no second field over 12)."""
    first = second = 0
    for s in raws:
        m = _SLASH_DATE.match(s or "")
        if m:
            first += int(m.group(1)) > 12
            second += int(m.group(2)) > 12
    return first > 0 and second == 0


def _within(start, later, window) -> bool:
    """True when ``later`` is at most ``window`` after ``start`` (and not before it).
    Unknown times (unreadable in the file) count as within: the rows are then taken in
    file order."""
    if start is None or later is None:
        return True
    if (start.tzinfo is None) != (later.tzinfo is None):
        return True
    delta = later - start
    return timedelta(0) <= delta <= window


def parse_copilot_csv(data, prompts: dict, tz_name=None, followup_text=None) -> dict:
    """The "Copilot Chat activity history" CSV, as study chats.

    ``prompts``: item_id -> exact prompt text. Rules:

    - Header names are matched case-insensitively; a UTF-8 BOM is dropped; quoted fields
      may span lines. A file without the four columns is the wrong export (ValueError).
    - Rows are read in time order (the file may list the newest first). With no chat id,
      chats are rebuilt from the rows: each row by the user (Author ``user``, or the
      Author of rows that equal a study prompt) starts a chat; later rows with the same
      ChatName belong to it until the next user row with that ChatName. So a second
      prompt asked inside a chat cannot be told from a new chat with the same name;
      :func:`check_day` notes rows that share a name.
    - Question back: a user row that is NOT a study prompt, whose ChatName has an open
      study chat started at most :data:`FOLLOWUP_WINDOW` earlier, is a follow-up of that
      chat (the collector's reply to a question), not a new chat. The chat is flagged
      ``asked_back`` and keeps its follow-ups in ``followups``; a follow-up that is not
      the fixed text (``followup_text``, default :data:`FOLLOWUP_TEXT`) adds
      ``followup_not_fixed_text``.
    - A reply "counts" when it is not empty, not by a tool (``api_tool``) and not a
      placeholder ("Searching for solutions..."). The answer of a chat with no follow-up
      is the longest such reply; of a chat with follow-ups, the last such reply after the
      last follow-up (else, as before, the longest of the chat). More than one such reply
      after the last user message is flagged ``several_reply_rows``. Citation markers are
      removed (:func:`clean_copilot_text`); ``response_raw`` keeps the text as exported.
    - A chat whose prompt is not a study prompt (a practice chat) is ignored but counted.

    Returns ``{chats, n_rows, n_turns, n_conversations, ignored, near_misses, warnings,
    authors, orphans, day_first, newest_first}``. Chats carry no ``sources``: those come
    from the Markdown files (:func:`check_day`).
    """
    text = _decode(data)
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration:
        return {"chats": [], "n_rows": 0, "n_turns": 0, "n_conversations": 0, "ignored": 0,
                "near_misses": [], "warnings": ["the Copilot file is empty"], "authors": {},
                "orphans": 0, "day_first": False, "newest_first": False}
    names = [h.strip().lstrip("\ufeff").lower() for h in header]
    idx = {}
    for key, col in _CP_COLUMNS.items():
        if col.lower() not in names:
            raise ValueError(f"no '{col}' column, so it is not the Copilot Chat activity "
                             f"history (header {header})")
        idx[key] = names.index(col.lower())
    rows = []
    for n, row in enumerate(reader, start=2):
        if not any(c.strip() for c in row):
            continue
        row = row + [""] * (len(names) - len(row))
        rows.append({"chat": row[idx["chat"]].strip(), "time_raw": row[idx["time"]].strip(),
                     "author": row[idx["author"]].strip(), "message": row[idx["message"]],
                     "line": n, "order": len(rows)})
    day_first = _day_first(r["time_raw"] for r in rows)
    for r in rows:
        r["time"] = parse_time(r["time_raw"], day_first)
    newest_first = False
    if len(rows) > 1 and all(r["time"] is not None for r in rows):
        if _sort_value(rows[0]["time"]) > _sort_value(rows[-1]["time"]):
            rows.reverse()  # rows from the same second keep their order
            newest_first = True
        rows.sort(key=lambda r: _sort_value(r["time"]))
    index = PromptIndex(prompts)
    user_authors = {}
    for r in rows:
        if index.match(r["message"])[0] is not None:
            user_authors[r["author"]] = user_authors.get(r["author"], 0) + 1
    turns, open_turn, orphans = [], {}, 0
    for r in rows:
        if r["author"] in user_authors or r["author"].lower() == "user":
            prev = open_turn.get(r["chat"])
            if (prev is not None and prev["item"][0] is not None
                    and index.match(r["message"])[0] is None
                    and _within(prev["user"]["time"], r["time"], FOLLOWUP_WINDOW)):
                prev["followups"].append(r)
                prev["segments"].append([])
                continue
            turn = {"user": r, "item": index.match(r["message"]), "followups": [],
                    "segments": [[]]}
            turns.append(turn)
            open_turn[r["chat"]] = turn
        elif r["chat"] in open_turn:
            open_turn[r["chat"]]["segments"][-1].append(r)
        else:
            orphans += 1
    chats, ignored, near = [], 0, []
    for turn in turns:
        first = turn["user"]
        item, match = turn["item"]
        if item is None:
            ignored += 1
            miss = index.near_miss(first["message"])
            if miss:
                near.append({"item_id": miss, "conversation": first["chat"],
                             "time_raw": first["time_raw"],
                             "date": _iso_date(local_date(first["time"], tz_name))})
            continue
        segments = [[r for r in seg if r["message"].strip() and "tool" not in r["author"].lower()]
                    for seg in turn["segments"]]
        replies = [r for seg in segments for r in seg]
        real = [r for r in replies if not _is_interim(r["message"])]
        last_real = [r for r in segments[-1] if not _is_interim(r["message"])]
        flags = []
        if turn["followups"]:
            flags.append("asked_back")
            if any(not is_followup_text(f["message"], followup_text) for f in turn["followups"]):
                flags.append("followup_not_fixed_text")
            answer = last_real[-1] if last_real else (
                max(real, key=lambda r: len(r["message"].strip())) if real else None)
        else:
            answer = max(real, key=lambda r: len(r["message"].strip())) if real else None
        if len(last_real) > 1:
            flags.append("several_reply_rows")
        raw = answer["message"].strip() if answer else ""
        clean, refs, n_other = clean_copilot_text(raw)
        if n_other:
            flags.append("other_markers")
        first_real = [r for r in segments[0] if not _is_interim(r["message"])]
        chats.append({
            "item_id": item, "match": match, "prompt": first["message"],
            "response_text": clean, "response_raw": raw,
            "cite_refs": refs, "n_cite_refs": len(refs), "sources": [],
            "answer_links": extract_links(clean),
            "placeholders": [r["message"].strip() for r in replies if _is_interim(r["message"])],
            "followups": [f["message"].strip() for f in turn["followups"]],
            # The question the app asked ("" when it was a card with no text).
            "first_reply": ((clean_copilot_text(first_real[-1]["message"])[0] if first_real else "")
                            if turn["followups"] else None),
            "conversation": first["chat"], "time_raw": first["time_raw"],
            "time": first["time"].isoformat() if first["time"] else None,
            "answer_time_raw": answer["time_raw"] if answer else None,
            "date": _iso_date(local_date(first["time"], tz_name)),
            "_sort": _sort_value(first["time"]), "order": first["order"],
            "user_author": first["author"], "answer_author": answer["author"] if answer else None,
            "line": first["line"], "flags": flags, "also_sent_here": [],
        })
    return {"chats": chats, "n_rows": len(rows), "n_turns": len(turns),
            "n_conversations": len({r["chat"] for r in rows}), "ignored": ignored,
            "near_misses": near, "warnings": [], "authors": user_authors,
            "orphans": orphans, "day_first": day_first, "newest_first": newest_first}


def _iso_date(d):
    return d.isoformat() if d else None


def newest_copilot_csv(folder):
    """(file name, inner path, bytes) of the newest ``.csv`` in ``folder`` (loose or in a
    zip), by file time; None when there is none. Also returns how many were found."""
    found = [x for x in iter_export_files(folder, (".csv",)) if x[2] is not None]
    if not found:
        return None, 0
    found.sort(key=lambda x: (x[3] or datetime.min, x[0], x[1]))
    name, inner, data, _when = found[-1]
    return (name, inner, data), len(found)


# ---------------------------------------------------------------- one day's check


def _gemini_chats(records: list, prompts: dict, followup_text=None) -> dict:
    """Study chats from Gemini Docs. The first prompt names the item. Turns after it whose
    prompt is not a study prompt are follow-ups (the collector's replies to a question
    back): the chat is flagged ``asked_back`` (and ``followup_not_fixed_text`` when a
    reply is not the fixed text), and its answer and sources are those of the last
    follow-up's response. A later turn that IS a study prompt was asked inside this chat
    (``multi_turn``, ``also_sent_here``); turns from there on are not this item's."""
    index = PromptIndex(prompts)
    chats, ignored, near, unreadable, not_gemini = [], 0, [], [], 0
    for order, rec in enumerate(records):
        doc = rec.get("doc")
        if not doc:
            unreadable.append(rec.get("inner_path") or rec.get("file"))
            continue
        turns = doc.get("turns") or []
        if not turns:
            if doc.get("chat_url"):  # a Gemini Doc that lost its turns
                unreadable.append(rec.get("inner_path") or rec.get("file"))
            else:  # not a Gemini chat at all (a Copilot Markdown file, say)
                not_gemini += 1
            continue
        first = turns[0]
        item, match = index.match(first["prompt"])
        if item is None:
            ignored += 1
            miss = index.near_miss(first["prompt"])
            if miss:
                near.append({"item_id": miss, "file": rec.get("inner_path") or rec.get("file")})
            continue
        later_items = [index.match(t["prompt"])[0] for t in turns[1:]]
        followups = []
        for t, other in zip(turns[1:], later_items):
            if other is not None:
                break
            followups.append(t)
        flags = []
        if followups:
            flags.append("asked_back")
            if any(not is_followup_text(t["prompt"], followup_text) for t in followups):
                flags.append("followup_not_fixed_text")
        if any(later_items):
            flags.append("multi_turn")
        scored = followups[-1] if followups else first
        when = rec.get("file_time")
        chats.append({
            "item_id": item, "match": match, "prompt": first["prompt"],
            "response_text": scored["response_text"], "sources": scored["sources"],
            "answer_links": scored.get("answer_links", []),
            "followups": [t["prompt"] for t in followups],
            "first_reply": first["response_text"] if followups else None,
            "chat_url": doc.get("chat_url"), "chat_id": doc.get("chat_id"),
            "title": doc.get("title"), "n_turns": len(turns),
            "file": rec.get("file"), "inner_path": rec.get("inner_path"),
            "sha256": rec.get("sha256"), "kind": rec.get("kind"), "file_time": when,
            "time_raw": None, "time": None, "date": None,
            "_sort": datetime.fromisoformat(when).timestamp() if when else None,
            "order": order, "flags": flags, "also_sent_here": [x for x in later_items if x],
        })
    return {"chats": chats, "ignored": ignored, "near_misses": near, "warnings": [],
            "unreadable": unreadable, "not_gemini": not_gemini}


def _pick_newest(cands: list):
    """Newest by time when every candidate has one, else the last in file order."""
    if all(c.get("_sort") is not None for c in cands):
        ordered = sorted(cands, key=lambda c: (c["_sort"], c["order"]))
    else:
        ordered = sorted(cands, key=lambda c: c["order"])
    return ordered[-1], ordered[:-1]


def _assign_docs(chats: list, docs: list) -> dict:
    """Join Copilot Markdown files to CSV chats by answer text.

    Each readable file goes to the chat it is most similar to (:func:`text_similarity`),
    if at least :data:`DOC_MATCH_MIN`; a chat with several keeps the closest. Returns
    ``{by_chat: {id(chat): (record, score)}, other, extra_copies, unreadable}``."""
    shingles = [_shingles(c["response_text"]) for c in chats]
    by_chat, other, extra, unreadable = {}, [], 0, []
    for d in docs:
        doc = d.get("doc")
        if d.get("error") or not doc or not doc["response_text"].strip():
            unreadable.append(d.get("inner_path") or d.get("file"))
            continue
        ds = _shingles(doc["response_text"])
        best, best_score = None, 0.0
        for c, cs in zip(chats, shingles):
            score = _jaccard(ds, cs)
            if score > best_score:
                best, best_score = c, score
        if best is None or best_score < DOC_MATCH_MIN:
            other.append(d)
            continue
        cur = by_chat.get(id(best))
        if cur is not None:
            extra += 1
            if cur[1] >= best_score:
                continue
        by_chat[id(best)] = (d, round(best_score, 3))
    return {"by_chat": by_chat, "other": other, "extra_copies": extra, "unreadable": unreadable}


def check_day(platform: str, day: str, records, sheet: list, prompts: dict,
              day_date=None, tz_name=None, docs=None, followup_text=None) -> dict:
    """Check one block's export against the day's page.

    ``records``: for ``copilot`` the result of :func:`parse_copilot_csv` (or None when
    there is no file); for ``gemini`` the list from :func:`load_gemini_exports`.
    ``sheet``: the block's item ids in page order (row 1 first). ``day_date``: the
    collection date (``date`` or ``YYYY-MM-DD``, or a list of them when the day's rows
    ran over to another date); Copilot chats from other dates are
    left out when every study chat's time can be read. ``docs`` (Copilot): the list from
    :func:`load_copilot_docs`; each kept chat takes its sources from the Markdown file
    joined to it, and a usable answer without one is flagged ``no_source_file``.
    """
    # One date, or several when a day's Copilot rows ran over to another date (the
    # daily limit). Stored as "YYYY-MM-DD" or "YYYY-MM-DD, YYYY-MM-DD".
    if isinstance(day_date, (list, tuple, set)):
        dates = sorted(d.isoformat() if isinstance(d, date) else str(d) for d in day_date)
    elif day_date:
        dates = [day_date.isoformat() if isinstance(day_date, date) else str(day_date)]
    else:
        dates = []
    day_date = ", ".join(dates) or None
    warnings, other_days = [], {}
    if platform == "copilot":
        parsed = records or {"chats": [], "ignored": 0, "near_misses": [], "warnings": []}
        chats = list(parsed["chats"])
        warnings += parsed.get("warnings", [])
        unreadable = []
        if day_date and chats:
            if any(c["date"] is None for c in chats):
                warnings.append("some chat times could not be read, so chats were not "
                                "filtered by date")
            else:
                keep = []
                for c in chats:
                    if c["date"] in dates:
                        keep.append(c)
                    else:
                        other_days[c["date"]] = other_days.get(c["date"], 0) + 1
                chats = keep
        near = [n for n in parsed.get("near_misses", [])
                if not dates or n.get("date") in [None, *dates]]
        ignored = parsed.get("ignored", 0)
    elif platform == "gemini":
        g = _gemini_chats(records or [], prompts, followup_text)
        chats, ignored, near, unreadable = g["chats"], g["ignored"], g["near_misses"], g["unreadable"]
    else:
        raise ValueError(f"platform must be copilot or gemini, not {platform!r}")

    joined = None
    if platform == "copilot":
        joined = _assign_docs(chats, docs or [])
        unreadable = joined["unreadable"]
    row_of = {item: n for n, item in enumerate(sheet, start=1)}
    by_item = {}
    for c in chats:
        by_item.setdefault(c["item_id"], []).append(c)
    rows, kept_ids = [], set()
    for n, item in enumerate(sheet, start=1):
        cands = by_item.get(item, [])
        row = {"row": n, "item_id": item, "found": bool(cands), "match": None, "flags": [],
               "duplicates": [], "chat": None, "doc": None}
        if cands:
            kept, others = _pick_newest(cands)
            kept_ids.add(id(kept))
            text = kept["response_text"]
            flags = list(kept["flags"])
            if "asked_back" in flags and (not text.strip() or is_clarifying(text)):
                # Still a question (or an empty question card) after the follow-up: the
                # protocol stops there, with no redo.
                flags.append("still_asking")
            elif is_error_answer(text):
                flags.append("error_answer")
            elif is_clarifying(text):
                flags.append("clarifying")  # short by nature; not also flagged "short"
            elif len(text.strip()) < SHORT_ANSWER_CHARS:
                flags.append("short")
            if kept["match"] == "normalized":
                flags.append("normalized")
            chat = _public(kept)
            if joined is not None:
                got = joined["by_chat"].get(id(kept))
                if got:
                    d, score = got
                    chat["sources"] = d["doc"]["sources"]
                    chat["doc_answer_links"] = d["doc"]["answer_links"]
                    row["doc"] = {"file": d["file"], "inner_path": d["inner_path"],
                                  "name": d["name"], "kind": d["kind"], "sha256": d["sha256"],
                                  "score": score, "n_sources": len(d["doc"]["sources"])}
                elif "error_answer" not in flags and "still_asking" not in flags:
                    flags.append("no_source_file")
            row.update(match=kept["match"], flags=flags, chat=chat,
                       duplicates=[_public(o) for o in others])
        rows.append(row)
    same_name = []
    if platform == "copilot":
        names = {}
        for r in rows:
            if r["found"] and r["chat"].get("conversation"):
                names.setdefault(r["chat"]["conversation"], []).append(r)
        for name, rs in names.items():
            if len(rs) > 1:
                rs = sorted(rs, key=lambda r: (r["chat"].get("time") or "", r["row"]))
                same_name.append({"name": name, "rows": [(r["row"], r["item_id"]) for r in rs]})
    sent_inside = []
    for c in chats:
        for other in c.get("also_sent_here", []):
            if other in row_of:
                sent_inside.append({"row": row_of[other], "item_id": other,
                                    "inside_row": row_of.get(c["item_id"]),
                                    "inside_item": c["item_id"]})
    missing = [r for r in rows if not r["found"]]
    errors = [r for r in rows if "error_answer" in r["flags"]]
    no_doc = [r for r in rows if "no_source_file" in r["flags"]]
    extra = sorted(i for i in by_item if i not in row_of)
    report = {
        "platform": platform, "day": day, "day_date": day_date,
        "n_expected": len(sheet), "n_found": len(sheet) - len(missing),
        "complete": not missing and not errors and not no_doc,
        "rows": rows, "extra": extra,
        "extra_count": sum(len(by_item[i]) for i in extra),
        "ignored": ignored, "near_misses": near, "unreadable": unreadable,
        "other_days": other_days, "sent_inside": sent_inside, "warnings": warnings,
    }
    if platform == "copilot":
        report["docs"] = {"found": len(docs or []),
                          "joined": sum(1 for r in rows if r["doc"]),
                          "other": len(joined["other"]) + sum(
                              1 for k in joined["by_chat"] if k not in kept_ids),
                          "extra_copies": joined["extra_copies"]}
        report["same_name"] = same_name
    else:
        report["not_gemini"] = g.get("not_gemini", 0)
    return report


def _public(chat: dict) -> dict:
    return {k: v for k, v in chat.items() if not k.startswith("_")}


# ---------------------------------------------------------------- folder -> report


def check_folder(platform: str, day: str, folder, prompts: dict, sheet: list,
                 day_date=None, tz_name=None, followup_text=None) -> dict:
    """Read ``folder`` (one day's exports, files picked by extension and content) and
    check it. Copilot: the newest ``.csv`` plus every Copilot ``.md`` / ``.docx``.
    Gemini: every Gemini ``.docx`` / ``.md``. Either may sit in zips."""
    files = {"used": [], "found": 0}
    if platform == "copilot":
        docs = load_copilot_docs(folder)
        newest, n = newest_copilot_csv(folder)
        files["found"] = n
        files["docs"] = len(docs)
        parsed = None
        if newest:
            name, inner, data = newest
            files["used"] = [inner or name]
            files["sha256"] = hashlib.sha256(data).hexdigest()
            try:
                parsed = parse_copilot_csv(data, prompts, tz_name, followup_text)
            except ValueError as e:
                report = check_day(platform, day, None, sheet, prompts, day_date, tz_name, docs,
                                   followup_text)
                report["files"] = files
                report["file_error"] = str(e)
                report["complete"] = False
                return report
        report = check_day(platform, day, parsed, sheet, prompts, day_date, tz_name, docs,
                           followup_text)
        if parsed:
            report["n_rows"] = parsed["n_rows"]
    else:
        records = load_gemini_exports(folder)
        gemini = [r for r in records if r["doc"] is None or _is_gemini_doc(r["doc"])]
        files["found"] = len(gemini)
        files["used"] = sorted({r["file"] for r in gemini})
        report = check_day(platform, day, gemini, sheet, prompts, day_date, tz_name,
                           followup_text=followup_text)
        report["not_gemini"] = len(records) - len(gemini)
        # A Doc from "Export to Docs" under the answer holds no "User prompt:" turn.
        report["no_prompt_docs"] = sum(
            1 for r in records if r["kind"] == "docx" and r["doc"] is not None
            and not r["doc"].get("turns"))
    report["files"] = files
    report["folder"] = str(folder)
    if files["found"] == 0:
        report["complete"] = False
    return report


# ---------------------------------------------------------------- plain-English report

_APP = {"copilot": "Copilot", "gemini": "Gemini"}
_REDO = {
    "copilot": ("Redo {it} in a new chat (export the answer to Word and download it as "
                "Markdown, as usual), then download a new Copilot activity file."),
    "gemini": ("Redo {it} in a new chat and export it with the export button at the top "
               "right of the chat window, then download the Docs folder again."),
}


def _rows(rs: list) -> str:
    parts = [f"{r['row']} ({r['item_id']})" for r in rs]
    return ("row " if len(parts) == 1 else "rows ") + ", ".join(parts)


def _v(rs: list, one: str, many: str) -> str:
    """The verb that agrees with a list of rows."""
    return one if len(rs) == 1 else many


def _chats(n: int) -> str:
    return f"{n} chat" if n == 1 else f"{n} chats"


def _copilot_doc_lines(report: dict, folder: str) -> list:
    """Copilot's Markdown files: how many are joined, which rows lack one, and rows that
    share a chat name."""
    docs = report.get("docs") or {}
    rows = report["rows"]
    usable = [r for r in rows if r["found"] and "error_answer" not in r["flags"]
              and "still_asking" not in r["flags"]]
    lacking = [r for r in rows if "no_source_file" in r["flags"]]
    out = []
    if usable:
        out.append(f"Markdown files: {len(usable) - len(lacking)} of {len(usable)} answers "
                   "have theirs.")
    if lacking and not docs.get("found"):
        out.append(f"No Copilot Markdown files found in {folder}. Move this block's .md files "
                   "from Downloads into that folder, then run the check again.")
    elif lacking:
        named = ", ".join(f"{r['row']} ({r['item_id']}, chat \u201c{r['chat'].get('conversation') or '?'}\u201d)"
                          for r in lacking)
        out.append(f"No Markdown file for {'row' if len(lacking) == 1 else 'rows'} {named}. "
                   f"{'For each: in' if len(lacking) > 1 else 'In'} Copilot, open the chat with "
                   "that name, export the answer to Word, then in Word choose File > Export > "
                   f"Download as Markdown, and move the file into {folder}.")
    other = docs.get("other", 0)
    if other:
        out.append(f"Left out: {other} Markdown {'file that matches' if other == 1 else 'files that match'} "
                   "no chat on this page (for example a practice chat).")
    for g in report.get("same_name", []):
        rs = g["rows"]
        listed = ", ".join(f"{n} ({i})" for n, i in rs[:-1]) + f" and {rs[-1][0]} ({rs[-1][1]})"
        out.append(f"Rows {listed} have the same chat name in Copilot's file "
                   f"(\u201c{g['name']}\u201d). That is usually just Copilot naming similar "
                   "chats alike. If one was asked inside another's chat instead of a new chat, "
                   "redo the later one.")
    return out


def _no_prompt_lines(report: dict) -> list:
    """Gemini Word files with no prompt in them (exported from under the answer)."""
    k = report.get("no_prompt_docs") or 0
    if not k:
        return []
    return [f"{k} Word {'file has' if k == 1 else 'files have'} no prompt in "
            f"{'it' if k == 1 else 'them'}. That happens with \u201cExport to Docs\u201d under "
            "the answer. Export each chat again with the export button at the top right of "
            "the chat window, which keeps the whole chat."]


def format_report(report: dict) -> str:
    """The check in plain English for the collector, by row number on their page."""
    app, day = _APP[report["platform"]], report["day"]
    lines = []
    files = report.get("files") or {}
    folder = report.get("folder") or f"exports/{day}/"
    if report.get("file_error"):
        lines.append(f"{app}, {day}: the newest .csv file could not be read as Copilot's "
                     f"activity file ({report['file_error']}).")
        lines.append('Download it again with "Export all Copilot Chat activity history" (not '
                     "the other export link), save it unchanged, and run the check again.")
        return "\n".join(lines)
    if files and files.get("found", 0) == 0:
        what = "activity file (.csv)" if report["platform"] == "copilot" else "Docs (.zip, .docx or .md)"
        lines.append(f"{app}, {day}: no {app} {what} found in {folder}.")
        lines += _no_prompt_lines(report)
        lines.append("Save the export there, unchanged, and run the check again.")
        return "\n".join(lines)
    lines.append(f"{app}, {day}: {report['n_found']} of {report['n_expected']} chats found.")
    if report["platform"] == "copilot" and files.get("used"):
        extra = f" (newest of {files['found']})" if files.get("found", 0) > 1 else ""
        lines.append(f"Checked: {files['used'][0]}{extra}"
                     + (f", chats from {report['day_date'].replace(', ', ' and ')}."
                        if report.get("day_date") else "."))
    rows = report["rows"]
    if report["platform"] == "copilot":
        lines += _copilot_doc_lines(report, folder)
    missing = [r for r in rows if not r["found"]]
    redo = _REDO[report["platform"]]
    if missing:
        lines.append(f"Missing: {_rows(missing)}. " + redo.format(it="it" if len(missing) == 1 else "each"))
        near = {n["item_id"] for n in report.get("near_misses", [])}
        close = [r for r in missing if r["item_id"] in near]
        if close:
            lines.append(f"  For {_rows(close)} a chat was found whose prompt is slightly "
                         "different from the page (a character changed or lost). It does not "
                         "count. Use the Copy prompt button and paste without changing anything.")
    for s in report.get("sent_inside", []):
        lines.append(f"Row {s['row']} ({s['item_id']}) was asked inside the chat of row "
                     f"{s['inside_row']} ({s['inside_item']}), not in a new chat, so it does "
                     f"not count. Redo row {s['row']} in a new chat.")
    errors = [r for r in rows if "error_answer" in r["flags"]]
    if errors:
        extra = (" Delete the broken chat in Copilot first." if report["platform"] == "copilot"
                 else " Do not export the broken chat.")
        lines.append(f"Error answer: {_rows(errors)} {_v(errors, 'shows', 'show')} an error "
                     "message or nothing instead of an answer." + extra + " "
                     + redo.format(it="it" if len(errors) == 1 else "each"))
        if report["platform"] == "copilot":
            lines.append("  But if Copilot asked you a question there (with buttons to pick "
                         "from) and is waiting, do not redo it: paste the follow-up text from "
                         "the page in that chat, export the final answer, and download a new "
                         "activity file.")
    short = [r for r in rows if "short" in r["flags"]]
    if short:
        lines.append(f"Short answer: {_rows(short)} {_v(short, 'is', 'are')} under "
                     f"{SHORT_ANSWER_CHARS} characters. Look at it in the app. If it is an error, "
                     "a limit or a sign-in message, redo it; if it is a real answer, it is fine.")
    dups = [r for r in rows if r["duplicates"]]
    if dups:
        lines.append(f"More than one chat for {_rows(dups)}. The newest one is kept and the "
                     "others are left out. Nothing to do, unless the newest one is the "
                     "broken one; then tell your session.")
    multi = [r for r in rows if "multi_turn" in r["flags"]]
    if multi:
        lines.append(f"Another study prompt was sent inside the chat of {_rows(multi)}. Only "
                     "this row's own prompt and answer count.")
    asked = [r for r in rows if "asked_back" in r["flags"] and "still_asking" not in r["flags"]]
    if asked:
        lines.append(f"Asked back and answered: {_rows(asked)}. The app asked a question, you "
                     "replied, and its final answer is used. This is not an error. Nothing "
                     "to do.")
    still = [r for r in rows if "still_asking" in r["flags"]]
    if still:
        lines.append(f"Still asking: {_rows(still)} asked a question again after your "
                     "follow-up. If you pasted the follow-up text twice, that is fine: leave "
                     "it, and note \u201casked a question\u201d on the page. If only once, paste "
                     "it once more in that chat and export the final answer.")
    loose = [r for r in rows if "followup_not_fixed_text" in r["flags"]]
    if loose:
        lines.append(f"Different follow-up: on {_rows(loose)} your reply to the question was "
                     "not the follow-up text from the page. Nothing to redo. Next time, use "
                     "the Copy follow-up button on the page.")
    clar = [r for r in rows if "clarifying" in r["flags"]]
    if clar:
        lines.append(f"Question back: {_rows(clar)} asked you a question instead of "
                     "answering, and no follow-up was sent. Open that chat, paste the "
                     "follow-up text from the page, wait for the answer, and export it again. "
                     "If it is a real answer that just ends with a question, it is fine.")
    several = [r for r in rows if "several_reply_rows" in r["flags"]]
    if several:
        lines.append(f"Note for Jim: Copilot's file has more than one reply after the last "
                     f"message for {_rows(several)}; the "
                     f"{'last' if all('asked_back' in r['flags'] for r in several) else 'longest'} "
                     "is used.")
    marked = [r for r in rows if "other_markers" in r["flags"]]
    if marked:
        lines.append(f"Note for Jim: the answer of {_rows(marked)} holds Copilot markup other "
                     "than citations.")
    norm = [r for r in rows if r["match"] == "normalized"]
    if norm:
        lines.append(f"Small differences only: {_rows(norm)} {_v(norm, 'matches its', 'match their')} "
                     "prompt once spaces and quote marks are evened out. Nothing to do.")
    if report.get("extra"):
        n = report.get("extra_count", len(report["extra"]))
        lines.append(f"Not on this page: {_chats(n)} for prompts from another day's page "
                     f"({', '.join(report['extra'])}). {'It is' if n == 1 else 'They are'} left "
                     "out of this check.")
    if report.get("other_days"):
        by = ", ".join(f"{d}: {n}" for d, n in sorted(report["other_days"].items()))
        n = sum(report["other_days"].values())
        lines.append(f"Skipped: {n} study {'chat' if n == 1 else 'chats'} from other dates ({by}).")
        if report["n_found"] == 0:
            lines.append("If this block was done on another date, run the check again with "
                         "--date YYYY-MM-DD.")
    if report.get("ignored"):
        lines.append(f"Ignored: {_chats(report['ignored'])} that {_v([0] * report['ignored'], 'is not a study prompt', 'are not study prompts')} "
                     "(for example practice chats).")
    if report["n_found"] < report["n_expected"]:
        lines += _no_prompt_lines(report)
    if report.get("unreadable"):
        k = len(report["unreadable"])
        lines.append(f"Could not read {k} {'file' if k == 1 else 'files'}: "
                     f"{', '.join(report['unreadable'])}. {'It is' if k == 1 else 'They are'} left out.")
    for w in report.get("warnings", []):
        lines.append(f"Warning: {w}.")
    if report["complete"]:
        n = report["n_expected"]
        lines.append(f"{'The chat is' if n == 1 else f'All {n} chats are'} there. Nothing to redo.")
    else:
        lines.append("Not complete yet. Fix the rows above, then run the check again.")
    return "\n".join(lines)


def format_row(report: dict, row: int) -> str:
    """Everything parsed for one row of the page (``--show``), to compare with the app."""
    rows = report["rows"]
    if row < 1 or row > len(rows):
        return f"There is no row {row} on the {report['day']} page (rows 1 to {len(rows)})."
    r = rows[row - 1]
    app = _APP[report["platform"]]
    if not r["found"]:
        return f"{app}, {report['day']}, row {row} ({r['item_id']}): not found in the export."
    c = r["chat"]
    out = [f"{app}, {report['day']}, row {row} ({r['item_id']})",
           f"Prompt as found ({r['match']} match): {c['prompt']}"]
    if report["platform"] == "copilot":
        out.append(f"Chat name: {c.get('conversation')}")
        out.append(f"Time: {c.get('time_raw') or '(none)'}")
        out.append(f"Citations marked in the activity file: {c.get('n_cite_refs', 0)}")
        d = r.get("doc")
        out.append("Markdown file: " + (f"{d['inner_path'] or d['file']} (text match {d['score']:.2f})"
                                        if d else "(none joined to this chat)"))
    else:
        out.append(f"Chat: {c.get('chat_url') or '(no chat link found)'}")
        out.append(f"File: {c.get('inner_path') or c.get('file')}")
    if c.get("followups"):
        out.append(f"Follow-ups sent ({len(c['followups'])}): "
                   + " | ".join(c["followups"]))
    if r["flags"]:
        out.append(f"Flags: {', '.join(r['flags'])}")
    if r["duplicates"]:
        out.append(f"Other chats for this row (left out): {len(r['duplicates'])}")
    text = c.get("response_text") or ""
    out.append(f"Answer ({len(text)} characters):")
    out.append(text or "(empty)")
    sources = c.get("sources") or []
    out.append(f"Sources ({len(sources)}):")
    for n, s in enumerate(sources, start=1):
        out.append(f"  {n}. {s.get('title') or '(no title)'} {s.get('url') or '(no link)'}")
    return "\n".join(out)
