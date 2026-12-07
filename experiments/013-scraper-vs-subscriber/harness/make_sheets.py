"""Write the collector's day pages and log templates for experiment 013.

For each day (``w1d1`` .. ``w3d5``, and ``pilot``) ``write_day(day, out)`` writes, under
the kit folder ``out``:

- ``pages/<day>.html``: the page the collector works from. Both hand blocks in the day's
  block order (on a wave day, the same 8 prompts in the same order in both), a Copy
  button per prompt (copies the exact prompt text), a Copy follow-up button (the fixed
  reply to a question back, ``exp013.FOLLOWUP_TEXT``), a done box and a notes field per
  row. Ticks and notes stay in that browser only (localStorage); "Copy notes" puts them
  on the clipboard to paste into the collector's Cowork session.
- ``logs/<day>_log.md``: the day's log template, which the Cowork session fills in.

An existing log is never overwritten (it may hold notes). The HTML holds no state and is
rewritten every run. ``e013.py kit`` builds the whole kit (this plus the tools and
guides) into a fresh folder each time.

Usage (repo root):
    uv run python experiments/013-scraper-vs-subscriber/harness/make_sheets.py --day all [--out DIR]
    (``all`` = the wave days; ``--day pilot`` writes the pilot's page.)
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp013  # noqa: E402

#: ``label_note`` and ``after`` are trusted HTML written here (never prompt text).
SURFACE = {
    "copilot": {
        "title": "Microsoft 365 Copilot",
        "url": "https://copilot.cloud.microsoft/",
        "label_note": "Check that the switch at the top is on <b>Chat</b> (not Cowork) and "
                      "write down the mode label Copilot shows.",
        "after": "Wait for the <b>final</b> answer to finish. Under it, export the answer to "
                 "Word; in the Word tab, File &gt; Export &gt; Download as Markdown, then close "
                 "that tab. Then tick done.",
        "limit": "If Copilot says you reached the daily limit, write down the time it gives, "
                 "wait until then, and finish the rows the same day.",
        "log_label": "Switch on Chat? Mode label shown",
    },
    "gemini": {
        "title": "Gemini (Google Workspace)",
        "url": "https://gemini.google.com/app",
        "label_note": "Write down the model label in the picker. Expected: 4 Hydrogen, "
                      "Thinking off.",
        "after": "Wait for the <b>final</b> answer to finish. Export the whole chat with the "
                 "export button at the <b>top right of the chat window</b>, to Google Docs. "
                 "Not \u201cExport to Docs\u201d under the answer: that copy leaves out the "
                 "prompt. Wait for the confirmation. Then tick done.",
        "limit": "",
        "log_label": "Model label shown (expected 4 Hydrogen, Thinking off)",
    },
}


def check_prompts() -> dict[str, dict]:
    exp013.prompt_texts()  # stops if the pinned file changed
    return {p["item_id"]: p for p in exp013.load_prompts()}


def rows_for(day: str, platform: str, prompts: dict[str, dict]) -> list[dict]:
    arm = exp013.HAND_ARM[platform]
    return [
        {"order": i, "item_id": item, "arm": arm, "text": prompts[item]["text"]}
        for i, item in enumerate(exp013.sheet_order(day, platform), start=1)
    ]


LOG_TEMPLATE = """# Experiment 013, {day}: collection log

Your Cowork session fills this in from what you tell it. Times are local; write the
time zone once.

- Date:
- Collector:
- City (network location, no VPN):
- Time zone:
- Browser profile:

## Before the first block

- Copilot settings (Customize Copilot / Saved memories / Chat history / One shared
  experience / Web search), and the Chat / Cowork switch:
- Gemini settings (apps and extensions, saved info, anything new):
- Anything that changed by itself since the last day:

{blocks}
## Exports and checks

- Copilot activity file downloaded at:     file:
- Copilot Markdown files moved (how many):
- Copilot check result:
- Gemini Docs zip downloaded at:           file:
- Gemini check result:
- Uploaded to Drive (Experiment 013 > {wave} > {day}) at:

## Issues and redos

| Block | Row | Item | What happened | Redone? |
|---|---|---|---|---|
"""

BLOCK_TEMPLATE = """## Block {n}: {title}

- Booked start:            Actual start:            End:
- {log_label}:            Changed during the block?
- Questions back (row, how many follow-ups, any button picked):
- Usage limit message (time shown, time resumed):
- Errors, warnings, odd answers:

"""


def write_log(path: Path, day: str) -> bool:
    if path.exists():
        return False
    blocks = "".join(
        BLOCK_TEMPLATE.format(n=n, title=SURFACE[p]["title"], log_label=SURFACE[p]["log_label"])
        for n, p in enumerate(exp013.BLOCK_ORDER[day], start=1)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    wave = exp013.day_wave_slot(day)[0]
    path.write_text(LOG_TEMPLATE.format(day=day, wave=wave, blocks=blocks))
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
.same {{ border:2px solid var(--accent); border-radius:8px; padding:10px 14px; margin:12px 0; font-size:17px; font-weight:600; }}
.followup {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-top:8px; }}
.followup code {{ font:inherit; background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:3px 8px; }}
</style>
</head>
<body>
<main>
<h1>Experiment 013 &middot; {day}</h1>
<p class="muted">{subtitle}{n_blocks} blocks, {n_rows} chats. Work each block top to bottom. Ticks and notes are saved in this browser only.</p>
{same_note}{blocks}
<h2>When both blocks are done</h2>
<p><button id="copy-notes">Copy notes</button> <span class="muted">and paste them into your Cowork session.</span></p>
</main>
<script>
const DAY = {day_json};
const PROMPTS = {prompts_json};
const FOLLOWUP = {followup_json};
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
  row.querySelector("button.copy-prompt").addEventListener("click", async (ev) => {{
    const ok = await copyText(PROMPTS[id]);
    ev.target.textContent = ok ? "Copied" : "Copy failed: select the text by hand";
    ev.target.classList.toggle("copied", ok);
    setTimeout(() => {{ ev.target.textContent = "Copy prompt"; ev.target.classList.remove("copied"); }}, 2500);
  }});
}});
document.querySelectorAll("button.copy-followup").forEach(b => b.addEventListener("click", async (ev) => {{
  const ok = await copyText(FOLLOWUP);
  ev.target.textContent = ok ? "Copied" : "Copy failed: select the text by hand";
  ev.target.classList.toggle("copied", ok);
  setTimeout(() => {{ ev.target.textContent = "Copy follow-up"; ev.target.classList.remove("copied"); }}, 2500);
}}));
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
<div>Open <a href="{url}" target="_blank" rel="noopener">{url}</a> in the <b>e013</b> browser profile. {label_note}</div>
<ol>
<li>Start a <b>new chat</b>. Never continue an old one.</li>
<li>Press <b>Copy prompt</b>, paste into the chat box, change nothing, send.</li>
<li>If the app asks you a question instead of answering, press <b>Copy follow-up</b> below, paste it, send. If it asks again, paste it once more. If it still asks, stop that row, write &ldquo;asked a question&rdquo; in its notes and go on. Do not click the app&rsquo;s option buttons unless there is no way to type; then pick the one closest to &ldquo;no preference&rdquo; or &ldquo;skip&rdquo; (else the first) and write down which.</li>
<li>{after}</li>
<li>Do not click suggestions, regenerate, rate or share.{limit}</li>
</ol>
<div class="followup"><button type="button" class="copy-followup">Copy follow-up</button><code>{followup}</code></div>
</div>
{rows}
"""

ROW_HTML = """<div class="row" data-key="{key}" data-platform="{platform}" data-order="{order}" data-item="{item}">
<div class="head"><span class="num">{order}.</span><span class="item">{item}</span><button type="button" class="copy-prompt">Copy prompt</button><label class="tick"><input type="checkbox"> done</label></div>
<div class="text">{text}</div>
<input type="text" placeholder="Notes (only if something was unusual)">
</div>
"""

SAME_NOTE = """<div class="same">Both blocks below are the SAME {n} prompts in the SAME order. Do rows 1 to {n} in {first}, then rows 1 to {n} again in {second}.</div>
"""


def page_for(day: str, prompts: dict[str, dict]) -> str:
    blocks, exact = [], {}
    n_rows = 0
    order = exp013.BLOCK_ORDER[day]
    for n, platform in enumerate(order, start=1):
        rows_html = []
        for r in rows_for(day, platform, prompts):
            key = f"{platform}:{r['item_id']}"
            exact[key] = r["text"]
            rows_html.append(ROW_HTML.format(key=key, platform=platform, order=r["order"],
                                             item=r["item_id"], text=html.escape(r["text"])))
            n_rows += 1
        s = SURFACE[platform]
        blocks.append(BLOCK_HTML.format(platform=platform, n=n, title=s["title"], url=s["url"],
                                        label_note=s["label_note"], after=s["after"],
                                        limit=(" " + s["limit"]) if s["limit"] else "",
                                        followup=html.escape(exp013.FOLLOWUP_TEXT),
                                        rows="".join(rows_html)))
    same_note, subtitle = "", ""
    wave, slot = exp013.day_wave_slot(day)
    if slot is not None:
        same = exp013.sheet_order(day, order[0]) == exp013.sheet_order(day, order[1])
        if same:
            same_note = SAME_NOTE.format(n=len(exp013.items_for(day)),
                                         first=SURFACE[order[0]]["title"],
                                         second=SURFACE[order[1]]["title"])
        subtitle = f"Wave {wave[1:]}, day {slot} of {exp013.N_SLOTS}. "
    # json.dumps keeps the exact prompt string; "</" is escaped so no prompt can close the script.
    prompts_json = json.dumps(exact, ensure_ascii=False).replace("</", "<\\/")
    followup_json = json.dumps(exp013.FOLLOWUP_TEXT, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.format(day=day, day_json=json.dumps(day), prompts_json=prompts_json,
                       followup_json=followup_json, subtitle=subtitle, same_note=same_note,
                       n_blocks=len(blocks), n_rows=n_rows, blocks="".join(blocks))


def write_day(day: str, out: Path, prompts: dict[str, dict] | None = None) -> list[str]:
    """Write ``<out>/pages/<day>.html`` (always) and ``<out>/logs/<day>_log.md`` (if absent)."""
    prompts = prompts if prompts is not None else check_prompts()
    out = Path(out)
    page = out / "pages" / f"{day}.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(page_for(day, prompts))
    log = out / "logs" / f"{day}_log.md"
    return [f"wrote pages/{page.name}", f"{'wrote' if write_log(log, day) else 'kept'} logs/{log.name}"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", required=True, choices=[*exp013.DAYS, "all"])
    ap.add_argument("--out", type=Path, default=None,
                    help="kit folder (default: raw/kit/e013-kit in the main checkout)")
    args = ap.parse_args()
    prompts = check_prompts()
    out = args.out or exp013.raw_dir() / "kit" / "e013-kit"
    for day in exp013.WAVE_DAYS if args.day == "all" else (args.day,):
        print(f"{day}: " + ", ".join(write_day(day, out, prompts)))
    print(f"pages and logs in {out}")


if __name__ == "__main__":
    main()
