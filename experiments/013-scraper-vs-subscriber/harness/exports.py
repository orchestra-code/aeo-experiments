"""Read and check the collector's exports for experiment 013 (arms ``cp_paid``, ``gm_paid``).

STDLIB ONLY. This file is copied into the collector's kit (``tools/exports.py``) and runs
with a plain ``python3`` (3.8 or newer) on the collector's computer, with no packages
installed. Keep it that way: no pandas, no ``aeo_research``, nothing outside the standard
library. ``tests/test_exp013_exports.py`` checks the imports.

What it reads (spec, A0 "Exports"):

- **Gemini**: one Google Doc per chat (Share & export > Export to Docs), downloaded from
  Drive as a folder zip of ``.docx`` files, as loose ``.docx`` files, or as Markdown
  (``.md``, e.g. through the Drive API). Each Doc holds a title, the chat's URL, then
  ``User prompt: ...``, ``Response: ...``, the answer, and an optional ``Sources`` list.
- **Copilot**: one CSV of every chat on the account, header
  ``Conversation,Time,Author,Message``. We have seen the header but not a filled file,
  so the parser is tolerant (see :func:`parse_copilot_csv`).

What it checks (spec, wave procedure 4 and Audit A): each row of the day's page has
exactly one chat whose user message equals its prompt (exactly, or after whitespace,
quote-mark and Markdown-escape normalization); no error answers; duplicates, short
answers, questions back and multi-prompt chats are reported. :func:`format_report`
writes the result in plain English for the collector, by row number on their page.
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


def parse_gemini_md(text: str) -> dict:
    """The same Gemini Doc exported as Markdown. Same return shape as
    :func:`parse_gemini_docx`; escapes undone, emphasis markers removed."""
    blocks = []
    for raw in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        while _MD_QUOTE.match(line):
            line = _MD_QUOTE.sub("", line, count=1)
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
    return _turns_from_blocks(blocks)


# ---------------------------------------------------------------- reading a folder

_SKIP_PARTS = ("__MACOSX",)


def _skip_name(name: str) -> bool:
    parts = re.split(r"[\\/]", name)
    base = parts[-1]
    return (not base or base.startswith(".") or base.startswith("~$")
            or any(p in _SKIP_PARTS for p in parts))


def iter_export_files(folder, exts):
    """Yield ``(file name, inner path, bytes, file time)`` for files with one of ``exts``
    (lower-case, with the dot) in ``folder`` (any depth), including inside ``.zip`` files.
    ``inner path`` is ``""`` for a loose file. ``file time`` is the zip entry's time or
    the file's modification time (local, naive)."""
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
                for info in z.infolist():
                    if info.is_dir() or _skip_name(info.filename):
                        continue
                    if os.path.splitext(info.filename)[1].lower() in exts:
                        try:
                            when = datetime(*info.date_time)
                        except ValueError:
                            when = None
                        yield name, info.filename, z.read(info), when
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
        if rec["doc"] is not None:
            fp = _doc_fingerprint(rec["doc"])
            if fp in seen_docs:
                continue
            seen_docs.add(fp)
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


def parse_time(raw: str):
    """A datetime from the export's Time text, or None. Aware when the text has a zone."""
    s = (raw or "").strip()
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

_COLUMNS = ("conversation", "time", "author", "message")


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


def parse_copilot_csv(data, prompts: dict, tz_name=None) -> dict:
    """The Copilot chat-history CSV, as study chats.

    ``prompts``: item_id -> exact prompt text. Rules (we have seen only the header, so
    nothing else is assumed):

    - Header names are matched case-insensitively; a UTF-8 BOM is dropped; quoted fields
      may span lines.
    - Rows are grouped by ``Conversation``, in file order within each. If every row of a
      conversation has a readable Time and they run newest first, that conversation is
      put in time order (and a warning says so).
    - A user turn is a row whose Message equals a study prompt (exactly or normalized);
      the Authors of those rows are the user's. A conversation whose first user row is
      not a study prompt is a non-study chat (a practice chat): ignored, but counted.
    - The answer is the first later row in the conversation by a different Author. That
      first reply is the one scored, even when it is a question back.
    - A second study prompt in the same conversation does not count for its own row
      (it was not a new chat); the chat is flagged.

    Returns ``{chats, n_rows, n_conversations, ignored, near_misses, warnings, authors}``.
    """
    text = _decode(data)
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration:
        return {"chats": [], "n_rows": 0, "n_conversations": 0, "ignored": 0,
                "near_misses": [], "warnings": ["the Copilot file is empty"], "authors": {}}
    names = [h.strip().lstrip("\ufeff").lower() for h in header]
    idx = {}
    for col in _COLUMNS:
        if col not in names:
            raise ValueError(f"not a Copilot export: no '{col.title()}' column (header {header})")
        idx[col] = names.index(col)
    msg_last = idx["message"] == len(names) - 1
    rows = []
    for n, row in enumerate(reader, start=2):
        if not any(c.strip() for c in row):
            continue
        if len(row) > len(names) and msg_last:  # unquoted commas in the message
            row = row[: idx["message"]] + [",".join(row[idx["message"]:])]
        row = row + [""] * (len(names) - len(row))
        raw_time = row[idx["time"]].strip()
        rows.append({"conversation": row[idx["conversation"]], "time_raw": raw_time,
                     "time": parse_time(raw_time), "author": row[idx["author"]].strip(),
                     "message": row[idx["message"]], "line": n, "order": len(rows)})
    index = PromptIndex(prompts)
    warnings = []
    convs = {}
    for r in rows:
        convs.setdefault(r["conversation"], []).append(r)
    reordered = 0
    for key, rs in convs.items():
        times = [r["time"] for r in rs]
        if len(rs) > 1 and all(t is not None for t in times):
            vals = [_sort_value(t) for t in times]
            if vals[0] > vals[-1]:
                convs[key] = list(reversed(rs))
                reordered += 1
    if reordered:
        warnings.append(f"{reordered} conversation(s) were listed newest first; read in time order")
    user_authors = {}
    for r in rows:
        if index.match(r["message"])[0] is not None:
            user_authors[r["author"]] = user_authors.get(r["author"], 0) + 1
    chats, ignored, near = [], 0, []
    for key, rs in convs.items():
        users = [r for r in rs if r["author"] in user_authors]
        if not users:
            ignored += 1
            continue
        first = users[0]
        item, match = index.match(first["message"])
        if item is None:
            ignored += 1
            miss = index.near_miss(first["message"])
            if miss:
                near.append({"item_id": miss, "conversation": key, "time_raw": first["time_raw"],
                             "date": _iso_date(local_date(first["time"], tz_name))})
            continue
        pos = rs.index(first)
        replies = []
        for r in rs[pos + 1:]:
            if r["author"] == first["author"]:
                if replies:
                    break
                continue
            replies.append(r)
        answer = replies[0] if replies else None
        later = []
        for r in users[1:]:
            other, _m = index.match(r["message"])
            if other is not None:
                later.append(other)
        flags = []
        if later:
            flags.append("multi_turn")
        if len(replies) > 1:
            flags.append("several_reply_rows")
        response = answer["message"].strip() if answer else ""
        chats.append({
            "item_id": item, "match": match, "prompt": first["message"],
            "response_text": response, "sources": extract_links(response),
            "conversation": key, "time_raw": first["time_raw"],
            "time": first["time"].isoformat() if first["time"] else None,
            "answer_time_raw": answer["time_raw"] if answer else None,
            "date": _iso_date(local_date(first["time"], tz_name)),
            "_sort": _sort_value(first["time"]), "order": first["order"],
            "user_author": first["author"], "answer_author": answer["author"] if answer else None,
            "line": first["line"], "flags": flags, "also_sent_here": later,
        })
    return {"chats": chats, "n_rows": len(rows), "n_conversations": len(convs),
            "ignored": ignored, "near_misses": near, "warnings": warnings,
            "authors": user_authors}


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


def _gemini_chats(records: list, prompts: dict) -> dict:
    index = PromptIndex(prompts)
    chats, ignored, near, unreadable = [], 0, [], []
    for order, rec in enumerate(records):
        doc = rec.get("doc")
        if not doc:
            unreadable.append(rec.get("inner_path") or rec.get("file"))
            continue
        turns = doc.get("turns") or []
        if not turns:
            unreadable.append(rec.get("inner_path") or rec.get("file"))
            continue
        first = turns[0]
        item, match = index.match(first["prompt"])
        if item is None:
            ignored += 1
            miss = index.near_miss(first["prompt"])
            if miss:
                near.append({"item_id": miss, "file": rec.get("inner_path") or rec.get("file")})
            continue
        later = [index.match(t["prompt"])[0] for t in turns[1:]]
        flags = ["multi_turn"] if len(turns) > 1 else []
        when = rec.get("file_time")
        chats.append({
            "item_id": item, "match": match, "prompt": first["prompt"],
            "response_text": first["response_text"], "sources": first["sources"],
            "answer_links": first.get("answer_links", []),
            "chat_url": doc.get("chat_url"), "chat_id": doc.get("chat_id"),
            "title": doc.get("title"), "n_turns": len(turns),
            "file": rec.get("file"), "inner_path": rec.get("inner_path"),
            "sha256": rec.get("sha256"), "kind": rec.get("kind"), "file_time": when,
            "time_raw": None, "time": None, "date": None,
            "_sort": datetime.fromisoformat(when).timestamp() if when else None,
            "order": order, "flags": flags, "also_sent_here": [x for x in later if x],
        })
    return {"chats": chats, "ignored": ignored, "near_misses": near, "warnings": [],
            "unreadable": unreadable}


def _pick_newest(cands: list):
    """Newest by time when every candidate has one, else the last in file order."""
    if all(c.get("_sort") is not None for c in cands):
        ordered = sorted(cands, key=lambda c: (c["_sort"], c["order"]))
    else:
        ordered = sorted(cands, key=lambda c: c["order"])
    return ordered[-1], ordered[:-1]


def check_day(platform: str, day: str, records, sheet: list, prompts: dict,
              day_date=None, tz_name=None) -> dict:
    """Check one block's export against the day's page.

    ``records``: for ``copilot`` the result of :func:`parse_copilot_csv` (or None when
    there is no file); for ``gemini`` the list from :func:`load_gemini_exports`.
    ``sheet``: the block's item ids in page order (row 1 first). ``day_date``: the
    collection date (``date`` or ``YYYY-MM-DD``); Copilot chats from other dates are
    left out when every study chat's time can be read.
    """
    if isinstance(day_date, date):
        day_date = day_date.isoformat()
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
                    if c["date"] == day_date:
                        keep.append(c)
                    else:
                        other_days[c["date"]] = other_days.get(c["date"], 0) + 1
                chats = keep
        near = [n for n in parsed.get("near_misses", [])
                if not day_date or n.get("date") in (None, day_date)]
        ignored = parsed.get("ignored", 0)
    elif platform == "gemini":
        g = _gemini_chats(records or [], prompts)
        chats, ignored, near, unreadable = g["chats"], g["ignored"], g["near_misses"], g["unreadable"]
    else:
        raise ValueError(f"platform must be copilot or gemini, not {platform!r}")

    row_of = {item: n for n, item in enumerate(sheet, start=1)}
    by_item = {}
    for c in chats:
        by_item.setdefault(c["item_id"], []).append(c)
    rows = []
    for n, item in enumerate(sheet, start=1):
        cands = by_item.get(item, [])
        row = {"row": n, "item_id": item, "found": bool(cands), "match": None, "flags": [],
               "duplicates": [], "chat": None}
        if cands:
            kept, others = _pick_newest(cands)
            text = kept["response_text"]
            flags = list(kept["flags"])
            if is_error_answer(text):
                flags.append("error_answer")
            elif is_clarifying(text):
                flags.append("clarifying")  # short by nature; not also flagged "short"
            elif len(text.strip()) < SHORT_ANSWER_CHARS:
                flags.append("short")
            if kept["match"] == "normalized":
                flags.append("normalized")
            row.update(match=kept["match"], flags=flags, chat=_public(kept),
                       duplicates=[_public(o) for o in others])
        rows.append(row)
    sent_inside = []
    for c in chats:
        for other in c.get("also_sent_here", []):
            if other in row_of:
                sent_inside.append({"row": row_of[other], "item_id": other,
                                    "inside_row": row_of.get(c["item_id"]),
                                    "inside_item": c["item_id"]})
    missing = [r for r in rows if not r["found"]]
    errors = [r for r in rows if "error_answer" in r["flags"]]
    extra = sorted(i for i in by_item if i not in row_of)
    return {
        "platform": platform, "day": day, "day_date": day_date,
        "n_expected": len(sheet), "n_found": len(sheet) - len(missing),
        "complete": not missing and not errors,
        "rows": rows, "extra": extra,
        "extra_count": sum(len(by_item[i]) for i in extra),
        "ignored": ignored, "near_misses": near, "unreadable": unreadable,
        "other_days": other_days, "sent_inside": sent_inside, "warnings": warnings,
    }


def _public(chat: dict) -> dict:
    return {k: v for k, v in chat.items() if not k.startswith("_")}


# ---------------------------------------------------------------- folder -> report


def check_folder(platform: str, day: str, folder, prompts: dict, sheet: list,
                 day_date=None, tz_name=None) -> dict:
    """Read ``folder`` (one day's exports, files picked by extension) and check it."""
    files = {"used": [], "found": 0}
    if platform == "copilot":
        newest, n = newest_copilot_csv(folder)
        files["found"] = n
        parsed = None
        if newest:
            name, inner, data = newest
            files["used"] = [inner or name]
            files["sha256"] = hashlib.sha256(data).hexdigest()
            try:
                parsed = parse_copilot_csv(data, prompts, tz_name)
            except ValueError as e:
                report = check_day(platform, day, None, sheet, prompts, day_date, tz_name)
                report["files"] = files
                report["file_error"] = str(e)
                report["complete"] = False
                return report
        report = check_day(platform, day, parsed, sheet, prompts, day_date, tz_name)
        if parsed:
            report["n_rows"] = parsed["n_rows"]
    else:
        records = load_gemini_exports(folder)
        files["found"] = len(records)
        files["used"] = sorted({r["file"] for r in records})
        report = check_day(platform, day, records, sheet, prompts, day_date, tz_name)
    report["files"] = files
    report["folder"] = str(folder)
    if files["found"] == 0:
        report["complete"] = False
    return report


# ---------------------------------------------------------------- plain-English report

_APP = {"copilot": "Copilot", "gemini": "Gemini"}
_REDO = {
    "copilot": "Redo {it} in a new chat, then take a new export.",
    "gemini": "Redo {it} in a new chat and export it to Docs, then download the Docs folder again.",
}


def _rows(rs: list) -> str:
    parts = [f"{r['row']} ({r['item_id']})" for r in rs]
    return ("row " if len(parts) == 1 else "rows ") + ", ".join(parts)


def _v(rs: list, one: str, many: str) -> str:
    """The verb that agrees with a list of rows."""
    return one if len(rs) == 1 else many


def _chats(n: int) -> str:
    return f"{n} chat" if n == 1 else f"{n} chats"


def format_report(report: dict) -> str:
    """The check in plain English for the collector, by row number on their page."""
    app, day = _APP[report["platform"]], report["day"]
    lines = []
    files = report.get("files") or {}
    folder = report.get("folder") or f"exports/{day}/"
    if report.get("file_error"):
        lines.append(f"{app}, {day}: the newest .csv file could not be read as a Copilot "
                     f"export ({report['file_error']}).")
        lines.append("Check that it is the chat history export, unchanged, and run the check again.")
        return "\n".join(lines)
    if files and files.get("found", 0) == 0:
        what = "export (.csv)" if report["platform"] == "copilot" else "Docs (.zip, .docx or .md)"
        lines.append(f"{app}, {day}: no {app} {what} found in {folder}.")
        lines.append("Save the export there, unchanged, and run the check again.")
        return "\n".join(lines)
    lines.append(f"{app}, {day}: {report['n_found']} of {report['n_expected']} chats found.")
    if report["platform"] == "copilot" and files.get("used"):
        extra = f" (newest of {files['found']})" if files.get("found", 0) > 1 else ""
        lines.append(f"Checked: {files['used'][0]}{extra}"
                     + (f", chats from {report['day_date']}." if report.get("day_date") else "."))
    rows = report["rows"]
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
        lines.append(f"More than one prompt in the chat of {_rows(multi)}. Only its first "
                     "prompt and first answer count.")
    clar = [r for r in rows if "clarifying" in r["flags"]]
    if clar:
        lines.append(f"Question back: {_rows(clar)} asked you a question instead of answering. "
                     "That is fine: leave it unanswered and note it on the page.")
    several = [r for r in rows if "several_reply_rows" in r["flags"]]
    if several:
        lines.append(f"Note for Jim: the answer of {_rows(several)} is split over several rows "
                     "in the export; the first one is used.")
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
        out.append(f"Conversation: {c.get('conversation')}")
        out.append(f"Time: {c.get('time_raw') or '(none)'}")
    else:
        out.append(f"Chat: {c.get('chat_url') or '(no chat link found)'}")
        out.append(f"File: {c.get('inner_path') or c.get('file')}")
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
