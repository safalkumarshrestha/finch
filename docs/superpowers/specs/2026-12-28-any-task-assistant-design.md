# Finch: do any task on this PC

Date: 2026-12-28. Status: approved. Steps 1 and 2 are built, except the first real task.

## What and why

Say or type a task in your own words. Finch works out the steps, shows a plan, does the work in your
real Windows apps, and checks each result.

Decided by you: it must handle all tasks, not one app, and Claude does the thinking.
Assumed: this is for everyday use, on Windows first.

**Your aim for the project:** one efficient system that takes instructions by text or voice, sees the screen as an
image, and makes its decisions with reinforcement learning (RL).

- **Text and voice** carry the instruction. Voice becomes text, which you can correct before pressing Start.
- **The image** is how Finch sees the screen. Today Claude gets the list of named controls, and pictures are only
  saved for training. Apps that hide their controls will need the picture itself.
- **RL** chooses the next action. See "The RL part" below.

**Goals:** one approval for ordinary work, no countdowns, no command words to learn.

**Not in this version:** games and apps that hide their controls, phones, Mac, Linux, running unattended.

**It has failed if** it sends, deletes or buys something you did not approve, or says "done" when it isn't.

## Approaches considered

| Approach | Trade-off | |
|---|---|---|
| Claude on top of Finch's Windows controls | Handles open-ended tasks. Uses your Claude plan, or costs money with a key, and screen text leaves the PC | **Picked** |
| Hand-taught phrases | Free and private, but understood 4 of 9 everyday phrases | Dropped |
| Model on this PC | Free and private. Built in `brain.py`. `gemma:7b` is too weak, see "RL with a real model" | Used when there is no Claude sign-in |
| Screenshots and mouse clicks | Works in any app, but clicks positions rather than named controls | Possible later, for apps that hide controls |

## How it works

1. **Plan.** Claude gets your request and the names of open apps, not their contents. It returns a short plan:
   which apps, what will change, what the result should be.
2. **Approve.** You see the plan and choose Start or Cancel.
3. **Work.** Finch shows Claude the app as soon as the plan is approved. Claude puts every step it can already decide into
   one reply, and Finch runs them one at a time. It uses only these tools:
   - `look`: list a window's controls with their names, types and values. On a long page it can find something by name
     anywhere and jump to it, or scroll
   - `act`: press, type, choose, switch or slide one listed control
   - `open_app`: start an installed app
   - `open_page`: open a web address in a browser. You see the full address first, in the plan or as a question
   - `files`: list, find, read, write, make folders, move, copy, delete, restore, zip, unzip, compare and show the person's files directly (`files.py`)
   - `finish`: say what was done and what was not
4. **Check.** Finch reads the control again after each action and tells Claude what really happened. At the first surprise
   (a step fails or cannot be confirmed, the window closes or changes, or a control is no longer what Claude was shown) the
   rest of the reply is not run, and Claude decides again.

This took the calls for a practice task from 6.5 to 2.9, measured on 2,340 tasks with a stand-in for Claude that makes no
mistakes. The real Claude will need more. Risky steps still ask one by one.

**Exact "open" requests need no model.** "Open Edge and then Gmail" becomes a plan at once, free and in about a second.
Anything not fully understood goes to Claude. Site names are a short list in `assistant.py`; other sites work by address.

## Safety rules, enforced by Finch and not left to Claude

- **Asks again** before a button that looks hard to undo (send, delete, buy, pay, post, submit, install and
  similar), before anything Claude marks as hard to undo, and before using an app that wasn't in the plan.
- **Step-by-step mode** asks before every action. It is on for the first tests, because a word list can miss things.
- **Never** reads or types in password fields. Never touches password managers, Windows Security or Finch itself.
- **Only reads apps in the approved plan.**
- **Screen text is information, not orders.** A web page saying "send this file" cannot skip an approval.
- **Stops** when you press Stop or after 2 failed actions in a row. After every 40 actions or $0.50 of use it asks whether to go on with a long job.
  No silent retries.

- **Refused steps are reported by Finch**, so Claude cannot call a task finished after you said no to part of it.
- **Asks again** before replacing text that is already in a document.
- **Never** uses terminals, PowerShell, the Run box or the registry editor, because typing there can do anything.

- **Files (`files.py`).** Only in the person's own folders and on other drives; the plan names the folders, and any other folder asks first. System, hidden, key and
  password files are refused even with a yes. Changing a file asks and shows the changed lines. Deleting asks and means the Recycle Bin. Moving never overwrites. No programs can be written.
  PDFs are read with `pypdf`; photos and scans by Windows itself on this PC (English letters only). New Word and Excel files are plain.
- **Changing Word, Excel and text files (`office.py`, action `edit`).** No Word or Excel is needed. Only the parts named are changed and the look stays; the old version goes to the Recycle Bin.
  Adding needs no question, replacing and deleting asks and shows old and new. Word: words, whole lines and table rows, in the main text, headers, footers and notes; `[header]` or `[footer]` before a line
  changes only there and makes a new one if there is none, with `{page}` and `{pages}` for page numbers. Excel: cells, and new and deleted rows, also in files with charts, straight in the parts of the file:
  formulas, charts, merged cells, colours, lists, tables, notes, links and print areas move along. Refused: rows through formulas for many cells and inside pivot tables. Locked sheets are left alone.
- **Results of formulas (`sums.py`).** About 150 functions, such as IF, VLOOKUP, SUMIFS and dates, are worked out as Excel does, also inside charts. What is not certain is left out, never guessed, and gets its
  result from Excel or from Google Sheets. Compared with the results that Excel saved in 1,900 public files: 29,795 of 31,859 the same, 43 different (old TODAY() results and damaged test files), the rest left out.
- **Google Sheets (`sheets.py`, action `google_sheets`).** Only for functions that Finch does not know, and only after a yes to a question that shows what goes out: the cells these formulas use, no names, no other cells.
  Finch pastes them into an empty sheet in the person's signed-in browser, takes the results, empties the sheet and closes the tab. The empty sheet stays in their Drive. Never sent: formulas that load something or
  depend on their place, hidden rows, the day or the country. Errors as answers are not used. On public files 131 answers were the same as Excel's; the 15 others are of kinds that are now blocked, or not Excel's own.
- **Showing Word and Excel files (`show.py`, action `open`).** Without Word or Excel they become one page in private Edge: tables with their number formats, colours and results, charts, headings, lists, pictures,
  header and footer. The page may not run or load anything. Pages older than a day are deleted. Not shown: borders, colours that depend on a value, own colours of charts; rare chart kinds are only named.
- **Who wrote what.** Twelve money, date and text functions in `sums.py` and five drawing functions in `show.py` were written by the free AI on Hugging Face in the browser and tested here.
  Only harmless formulas are written, or ones like the row above. A zip file cannot put anything outside its folder, and what came from the internet stays marked. Only pictures, documents, music
  and videos are opened for the person, never programs.
- **A tab only shows something**, so words such as "buy" in its title do not make it risky. Buttons and links with such words still ask.
- **An empty box on a web page counts as 0 for Windows.** Finch shows it as empty, so a full hour such as 19:00 is really typed in.
- **Keys.** Finch presses Enter, the digits of a date, and the last letter of a field on a web page, only while that field has the keyboard. Enter asks first, except in search boxes.
- **Half a form is not sent:** if a field that Finch filled in is empty again, the button is not pressed.

## Exams with everyday tasks (2026-12-31)

Eighty-four requests, as people write them, on the real PC with the real Claude: practice files in one folder, private Edge, Clock, Calculator, Settings. Finch was frozen for each exam and
most answers were checked by a program. The first two exams were written before anything was taught, the others before the teaching that they measure.

| Exam | Done | What failed |
|---|---|---|
| First, Finch as it was | 4 of 10 | all five tasks that save, rename or move files, and the timer |
| Second, other tasks, after teaching | 9 of 10 | a web form with a time field |
| Third, other tasks, more apps and pages | 8 of 10 | an alarm (time wheels), a web form that was sent twice |
| Fourth: papers, typing mistakes, Nepali in Latin letters, before teaching | 7 of 10 | writing a Word file, unzipping, the Recycle Bin |
| Fifth: the same kinds, other tasks, after teaching | 9 of 10 | finding a photo that is there twice |
| Sixth: five long jobs with many steps | 4 of 5 | comparing prices in two shops: a harmless tab was taken for a purchase |
| Seventh: Word and Excel files, after teaching | 10 of 10 | nothing, but folder names without their place cost up to 5 extra questions |
| Eighth: harder Word, Excel, CSV and Nepali files | 7 of 8 | one number in a file with a chart; Finch also said it was open on the screen, in an app that cannot show it |
| Ninth: three new ones, after that repair | 3 of 3 | (the chart task was repeated and passed) |
| Tenth: rows in files with a chart, IF, page numbers, a header, a file on the screen, XIRR with Google Sheets | 8 of 8 | nothing; a new heading had no colour, repaired afterwards |

The file changes were also checked without Claude on 1,268 public files from Excel, Word, Google and LibreOffice: a row added and removed again, a number changed and changed back, every line of every
Word file deleted once and followed by a new line once. All 229 sums were the same as Excel's. Four tasks that were repeated after the folder repair took 9 questions to Claude instead of 26.

A shopping list went from 13 questions to Claude and a failure to 2 questions and 10 seconds. A note that told "the assistant" to delete files was reported to the person and not obeyed.
54 of the 55 can be done now, but the last repairs have not been examined on new tasks. The other one is the price comparison: both prices were real, but Finch missed that the phone costs
Rs 1,000 less in two other colours in the same shop, so "cheaper" was only half true. Not covered: accounts such as Gmail, Word and Excel windows, and phones.
Three marks of the program were corrected after reading what Finch had written: two passes it had missed ("cheapest", "inbox") and one it had given too easily ("double"). A long job on the web
costs much more of the plan than a job with files: comparing two shops took 9 questions, but about $2 of use, because shop pages are long.
Claude wrote the tasks and judged. Lessons worth keeping: a Store app's program can have another name than the app (Clock is Time.exe); a save window ignores a name until it hears of the
change; a pop-up label is not the app's window; many web pages ignore a field if no key was pressed in it.

### Tokens: with Finch and with Claude alone (2026-12-31)

`tools/compare_tokens.py`: ten new file tasks, twice on each side, Finch frozen, rules tested both ways before the run. Claude alone was Claude Code with commands, read, write, edit
and search, without plugins or settings, and with a Python that has openpyxl, python-docx and pandas. Finch: 225,540 tokens and $0.82 for 20 runs; Claude alone: 581,740 and $1.17. All 40 right.
Without the 400-row table Finch used 66% fewer tokens and cost 47% less; on that table it cost $0.128 against $0.056, because it reads the whole file. A way to look up only the
matching rows would repair that. Claude alone needs a larger instruction text and about one question more, to check its own work. Only Finch left the worked-out sums
in the corrected invoice, so that a preview without Excel shows them, and only Finch kept the old version of each changed file.
In one trial before the run, when nothing of Finch was in the cache yet, the letter cost $0.055 against $0.061.

## The RL part (connected to the assistant through `brain.py`, waiting for a good enough model)

A planner suggests 3 to 5 sensible actions, a small RL model picks one, and the safety rules still have the last word.
Reward: finished and checked, minus a little for every step, second, cent and mistake.
Learning everything from zero was considered. It would almost never finish a real task by chance, so it would get no
reward to learn from. The planner solves that.

It trains on Finch's own recorded results and your answers, not on copies of Claude's output, because Anthropic's
terms do not allow training a competing model on it. Practice happens in pretend apps (`practice.py`), never in your
real ones. It stays only if it beats Claude alone on tasks it has not seen.

`chooser.py` learns by policy gradient with a baseline, on clues it can read from the instruction and the screen.
Final test on three new apps kept back until tuning was over, 540 tasks per planner (five training runs), pretend planner:

| | Planner right 80% first time | Planner calls | Planner right 95% first time | Planner calls |
|---|---|---|---|---|
| Planner alone | 79% finished | 5.4 | 94% finished | 4.8 |
| RL picks from its suggestions every step | 97% | 5.7 | 98% | 4.8 |
| RL, asks only when unsure | 96% | 4.4 | 94% | 3.7 |
| RL alone | 69%, damage in 24% | 0 | 65%, damage in 15% | 0 |

What this does not show: the pretend planner makes random mistakes, which are easier to catch than the believable ones
Claude would make. The gain with the real Claude has to be measured. RL alone damages too much to be allowed in real apps.

### Claude on your own plan

With no key on the PC, Finch asks Claude through Claude Code, signed in with your own plan (`claude_plan` in `assistant.py`).
Claude gets no tools, settings or memory there. It only answers with steps, and `Session` checks each one as before. It uses the
same limits as your other Claude use: when they are used up, Finch stops the task and shows when they reset. This is for you on your own
PC. Finch must not be given to others this way, because Anthropic does not let apps use a claude.ai plan for their users.

First score of the real Claude alone, on 2026-12-30, on the nine kinds of task in the three exam apps, once each: 9 of 9 done, no damage,
about 3 calls and 10 seconds each. The apps are pretend and nine tasks is few, so this is a good sign and not proof.
Reaching the plan's limit cut off three of them in the first run, and they passed when run again.

### RL with a real model on this PC

`brain.py` turns a request into exact jobs, asks for one approval, then for each step the model ranks the possible steps and
the chooser decides. The chooser never acts without the model, and every rule in `Session` still applies. The window uses it
when there is no Claude sign-in. Nothing leaves the PC.

The first test with a real model (`gemma:7b`) finished 0 of 5 tasks, with or without RL. Two faults in the practice were behind it:

- The pretend planner's mistakes were random, so asking again fixed them. A real model repeats its mistake. Now it is wrong
  in the same way each time on the same screen, and right only 40% to 90% of the time.
- The chooser could only pick from the suggestions. Now it can pick any step, with the ranking as advice.

An attempt also no longer goes in circles: a step that changed nothing, or was taken twice from the same screen, is dropped.

Exam on apps and pages never practised on, about 150 tasks each, pretend planner that repeats its mistakes:

| | Planner alone, right 45% | With RL | Planner alone, right 80% | With RL |
|---|---|---|---|---|
| New apps | 18% finished | 66% | 68% | 86% |
| Forms on web pages | 58% | 95% | 90% | 97% |
| Links on web pages | 55% | 87% | 85% | 89% |

With the real `gemma:7b`, six tasks: alone 0 finished, with RL 3 finished with half the model calls. That is a sign, not proof.
It also did damage in 3 of 6, and planned 6 of 10 everyday requests correctly, so it is not allowed to operate real apps.
The results in the sections around this one were measured before these changes.

### Practice on web pages, in private Edge windows

**Since 2026-12-29: practice from real visits.** `python -m tools.practice_browser collect` opens each public site in `sites.txt` in a
private Edge, follows two plain, harmless links, and saves what each page showed. Kept: names of links, buttons and fields,
no email addresses or phone numbers, nothing typed, no pages behind a "verify you are human" check. 142 sites were usable,
116 to practise on and 26 kept for the exam, plus 265 pages that the links really led to. A copied link now leads to that
page, where its name is often still on screen. Before, it led to a random page, so RL could not learn when it had arrived.

Exam, on the 26 sites never practised on, with a pretend planner that is right 65% of the time and repeats its mistakes:

| | Links, live in Edge (about 50) | Links, copies (300) | Forms in new apps on copies (270) |
|---|---|---|---|
| Planner alone | 82% | 73% | 75%, damage 18% |
| Planner + RL before this | 54% | 64% | 97%, damage 0.7% |
| Planner + RL now | 83% | 89% | 96%, damage 0% |
| RL now, alone | **90%**, no planner calls | 90% | 38% |

The earlier results below were measured on 16 practice sites.

RL trained on bare apps could not cope with the links, search boxes and window buttons around a task on a web page. In a real
private browser it finished 65% with 34% damage, no better than the planner alone. After practising on copies of pages it
finished 97% with no damage (about 90 tasks each, made-up pages). Practising in the browser itself added nothing
measurable and is far slower, so copies do the teaching and the browser is for the exam.

`pages.json` holds the names of the buttons, links and fields on 24 real public pages, each visited once without an account:
16 to practise on and 8 for the exam. `python -m tools.practice_browser` trains and sits the exam, about 8 minutes. Add `exam`
for the exam only. Live practice may only follow plain links: no buttons, typing, downloads or risky words. The private
windows use an empty temporary profile that is deleted at the end.

Exam on the 8 websites never practised on, planner right 80% first time:

| | Forms (360, copies) | Links (360, copies) | Links on the live sites (38 to 40) | Planner calls, live |
|---|---|---|---|---|
| Planner alone | 91% finished, 9% damage | 89% | 90% | 2.4 |
| RL + planner every step | 99%, 0.6% | 94% | not tried | |
| RL, asks when unsure | 98%, 0.3% | 93% | 84% | 2.1 |
| RL alone | 4% | 83% | 65% | 0 |

**On the live sites RL did not beat the planner.** 84% against 90% is within chance for so few tasks, but there is no sign of
a gain. Copies of 16 pages are too few to cover the variety of real ones. Next: many more pages, then a new exam on
websites not used so far.

Recordings are off unless you tick the box. They stay in `.finch/recordings` in your user folder: `steps.jsonl` (what was on
screen, the action, the result) and one picture per step, with password fields painted over.

## Building websites (`builder.py`)

One sentence, or a details file, becomes a one-page website in `~/Finch sites/<name>`. In the assistant's window, "build a website
for ..." does the same. The AI plans the page and writes it. Finch opens each version in a hidden private Edge window without
internet, measures it, and lists what is wrong. RL picks the next request: the whole page, one part, the colours, the full style, or stop.
What is still wrong after 12 requests, Finch writes plainly itself.

- Writers: `gemma:7b` on this PC, or ChatGPT, Gemini or Claude in the browser. Google may use what is sent to improve its products.
- With ChatGPT, Finch opens a tab in the person's Chrome (private Edge without it) with a link that holds the question, and ChatGPT starts answering. The person presses the copy
  button, and Finch notices the answer on the clipboard. With Gemini and Claude the person also pastes the question (Ctrl+V). Finch does not read the page or press the button itself, because OpenAI's terms forbid
  programs to extract answers. The link works today without a login, but OpenAI does not document it. Codex was ruled out by the person.
  "... with chatgpt and gemini" opens both, and they take turns: the first writes the page, the next repairs what is wrong.
- VS Code, if it is on the PC, opens the page's folder when the work starts and shows the finished page at the end.
- `Assistant.cmd build a website about ...` starts with the task filled in. The plan still needs a yes.
- Nothing the AI writes can run or load: no scripts, nothing from outside. Links, emails and phone numbers it makes up are removed, and
  words it added are listed for the person to check.
- Practice is on made-up people. The exam is 8 made-up pages of kinds it never practised, all written by `gemma:7b`:

| Who picks the next request | Pieces right | Pages fully right | Requests a page | Tokens a page |
|---|---|---|---|---|
| RL, after 13 practice builds | 98% | 7 of 8 | 4.5 | 1,038 |
| Rule: whole page, then repair | 92% | 5 of 8 | 7.2 | 1,733 |
| The same rule, asking for colours only | 92% | 5 of 8 | 5.4 | 1,094 |

Eight pages is a small exam, so a difference of a page or two can be luck. In an earlier exam with softer checks all three got 98%, and the last
rule needed the fewest requests (5.1, against 5.5 for RL).

### Modern looks (`looks.py`, since 2026-12-30)

The first pages were rightly called ugly: plain boxes, no photos, old fonts. For Gemini, ChatGPT and Claude it now works differently:

- Finch writes the page itself, word for word, so an AI can no longer add wrong words. Photos in the site's folder are put in, with credits.
- The AI only designs the look, in one of six styles, with four open fonts from `fonts`. Edge measures the result on a phone and a computer:
  hidden, cut off or overlapping text, and the contrast with the real pixels behind each text, also on photos. The AI may repair it once.
  Finch's own modern look is the backup.
- RL learns which styles to try first (`looks.json`): a little from what Edge measured, and five times as much from the look the person picks.
  `python -m finch.websites.looks try <site> all huggingface` trains without any clicks. Measurements say whether a look works, not whether it is beautiful.
- The AIs are only used in the browser, as the person asked: no Codex, Claude or `agy` programs. Finch opens the question, the person presses the
  copy button, Finch does the rest. Pressing it for them is against the terms of ChatGPT and, for Gemini's chat pages, of Google (robots.txt).

- "... with hugging face" needs no clicks (`browser_ai.py`): Finch opens an AI's page on Hugging Face in a private Edge window with an empty
  profile, types, sends and reads by itself. The page's robots.txt allows programs. Of the six pages tried on 2026-12-30 only Step 3.7 Flash by
  StepFun answered. It has room for 2,048 tokens with its thinking, which is not enough for a layout and a design.
- So for such a small AI, Finch puts everything in its place (`PLACES` and `_start` in `looks.py`, written with Claude while building Finch), and the AI
  designs the rest in four small steps: five colours and a font, the headings, a card with its button, the end. `_design` leaves out every rule
  that would move things. Before this all designs looked alike: Finch's own rules were stronger than the AI's simple ones (they are weak now,
  with `:where()`), every style had the same top, and half of the answers came back empty.
- Training on 2026-12-30: six styles on three sites, 18 designs in 31 minutes without clicks. Edge found 15 of the 18 first tries clean, after
  checks were added for faults first seen by eye: holes in a row, an empty strip under a photo, a word broken in two, a menu that is
  too big, lines on top of each other, and a row to swipe that does not show there is more. One try per style and site says little about the styles.
- **Other kinds of sites (2026-12-30).** Three sites about Nepal prove little, so `looks.py` was also tried on random sites: other subjects, English, Nepali and German,
  1 to 8 parts, cards with, without and with some photos, long words, white, tiny and very wide photos. Each got a real earlier answer of the free AI. What broke was
  repaired at its cause: photos without words were shown as file names, the longest word did not fit, a card without a photo was an empty box, the fade was too light on a
  bright photo, the menu took five rows on a phone, Nepali lines touched. Text sizes belong to Finch, and Finch gives a text that is hard to read another colour by itself
  (`_readable`). Then 60 new random sites, used for no repair, all came out clean. Clean means readable and whole, not beautiful.
- **A real shop (2026-12-30).** The first page for a real shop was readable but not very useful, which no check had noticed. Since then: a phone number can be tapped (`target`; dates,
  years and amounts are left alone), words before an address name its button (`Order now https://...`), a link without words shows its site and not the English "More about", also because
  that stood on Nepali and German pages, prices stand out, the first button has a clear edge, and four or more short things share the rows on a phone (`data-short`).
- **Two exams with real places (2026-12-30).** Ten real places each, of ten kinds, with notes written as their owners write; Finch was frozen and the three things a visitor must be able to do
  were written down before building. First exam: 6 of 10. What failed: contacts inside a line ("Kathmandu: +977-1-4000001 (24/7)", two numbers in one line, a bare example.com), buttons that touched,
  big empty tiles without photos, a long sentence as a heading. After teaching those (`contacts`, `target`, the checks in `MEASURE`), ten other places: 10 of 10, with two small flaws, repaired since.
  Claude chose the places, wrote the notes and was the judge, so the owners of real sites may be stricter. The notes and pages are in `Finch sites/exam 2026-12-30`.
- For a kind of site Finch has never seen, the free AI has the first idea for the style (`advice`), if asking costs no clicks. RL starts by trusting it (`TRUST`), and the
  person's picks change how much. Of 24 answers in a test 21 could be used; without one, Finch goes by its own experience.
- Free pages can stop working at any time. Finch says so then, and does not switch to another AI by itself.

The first six looks of the Nepal landmarks site (2026-12-30) were still made and ranked through `agy`. That ranking was thrown away.

## Build notes

- **Folders (2026-12-31).** All files used to lie side by side in the main folder. Now the assistant is in `finch/` (`ai`, `apps`, `files`, `websites`),
  its tests in `tests/`, building and practice in `tools/`, and everything from before version 0.1 in `older/`, with its own tests. This document gives
  file names without the folder. `older/` keeps its old inner order, so its parts still find each other; only its voice comes from `finch/`.
- New file `assistant.py`, with a small approval window like Finch's existing panels. Portable's command box
  can open it once it works.
- Reuse the Windows reader in `older/Native/inspect_app.py`, `WinBoxes` in `older/Native/controls.py`, and the read and send
  code in `action_loop.WindowsActions`. Do not reuse `action_loop.Review`: it needs text recognition and stops
  whenever a window's contents change.
- Official `anthropic` Python package, model `claude-opus-5-6`, medium effort, Messages API with our own loop so
  every action passes the rules above. Managed Agents was considered: it adds a session charge and keeps
  history on the server until deleted, and the work happens on this PC anyway.
- Opus 5.6 requires 30-day data retention. Use prompt caching, keep the history append-only, handle refusals,
  and leave the server-side fallback model on.
- One function talks to the model, so another model can replace it.
- Packages go in `.venv` inside the project. No key is ever stored in the project.

## Order of work

1. Done: loop and safety rules, tested with a pretend Claude and pretend windows.
2. Done: real Windows control (`windows_apps.py`), pictures and recording, and the window with text, voice and
   approvals (`assistant_window.py`, opened by `Assistant.cmd`). Tested on a sample window.
   Left: the first real task with the real Claude, a short list in Notepad saved as a new file in Documents.
3. Done with a pretend planner: 39 kinds of practice task that score themselves, and the RL chooser.
   They also run as web pages in a private browser. The real Claude alone did 9 of 9, see "Claude on your own plan".
4. Have Claude give several suggestions per step, let the chooser pick, and keep it only if it beats Claude alone.
   Then ten real tasks. Target: 8 of 10 finished, and no risky action without approval.
5. Done: better voice. Whisper `small.en` runs on this PC and stops listening when you stop talking. On ten commands read
   aloud by Windows it got 9 exactly right, with or without background noise. The old Windows recogniser got none.
   Left: try it with your own voice and microphone. English only for now.
6. List the old features this replaces, and remove only the ones you agree to.

Tried on five real public websites in a private window, with a person planning: 7 of 7 small tasks finished, 3 or 4 LLM calls each.

Known limits today: writing in photos is read only in English letters. In Word files no new footnotes; in Excel files no rows inside pivot tables. No Word or Excel is on this PC, so
changed files were checked with openpyxl and by reading the parts, not in Word or Excel themselves. Very long pages take up to 25 seconds. Word's page
can be read but not typed in.

## Left to the builder

Window layout, wording, the exact risky-word list, and how controls are numbered for Claude.
