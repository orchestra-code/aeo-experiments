# Collection protocol (experiment 013, arms `cp_paid` and `gm_paid`)

You collect the answers a paying user sees in Microsoft 365 Copilot and in Gemini for
Google Workspace. You type nothing yourself: you paste the study's prompts exactly,
wait for each answer and export it. Your Claude Cowork session keeps the log and checks
your exports. The public routes are collected automatically on the study computer at
the times you book, so you never start or stop anything there.

The rules below are part of the frozen study. If one cannot be followed, stop and tell
your Cowork session, then Jim. Do not work around it.

**Your kit folder** (unzipped from `e013-kit.zip`) holds everything you use:

| In the kit | What it is |
|---|---|
| `pages/<day>.html` | The day's checklist, with a Copy button for every prompt. Open it in any browser window. |
| `exports/<day>/` | Where you save that day's Copilot file and Gemini zip. |
| `logs/` | The setup log, the schedule and one log per day. Your Cowork session fills them in. |
| `guide/` | This protocol and your Cowork session's guide. |
| `tools/` | The export checker your Cowork session runs. You never need to open it. |

The days are `pilot` (10 prompts per app), then `w1`, `w2` and `w3` (40 per app).

## Once, before the pilot (about 45 minutes)

1. **Browser.** Make a Chrome profile named `e013`. Use it only for this study, on the
   same computer, from the same city and network every day. No VPN. No extensions.
2. **Sign in** in that profile to the two study accounts:
   - Microsoft 365 Copilot, with the account Jim gives you: <https://copilot.cloud.microsoft/>
   - Gemini, with your own Google Workspace account: <https://gemini.google.com/app>

   Never type or paste a password into Claude, a file or a chat.
3. **Copilot settings.** Open Settings > Personalization. These must read:
   - Customize Copilot: **off**
   - Saved memories: **off**
   - Chat history (use past chats to personalize): **off**
   - One shared experience: **off**
   - Advanced > Web search: **on**

   Leave everything else as it is. At the top of the chat page there is a switch
   between **Chat** and **Cowork**. It must be on **Chat**, always.
4. **Gemini settings.** Look, do not change, and tell your session what you see:
   - The model picker label. Expected: **4 Hydrogen**, with **Thinking off**.
   - Any apps or extensions that are on, if that menu exists.
   - Saved info or instructions for Gemini, if that menu exists. They must be empty.
   - Any personal context or memory setting, if one exists. It must be off.
5. **Practice once in each app** with a prompt that is not in the study, for example
   `What is the tallest building in Pittsburgh?`:
   - Copilot: ask it, then find the export of your chat history and download it once.
     Tell your session the exact menu path.
   - Gemini: ask it, then under the answer choose Share & export > **Export to Docs**.
     Then do the Drive steps from "After the Gemini block" below once, so you know them.

   The practice chats do no harm; the study ignores prompts that are not on its pages.
6. **Book your days** with your session (it knows the rules), and send Jim the dates and
   block start times.
7. From now until the study ends, use these accounts and this browser profile for
   nothing else, change no settings, and delete nothing except a broken chat (below).

## Each collection day

A day is **two blocks**: all of one app's prompts, then all of the other's. The day's
page shows the blocks in the right order. Start each block at the time you booked;
that is when the public routes are asked too. Allow about an hour per block on a wave
day and 3 hours for the whole day. A break between blocks is fine; both blocks happen
on the same day. If you must change a booked time, tell Jim before it arrives.

**Start of the day**

1. Open your Cowork session and tell it which day it is.
2. Open `pages/<day>.html` from the kit (double-click it).
3. In the `e013` profile, glance at the settings above. Tell your session anything that
   changed by itself.

**For every row, in order, top to bottom**

1. Start a **new chat**. Never continue an old one.
2. Check the label: Copilot must be on **Chat**, and note its mode label; Gemini's model
   label. On the first row, tell your session what they say. After that, speak up only
   if something changes. If Gemini's label is not the expected one, **stop** and tell
   your session before going on.
3. Press **Copy prompt** on the page. Click in the chat box, paste, change nothing, and
   send.
4. Wait until the answer has **completely finished** (the stop button is gone).
5. Touch nothing in the answer: no suggestions, regenerate, thumbs, reply or share. If
   the app asks you a question back, leave it unanswered and write "asked a question"
   in the row's notes.
6. **Gemini only:** under the answer, Share & export > **Export to Docs**. Wait for the
   confirmation. You do not need to open the Doc. Do not rename or delete it.
7. Tick **done**. Next row.

Every 10 rows or so, tell your session the row you are on and anything unusual.

**After the Copilot block**

1. Download the chat history export (the path you found in practice).
2. Move the downloaded file, unrenamed, into the kit's `exports/<day>/` folder. Do not
   open it in Excel and save it; that can change the file.
3. Tell your session "Copilot export saved". It checks that every chat is there. If any
   is missing or wrong, it tells you which rows to redo, now. After a redo, download a
   fresh export, put it in the same folder and delete the older one.

**After the Gemini block**

1. In Google Drive (<https://drive.google.com>), open the shared folder
   **Experiment 013**, then the day's folder (for example `w1`). Make a new folder in
   it named **gemini docs**.
2. Go to **My Drive**. Today's exported chats are Google Docs named after each chat.
   Select every one exported in this block and **Move** them into
   Experiment 013 > `<day>` > gemini docs.
3. Right-click **gemini docs** > **Download**. Drive makes a zip; wait for it to land
   in your Downloads folder.
4. Move that zip into the kit's `exports/<day>/` folder, without opening or renaming it.
5. Tell your session "Gemini export saved". It checks every chat. After a redo, export
   the new chat to Docs, move it into the same folder, download the folder again, and
   replace the older zip with the new one.

**End of the day**

1. Press **Copy notes** at the bottom of the page and paste the result into your session.
2. Upload to Drive, into Experiment 013 > `<day>`: the Copilot export file, the Gemini
   zip, and `logs/<day>_log.md` from the kit.
3. Your session drafts a short note for Jim. Send it.

## When something goes wrong

| What happened | What to do |
|---|---|
| An error message instead of an answer, or the answer stopped halfway | Write "redo: error" in the notes. Copilot: delete that chat (its menu > Delete). Gemini: do not export it. Redo the row in a new chat. |
| You pasted the wrong prompt, or changed it | Same as above, with "redo: paste". |
| You clicked a suggestion, replied, or regenerated by accident | Same as above, with "redo: clicked". |
| Copilot was on Cowork instead of Chat | Same as above, with "redo: cowork". Switch back to Chat first. |
| A usage limit or "try again later" message | Stop. Note the row and the time, and tell your session. Never switch accounts, profiles or browsers to get around it. |
| The app asks you to sign in again | Sign in again in the same profile, and note it. |
| The label or mode changed | Stop and tell your session before the next row. |
| An answer mentions your earlier chats, your files or your email | Finish the row as normal, and note it. |
| You run out of time | Stop at the end of a row and tell your session. The rest is done the next day, and Jim logs it. |

## Never

- Never use a share link or "public link" for a chat.
- Never change a setting during the study.
- Never use the study accounts or the `e013` profile for anything else.
- Never delete a chat except a broken one as above, and never delete an exported Doc.
- Never run a study prompt outside its day's page.
- Never type a password into Claude.
