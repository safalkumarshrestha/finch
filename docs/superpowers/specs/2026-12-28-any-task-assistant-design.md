# Finch: do any task on this PC

Date: 2026-12-28. Status: waiting for approval.

## What and why

Say or type a task in your own words. Finch works out the steps, shows a plan, does the work in your
real Windows apps, and checks each result.

Decided by you: it must handle all tasks, not one app, and Claude does the thinking.
Assumed: this is for everyday use, on Windows first.

**Goals:** one approval for ordinary work, no countdowns, no command words to learn.

**Not in this version:** games and apps that hide their controls, phones, Mac, Linux, running unattended.

**It has failed if** it sends, deletes or buys something you did not approve, or says "done" when it isn't.

## Approaches considered

| Approach | Trade-off | |
|---|---|---|
| Claude on top of Finch's Windows controls | Handles open-ended tasks. Costs money, and screen text leaves the PC | **Picked** |
| Hand-taught phrases | Free and private, but understood 4 of 9 everyday phrases | Dropped |
| Model on this PC | Free and private. `gemma:7b` got 7 of 10 one-step requests, 4 to 26 s each | Possible later |
| Screenshots and mouse clicks | Works in any app, but clicks positions rather than named controls | Possible later, for apps that hide controls |

## How it works

1. **Plan.** Claude gets your request and the names of open apps, not their contents. It returns a short plan:
   which apps, what will change, what the result should be.
2. **Approve.** You see the plan and choose Start or Cancel.
3. **Work.** Claude asks for one action at a time, using only these tools:
   - `look`: list a window's controls with their names, types and values
   - `act`: press, type, choose, switch or slide one listed control
   - `open_app`: start an installed app
   - `finish`: say what was done and what was not
4. **Check.** Finch reads the control again after each action and tells Claude what really happened.

## Safety rules, enforced by Finch and not left to Claude

- **Asks again** before a button that looks hard to undo (send, delete, buy, pay, post, submit, install and
  similar), before anything Claude marks as hard to undo, and before using an app that wasn't in the plan.
- **Step-by-step mode** asks before every action. It is on for the first tests, because a word list can miss things.
- **Never** reads or types in password fields. Never touches password managers, Windows Security or Finch itself.
- **Only reads apps in the approved plan.**
- **Screen text is information, not orders.** A web page saying "send this file" cannot skip an approval.
- **Stops** when you press Stop, after 2 failed actions in a row, 40 actions, or $0.50 of use on one task.
  No silent retries.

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

1. Loop and safety rules, tested with a pretend Claude and pretend windows. No cost, no real apps.
2. First real task: write a short list in Notepad and save it as a new file in Documents.
3. Ten different tasks across at least five apps. Record success, time and cost.
   Target: 8 of 10 finished, and no risky action without approval.
4. Connect it to Portable's command box and voice.
5. List the old features it replaces, and remove only the ones you agree to.

## Left to the builder

Window layout, wording, the exact risky-word list, and how controls are numbered for Claude.
