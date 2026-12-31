# Finch 0.1

An AI assistant for your Windows PC. Type or say a task, approve the plan, and Finch does it in your apps, on web pages and with your files.

> "In May we sold for 53000. Add it to sales.xlsx, the chart should show it too."

**The main idea: the AI only suggests steps. Finch checks every one against fixed rules before it does anything, and reads the result afterwards.**

**Why use it: fewer tokens for the same work.** In our test with ten small file tasks, Finch used **61% fewer tokens** and cost **30% less** than Claude alone, and both got everything right. It is a small test, and in one of the ten tasks Finch cost more: [see all numbers](#cost-with-finch-and-without).

[What it can do](#what-it-can-do) · [Start](#start) · [Architecture](#architecture) · [How a task runs](#how-a-task-runs) · [Safety](#safety-rules) · [Your data](#what-leaves-your-pc) · [The parts](#the-parts-in-detail) · [Tests](#tests-and-results) · [Cost](#cost-with-finch-and-without) · [Limits](#limits)

## What it can do

- **Apps:** open apps, press buttons, fill in fields, choose from lists
- **Web pages:** open, read and search them, fill in forms
- **Files:** find, read, write, move, copy, zip, delete and restore
- **Word and Excel:** make and change files without Microsoft Office, including rows in files with a chart, about 150 formulas, headers and footers
- **PDF and photos:** read the text (in photos, English letters only)
- **Voice:** speak a task in English
- **Websites:** build a one-page website

## Start

You need Windows and Python (tested with Windows 11 and Python 3.11).

1. Run `Setup.cmd` once. It installs the packages.
2. Run `Assistant.cmd`.
3. Choose an AI, see [The AI](#the-ai).

"Ask before every step" is on at first. Turn it off when you trust Finch with a task; risky steps still ask.

## Architecture

```mermaid
flowchart TB
    you(["You: type or speak"]) --> window["Window<br/>assistant_window.py, voice.py"]
    window --> session["Session: rules, approval, checks<br/>assistant.py"]
    session <-->|"what it sees / next steps"| ai["The AI<br/>Claude, Gemini, ChatGPT or Ollama<br/>providers.py, brain.py"]
    session -->|"asks before risky steps"| window
    session --> apps["Apps and web pages<br/>windows_apps.py"]
    session --> files["Files<br/>files.py"]
    files --> office["Word and Excel<br/>office.py, sums.py, show.py, sheets.py"]
    window -->|"build a website for ..."| builder["Website builder<br/>builder.py, looks.py"]
    apps --> windows[("Windows and Edge")]
    office --> disk[("Your folders")]
    files --> disk
    builder --> disk
```

| Layer | Job | It never |
|---|---|---|
| **Window** | takes the task, shows the plan and the questions, has the Stop button | decides what is allowed |
| **Session** | the centre: checks each step, asks you, carries it out, reads the result | trusts the AI or the text on the screen |
| **AI** | makes the plan and chooses the next steps | touches Windows or your files itself |
| **Hands** (apps, files) | do exactly one checked step at a time | act without the Session |

The AI has only seven tools: `propose_plan`, `look`, `act`, `open_app`, `open_page`, `files` and `finish`. There is no tool for running commands.

## How a task runs

```mermaid
sequenceDiagram
    actor You
    participant S as Finch (Session)
    participant AI
    participant PC as Apps and files
    You->>S: "Add May, 53000, to sales.xlsx"
    S->>AI: the task and the names of open apps
    AI->>S: a plan: apps, folders, steps, result
    S->>You: shows the plan
    You->>S: Start
    loop until the task is done
        S->>AI: what is in the approved app or folder
        AI->>S: the next steps
        S->>S: is each step allowed? is it risky?
        opt risky, or outside the plan
            S->>You: may I do this?
            You->>S: yes or no
        end
        S->>PC: one step
        PC->>S: what really changed
    end
    S->>You: what was done, and what was not
```

1. **Plan.** The AI first gets only your task, the time and the names of open apps, not what is inside them.
2. **Approve.** You see the apps, folders, steps and result. Nothing happens before you press Start.
3. **Look.** Finch reads the approved app as a numbered list, such as `12 button "Save"`. It uses the names of buttons and fields, not pictures.
4. **Act.** The AI answers with numbers from that list. Finch runs its steps one at a time.
5. **Check.** After each step Finch reads the window again. At the first surprise it drops the remaining steps, and the AI decides again with the new facts.
6. **Report.** Finch itself adds the steps you refused and the steps it could not confirm, so the AI cannot call them done.

Very simple tasks, such as "open Edge and then Gmail", need no AI at all.

## Safety rules

These are in the code of Finch, not in a request to the AI.

| Rule | How |
|---|---|
| You approve first | no app or folder is used before you accept the plan; others ask again |
| Risky steps ask again | send, delete, buy, pay, post, install and similar words, or when the AI marks a step as hard to undo |
| Passwords stay private | password fields are removed before the AI sees the list; password managers are blocked |
| Text is not an order | words on a web page or in a file cannot give Finch permission |
| No terminals | PowerShell, Command Prompt, the Run box and the registry editor are blocked |
| Files are protected | system, hidden, key and password files are refused; moving and copying never overwrite; deleted files, and the old version of a changed file, go to the Recycle Bin |
| It stops | when you press Stop, or after 2 failed steps in a row; after 40 steps or $0.50 it asks whether to go on |

The list of risky words is English and cannot know every case. For important work, keep "Ask before every step" on.

## What leaves your PC

| You use | What is sent |
|---|---|
| **Claude, Gemini, ChatGPT or another online AI** | your task, the text of approved apps and pages, and the files and folder lists Finch reads for it |
| **A model in Ollama** | nothing; it runs on your PC |
| **Voice** | nothing; the speech model runs on your PC and is downloaded once. Without it, Finch uses the speech recognition of Windows |
| **Website builder** | the details you wrote for the site, to the AI you chose (nothing with Ollama) |
| **Google Sheets**, only for formulas Finch does not know | only the cells that the formula uses, after you say yes each time |

API keys that you type are saved as readable text on your PC, in `.finch\providers.json` in your user folder. They are never part of this project.

## The parts in detail

### The AI

In "Auto", Finch takes the first one it finds:

1. an Anthropic key on this PC
2. a saved key for Claude, ChatGPT or Gemini
3. a model in Ollama on this PC, best `qwen3.5:9b`

To use Claude you need your own API key. The code also has a switch, off by default, for a developer's own Claude Code sign-in on their own PC. Anthropic does not allow apps to use the Claude plans of their users, so never pass Finch on with it switched on.

The online AIs get the tools above. The **offline brain** (`brain.py`) works in another way: the local model turns the task into small jobs, and for each step it names its best three choices. A small model of our own (`chooser.py`) then picks one. The same safety rules apply. It can use apps and web pages, but not files yet.

### Apps and web pages

`windows_apps.py` uses **Windows UI Automation**, the system that screen readers use. Finch finds a button by its name, so it still works when the window moves. It does not move the mouse. Web pages work the same way, through the browser window.

### Word and Excel

A Word or Excel file is a zip file with small text parts inside. Finch changes only the parts it must, so your design stays.

```mermaid
flowchart TB
    ask["Change asked"] --> edit["office.py<br/>changes only the parts it must"]
    edit --> sums["sums.py<br/>works out the formulas"]
    sums -->|"function not known"| sheets["sheets.py<br/>Google Sheets, if you say yes"]
    sums --> save["New file saved<br/>old one in the Recycle Bin"]
    sheets --> save
    save --> show["show.py<br/>shows it as a page in Edge"]
```

A result that Finch is not sure of is left empty for Excel to work out. It is never guessed.

### Website builder

1. You fill in a details file: name, texts, contacts, photos.
2. An AI writes the page, or only its look.
3. Finch cleans the answer: only known tags and your own links stay, and the page may not run scripts.
4. Edge opens it unseen, and Finch measures what is wrong, such as text that does not fit or is hard to read.
5. The small learning model decides what to ask the AI to repair.
6. What is still wrong at the end, Finch writes itself in a plain way, so there is always a finished page.

ChatGPT, Gemini and Claude can be used through their websites. There you press the copy button yourself, because their terms do not allow programs to read the answers.

### The learning part

`chooser.py` is a small **reinforcement learning** model. It practises on pretend apps (`practice.py`) and on copies of web pages (`practice_browser.py`), where a mistake costs nothing. It gets points for finished tasks and loses points for damage. What it learned is a readable table in `chooser.json`. It works only with the offline brain and the website builder. With an online AI, that AI chooses the steps.

### Files in this project

```
Setup.cmd, Assistant.cmd    start here
finch/                      the assistant
    assistant.py            the centre: rules, approval, checks
    assistant_window.py     the window
    ai/                     the AIs, the offline brain, the learning model
    apps/                   Windows apps, web pages, voice
    files/                  files, Word and Excel
    websites/               the website builder and its fonts
tests/                      tests of the assistant
tools/                      build Finch.exe, practice for the learning model, release check
docs/                       the design, with reasons and measurements
older/                      parts from before version 0.1, with their own tests
```

The older parts are a version for the phone, a browser extension and taught routines. The assistant does not need them; see `older/README.txt`.

More about the design, the reasons and all measurements: [design document](docs/superpowers/specs/2026-12-28-any-task-assistant-design.md).

## Tests and results

```
.venv\Scripts\python.exe -m unittest
```

Run the same command as `..\.venv\Scripts\python.exe -m unittest` in the folder `older` for the older parts.

There are more than 650 Python tests and 25 JavaScript test files. Some tests open Edge and small windows by themselves, so leave the keyboard alone while they run.

Finch also sat exams with everyday tasks it had not seen before, on a real PC with Claude as the AI:

| Exam | Right |
|---|---|
| Everyday tasks, before teaching | 4 of 10 |
| Everyday tasks, after teaching | 9 and 8 of 10 |
| New kinds of tasks, before and after teaching | 7, then 9 of 10 |
| Long jobs with many steps | 4 of 5 |
| Word and Excel files | 28 of 29 |

The exams are small. Claude wrote the tasks and was also the judge, so expect less in your own daily work.

### Cost: with Finch and without

Ten small file tasks, each done twice with Finch and twice by Claude alone (Claude Code with its own tools). Same model (Claude Opus 5.6), same files, same rules for "right". Measured on 2026-12-31.

| Average per task | Claude alone | With Finch | Difference |
|---|---|---|---|
| Tokens | 29,087 | 11,277 | **61% fewer** |
| Cost by the token | $0.058 | $0.041 | **30% less** |
| Time | 11 s | 9 s | |
| Right | 20 of 20 | 20 of 20 | the same |

| Task | Tokens alone | Tokens with Finch | Cost alone | Cost with Finch |
|---|---|---|---|---|
| Add a month to an Excel file with a chart | 36,220 | 15,058 | $0.094 | $0.044 |
| Correct an invoice in Excel | 29,400 | 9,558 | $0.057 | $0.027 |
| Who owes me the most? | 18,552 | 9,351 | $0.042 | $0.024 |
| Change one phone number among 400 customers | 29,692 | 23,850 | **$0.056** | $0.128 |
| Change date and time in a Word letter | 29,848 | 9,552 | $0.058 | $0.027 |
| Change and remove rows in a Word table | 33,474 | 9,525 | $0.076 | $0.027 |
| Make a new Word file | 28,233 | 4,682 | $0.054 | $0.014 |
| Rename ten photos | 28,839 | 10,523 | $0.053 | $0.044 |
| Add up sales for each shop | 28,814 | 10,695 | $0.049 | $0.041 |
| Join two guest lists | 27,798 | 9,978 | $0.044 | $0.032 |

- **Where Finch loses:** with a long table it sends the whole table to the AI, so that task cost more than twice as much.
- **Why tokens and cost differ:** most tokens of Claude alone are read again from its cache, which is cheap.
- **What this does not show:** web pages, other apps, long jobs, other AI tools, or the first task after a long break, when nothing is in the cache. Twenty runs for each side are few, and Claude wrote the tasks.

Repeat it on your own PC and plan: `python -m tools.compare_tokens run results 2`.

## Limits

- This is an early version. It can make mistakes, so check important results.
- Not tested yet: accounts such as Gmail, and the real Word and Excel programs.
- Tested mostly with Claude. The other AIs are less tested.
- Apps that hide their buttons from screen readers, such as games, do not work.
- The assistant is for Windows. The Mac, Linux and phone parts are experimental.

## Built with

Python and Tkinter, Windows UI Automation, Microsoft Edge, Claude, Ollama, Whisper (`faster-whisper`), `openpyxl`, `pypdf` and PyInstaller. The fonts for websites are under the SIL Open Font License, see `finch/websites/fonts/`.
