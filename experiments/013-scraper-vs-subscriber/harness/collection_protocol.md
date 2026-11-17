# Collection protocol (experiment 013, arms `cp_paid` and `gm_paid`)

You collect the answers a paying user sees in Microsoft 365 Copilot and in Gemini for
Google Workspace. You type nothing yourself: you paste 009's prompts exactly, wait for
each answer and export it. A study session in Claude Code runs the automated arms,
reads your exports and keeps the log. Tell it what you are doing as you go.

The rules below are part of the frozen study. If one cannot be followed, stop and tell
the session; do not work around it.

## Once, before the first collection day (about 30 minutes)

1. **Browser.** Make a Chrome profile named `e013`. Use it only for this study, on the
   same computer, from the same city and network every day. No VPN. No extensions.
2. **Sign in** in that profile to the two study accounts. Jim gives you the sign-ins
   directly. Never type or paste a password into Claude, a file or a chat.
   - Microsoft 365 Copilot: <https://copilot.cloud.microsoft/>
   - Gemini, on the Google Workspace account: <https://gemini.google.com/app>
3. **Copilot settings.** Open Settings > Personalization. These must read:
   - Customize Copilot: **off**
   - Saved memories: **off**
   - Chat history (use past chats to personalize): **off**
   - One shared experience: **off**
   - Advanced > Web search: **on**

   Leave everything else as it is. If a **Work / Web** switch shows above the chat box,
   do not touch it; just say where it sits.
4. **Gemini settings.** Look, do not change, and tell the session what you see:
   - The model picker label. Expected: **4 Hydrogen**, with **Thinking off**.
   - Apps or extensions that are on, if the menu exists.
   - Saved info or instructions for Gemini, if the menu exists. They must be empty.
5. **Practice once.** In each app, start one chat with a prompt that is not in the
   study, for example `What is the tallest building in Pittsburgh?`. In Gemini, export
   it: Share & export > Export to Docs. In Copilot, find the export of your chat history
   and download it once. Tell the session where each option was. The practice chats do
   no harm; the study ignores prompts that are not on its sheets.
6. From now until the study ends, use these accounts and this browser profile for
   nothing else, change no settings, and delete nothing except a broken chat (below).

## Each collection day

A day is **two blocks**: all of one app's prompts, then all of the other's. Pilot days
have 10 prompts per app, waves have 40. The day's page shows the blocks in the right
order. Allow about an hour per wave block and 3 hours for a wave day. A break between
blocks is fine; both blocks happen on the same day. Waves start between 10:00 and 14:00
Eastern.

**Start of the day**

1. Open the day's page: `data/raw/ui_sheets/<day>.html` (for example `w1.html`). The
   session gives you the full path.
2. Glance at the settings above. Tell the session anything that changed by itself.
3. Tell the session "starting block 1". Wait until it says the automated arms are
   running, then begin.

**For every row, in order, top to bottom**

1. Start a **new chat**. Never continue an old one.
2. Check the label: Copilot's mode, or Gemini's model. On the first row, tell the
   session what it says. After that, speak up only if it changes. If Gemini's label is
   not the expected one, **stop** and tell the session before going on.
3. Press **Copy prompt** on the page. Click in the chat box, paste, change nothing,
   and send.
4. Wait until the answer has **completely finished** (the stop button is gone).
5. Touch nothing in the answer: no suggestions, regenerate, thumbs, reply or share. If
   the app asks you a question back, leave it unanswered and write "asked a question"
   in the row's notes.
6. **Gemini only:** under the answer, Share & export > **Export to Docs**. Wait for the
   confirmation. You do not need to open the Doc. Do not rename, move or delete it.
7. Tick **done**. Next row.

Every 10 rows or so the session checks in. Tell it the row you are on and anything
unusual.

**After the Copilot block**

1. Download the chat history export (the path you found in practice).
2. Save the file, unrenamed, in `data/raw/ui_exports/<day>/copilot/`. Do not open it in
   Excel and save it; that can change the file.
3. Tell the session "Copilot export saved". It checks that every chat is there. If any
   is missing or wrong, it tells you which rows to redo, now, the same day.

**After the Gemini block**

Tell the session "Gemini block done". It reads the exported Docs and checks that every
chat is there. If it cannot reach your Drive, it asks you to move today's exported Docs
into a Drive folder named `e013 <day>`, download that folder and save the zip, unopened,
in `data/raw/ui_exports/<day>/gemini/`.

**End of the day**

Press **Copy notes** at the bottom of the page and paste the result into the session.
The day is finished when the session says every arm is complete.

## When something goes wrong

| What happened | What to do |
|---|---|
| An error message instead of an answer, or the answer stopped halfway | Write "redo: error" in the notes. Copilot: delete that chat (its menu > Delete). Gemini: do not export it. Redo the row in a new chat. |
| You pasted the wrong prompt, or changed it | Same as above, with "redo: paste". |
| You clicked a suggestion, replied, or regenerated by accident | Same as above, with "redo: clicked". |
| A usage limit or "try again later" message | Stop. Note the row and the time, and tell the session. Never switch accounts, profiles or browsers to get around it. |
| The app asks you to sign in again | Sign in again in the same profile, and note it. |
| The label or mode changed | Stop and tell the session before the next row. |
| An answer mentions your earlier chats, your files or your email | Finish the row as normal, and note it. |
| You run out of time | Stop at the end of a row and tell the session. The rest is done the next day. |

## Never

- Never use a share link or "public link" for a chat.
- Never change a setting during the study.
- Never use the study accounts or the `e013` profile for anything else.
- Never delete a chat except a broken one as above, and never delete an exported Doc.
- Never run a study prompt outside its day's sheet.
- Never type a password into Claude.
