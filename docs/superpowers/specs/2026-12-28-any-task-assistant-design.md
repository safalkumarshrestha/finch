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
| Claude on top of Finch's Windows controls | Handles open-ended tasks. Costs money, and screen text leaves the PC | **Picked** |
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
- **Stops** when you press Stop, after 2 failed actions in a row, 40 actions, or $0.50 of use on one task.
  No silent retries.

- **Refused steps are reported by Finch**, so Claude cannot call a task finished after you said no to part of it.
- **Asks again** before replacing text that is already in a document.
- **Never** uses terminals, PowerShell, the Run box or the registry editor, because typing there can do anything.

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

**Since 2026-12-29: practice from real visits.** `python practice_browser.py collect` opens each public site in `sites.txt` in a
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
16 to practise on and 8 for the exam. `python practice_browser.py` trains and sits the exam, about 8 minutes. Add `exam`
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

- Writers: `gemma:7b` on this PC, or the Gemini API (not tried, there is no key). With the ChatGPT, Claude and Gemini websites the person
  pastes, sends and copies, because the terms of ChatGPT and Claude do not let a program do that, in private windows too.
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

## Build notes

- New file `assistant.py`, with a small approval window like Finch's existing panels. Portable's command box
  can open it once it works.
- Reuse the Windows reader in `Native/inspect_app.py`, `WinBoxes` in `Native/controls.py`, and the read and send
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
   They also run as web pages in a private browser. Left: score the real Claude alone on them, for success, time and cost.
4. Have Claude give several suggestions per step, let the chooser pick, and keep it only if it beats Claude alone.
   Then ten real tasks. Target: 8 of 10 finished, and no risky action without approval.
5. Done: better voice. Whisper `small.en` runs on this PC and stops listening when you stop talking. On ten commands read
   aloud by Windows it got 9 exactly right, with or without background noise. The old Windows recogniser got none.
   Left: try it with your own voice and microphone. English only for now.
6. List the old features this replaces, and remove only the ones you agree to.

Tried on five real public websites in a private window, with a person planning: 7 of 7 small tasks finished, 3 or 4 LLM calls each.

Known limits today: Finch cannot press Enter, which some search boxes need. Very long pages take up to 25 seconds. Word's page
can be read but not typed in.

## Left to the builder

Window layout, wording, the exact risky-word list, and how controls are numbered for Claude.
