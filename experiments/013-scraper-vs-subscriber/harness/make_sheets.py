"""Write the collector's sheets for experiment 013: one checklist page per collection day.

For each day (``pilot-a``, ``pilot-b``, ``w1``, ``w2``, ``w3``) this writes, under
``data/raw/ui_sheets/`` in the main checkout:

- ``<day>.html``: the page the collector works from. Both hand blocks in the day's block
  order, a Copy button per prompt (copies the exact prompt text), a done box and a notes
  field per row. Ticks and notes stay in that browser only (localStorage); "Copy notes"
  puts them on the clipboard to paste into the guiding session.
- ``<day>_<platform>.csv``: the same rows, the record the session keeps.
- ``<day>_log.md``: the day's log template, which the guiding session fills in.

Existing CSV and log files are never overwritten (they may hold notes). The HTML holds no
state and is rewritten every run.

Usage (repo root):
    uv run python experiments/013-scraper-vs-subscriber/harness/make_sheets.py --day all
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp013  # noqa: E402

SURFACE = {
    "copilot": {
        "title": "Microsoft 365 Copilot",
        "url": "https://copilot.cloud.microsoft/",
        "label_note": "Write down the mode label Copilot shows (and any Work / Web switch position).",
        "after": "Wait for the answer to finish. Then tick done. (The Copilot export happens once, after the block.)",
    },
    "gemini": {
        "title": "Gemini (Google Workspace)",
        "url": "https://gemini.google.com/app",
        "label_note": "Write down the model label in the picker. Expected: 4 Hydrogen, Thinking off.",
        "after": "Wait for the answer to finish. Share & export > Export to Docs. Wait for the confirmation. Then tick done.",
    },
}


def check_prompts() -> dict[str, dict]:
    digest = hashlib.sha256(exp013.PROMPTS.read_bytes()).hexdigest()
    if digest != exp013.PROMPTS_SHA256:
        raise SystemExit(f"prompt file changed: sha256 {digest}, expected {exp013.PROMPTS_SHA256}")
    return {p["item_id"]: p for p in exp013.load_prompts()}


def rows_for(day: str, platform: str, prompts: dict[str, dict]) -> list[dict]:
    arm = exp013.HAND_ARM[platform]
    return [
        {"order": i, "item_id": item, "arm": arm, "text": prompts[item]["text"], "done": "", "notes": ""}
        for i, item in enumerate(exp013.sheet_order(day, platform), start=1)
    ]


def write_csv(path: Path, rows: list[dict]) -> bool:
    if path.exists():
        return False
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return True


LOG_TEMPLATE = """# Experiment 013, {day}: collection log

Filled in by the guiding session from what the collector reports. Times are local, with
the time zone written once.

- Date:
- Collector:
- City (network location, no VPN):
- Browser profile:

## Before the first block

- Copilot settings (Customize Copilot / Saved memories / Chat history / One shared
  experience / Web search):
- Gemini settings (apps and extensions, saved info, anything new):
- Anything that changed by itself since the last day:

{blocks}
## Exports and ingest

- Copilot export taken at:            file:
- Gemini Docs fetched at:             count:
- Ingest result:

## Issues and redos

| Block | Order | Item | What happened | Redone? |
|---|---|---|---|---|
"""

BLOCK_TEMPLATE = """## Block {n}: {title}

- Start:            End:
- Label shown at start:            Changed during the block?
- Automated arms started at:
- Clarifying questions, errors, odd answers:

"""


def write_log(path: Path, day: str) -> bool:
    if path.exists():
        return False
    blocks = "".join(
        BLOCK_TEMPLATE.format(n=n, title=SURFACE[p]["title"])
        for n, p in enumerate(exp013.BLOCK_ORDER[day], start=1)
    )
    path.write_text(LOG_TEMPLATE.format(day=day, blocks=blocks))
    return True


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>e013 {day}</title>
<style>
:root {{ --bg:#fff; --fg:#1b1d21; --muted:#5d6470; --line:#d9dce1; --card:#f6f7f9; --accent:#1f5fbf; --ok:#1d7a46; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#14161a; --fg:#e7e9ec; --muted:#a2a8b3; --line:#2c3038; --card:#1c1f24; --accent:#7aa7ff; --ok:#5cc98b; color-scheme: dark; }} }}
body {{ background:var(--bg); color:var(--fg); font:15px/1.45 -apple-system, system-ui, sans-serif; margin:0; padding:24px 16px 80px; }}
main {{ max-width:860px; margin:0 auto; }}
h1 {{ font-size:22px; margin:0 0 4px; }}
h2 {{ font-size:18px; margin:32px 0 6px; }}
.muted {{ color:var(--muted); }}
.steps {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:10px 14px; margin:10px 0 14px; }}
.steps ol {{ margin:4px 0; padding-left:20px; }}
.row {{ border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin:8px 0; }}
.row.done {{ opacity:.55; }}
.head {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
.num {{ font-weight:600; min-width:2.2em; }}
.item {{ color:var(--muted); font-family:ui-monospace, Menlo, monospace; font-size:13px; }}
.text {{ margin:8px 0; white-space:pre-wrap; }}
button {{ font:inherit; padding:5px 12px; border-radius:6px; border:1px solid var(--accent); background:transparent; color:var(--accent); cursor:pointer; }}
button.copied {{ border-color:var(--ok); color:var(--ok); }}
label.tick {{ display:flex; gap:6px; align-items:center; margin-left:auto; }}
input[type=text] {{ width:100%; box-sizing:border-box; font:inherit; padding:5px 8px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--fg); }}
.progress {{ font-weight:600; }}
</style>
</head>
<body>
<main>
<h1>Experiment 013 &middot; {day}</h1>
<p class="muted">{n_blocks} blocks, {n_rows} chats. Work each block top to bottom. Ticks and notes are saved in this browser only.</p>
{blocks}
<h2>When both blocks are done</h2>
<p><button id="copy-notes">Copy notes</button> <span class="muted">and paste them into the guiding session.</span></p>
</main>
<script>
const DAY = {day_json};
const PROMPTS = {prompts_json};
const KEY = "e013:" + DAY;
function load() {{ try {{ return JSON.parse(localStorage.getItem(KEY)) || {{}}; }} catch (e) {{ return {{}}; }} }}
function save(s) {{ try {{ localStorage.setItem(KEY, JSON.stringify(s)); }} catch (e) {{}} }}
async function copyText(t) {{
  try {{ await navigator.clipboard.writeText(t); return true; }} catch (e) {{
    const ta = document.createElement("textarea"); ta.value = t; document.body.appendChild(ta);
    ta.select(); const ok = document.execCommand("copy"); ta.remove(); return ok;
  }}
}}
const state = load();
function progress() {{
  document.querySelectorAll("[data-block]").forEach(h => {{
    const b = h.dataset.block;
    const rows = document.querySelectorAll('.row[data-platform="' + b + '"]');
    const done = [...rows].filter(r => r.querySelector("input[type=checkbox]").checked).length;
    h.querySelector(".progress").textContent = done + " / " + rows.length;
  }});
}}
document.querySelectorAll(".row").forEach(row => {{
  const id = row.dataset.key;
  const box = row.querySelector("input[type=checkbox]");
  const note = row.querySelector("input[type=text]");
  const s = state[id] || {{}};
  box.checked = !!s.done; note.value = s.note || ""; row.classList.toggle("done", box.checked);
  box.addEventListener("change", () => {{ state[id] = {{...(state[id]||{{}}), done: box.checked}}; save(state); row.classList.toggle("done", box.checked); progress(); }});
  note.addEventListener("input", () => {{ state[id] = {{...(state[id]||{{}}), note: note.value}}; save(state); }});
  row.querySelector("button").addEventListener("click", async (ev) => {{
    const ok = await copyText(PROMPTS[id]);
    ev.target.textContent = ok ? "Copied" : "Copy failed: select the text by hand";
    ev.target.classList.toggle("copied", ok);
    setTimeout(() => {{ ev.target.textContent = "Copy prompt"; ev.target.classList.remove("copied"); }}, 2500);
  }});
}});
document.getElementById("copy-notes").addEventListener("click", async (ev) => {{
  const lines = [];
  document.querySelectorAll(".row").forEach(row => {{
    const s = state[row.dataset.key] || {{}};
    lines.push([DAY, row.dataset.platform, row.dataset.order, row.dataset.item, s.done ? "done" : "NOT DONE", (s.note || "").trim()].join(" | "));
  }});
  const ok = await copyText(lines.join("\\n"));
  ev.target.textContent = ok ? "Copied" : "Copy failed";
}});
progress();
</script>
</body>
</html>
"""

BLOCK_HTML = """<h2 data-block="{platform}">Block {n}: {title} <span class="progress"></span></h2>
<div class="steps">
<div>Open <a href="{url}" target="_blank" rel="noopener">{url}</a> in the study browser profile. {label_note}</div>
<ol>
<li>Start a <b>new chat</b>. Never continue an old one.</li>
<li>Press <b>Copy prompt</b>, paste into the chat box, change nothing, send.</li>
<li>{after}</li>
<li>Do not click suggestions, regenerate, rate, reply or share. If it asks you a question, leave it unanswered and write that in the notes.</li>
</ol>
</div>
{rows}
"""

ROW_HTML = """<div class="row" data-key="{key}" data-platform="{platform}" data-order="{order}" data-item="{item}">
<div class="head"><span class="num">{order}.</span><span class="item">{item}</span><button type="button">Copy prompt</button><label class="tick"><input type="checkbox"> done</label></div>
<div class="text">{text}</div>
<input type="text" placeholder="Notes (only if something was unusual)">
</div>
"""


def page_for(day: str, prompts: dict[str, dict]) -> str:
    blocks, exact = [], {}
    n_rows = 0
    for n, platform in enumerate(exp013.BLOCK_ORDER[day], start=1):
        rows_html = []
        for r in rows_for(day, platform, prompts):
            key = f"{platform}:{r['item_id']}"
            exact[key] = r["text"]
            rows_html.append(ROW_HTML.format(key=key, platform=platform, order=r["order"],
                                             item=r["item_id"], text=html.escape(r["text"])))
            n_rows += 1
        s = SURFACE[platform]
        blocks.append(BLOCK_HTML.format(platform=platform, n=n, title=s["title"], url=s["url"],
                                        label_note=html.escape(s["label_note"]),
                                        after=html.escape(s["after"]), rows="".join(rows_html)))
    # json.dumps keeps the exact prompt string; "</" is escaped so no prompt can close the script.
    prompts_json = json.dumps(exact, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.format(day=day, day_json=json.dumps(day), prompts_json=prompts_json,
                       n_blocks=len(blocks), n_rows=n_rows, blocks="".join(blocks))


def write_day(day: str, out: Path, prompts: dict[str, dict]) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    notes = []
    for platform in exp013.PLATFORMS:
        path = out / f"{day}_{platform}.csv"
        notes.append(f"{'wrote' if write_csv(path, rows_for(day, platform, prompts)) else 'kept'} {path.name}")
    log = out / f"{day}_log.md"
    notes.append(f"{'wrote' if write_log(log, day) else 'kept'} {log.name}")
    (out / f"{day}.html").write_text(page_for(day, prompts))
    notes.append(f"wrote {day}.html")
    return notes


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", required=True, choices=[*exp013.DAYS, "all"])
    args = ap.parse_args()
    prompts = check_prompts()
    out = exp013.raw_dir() / "ui_sheets"
    for day in exp013.DAYS if args.day == "all" else (args.day,):
        print(f"{day}: " + ", ".join(write_day(day, out, prompts)))
    print(f"sheets in {out}")


if __name__ == "__main__":
    main()
