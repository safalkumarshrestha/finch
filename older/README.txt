FINCH 0.1   |   An assistant for your Windows PC

THE ASSISTANT
Type or say a task, approve the plan, and Finch does it: in Windows apps,
on web pages, and with your files, including PDF, Word and Excel. It can
also build a one-page website. Run Setup.cmd once, then Assistant.cmd.
It needs a brain: Claude (your own plan or key), another AI with your own
key, or a model in Ollama on this PC. Risky steps always ask first.
README.md in the main folder explains how it works, its rules and limits.

WHERE THE FILES ARE
The assistant, Setup.cmd and Assistant.cmd are in the main folder, one
level up. Everything described below is in this folder, "older". Run its
commands from here. Setup.cmd makes one .venv for both, in the main folder.

ABOUT THE VERSION NUMBER
Numbering started again at 0.1 on 2026-12-31. The headings below with
higher numbers, up to 3.35, describe the parts Finch had before that.

PREDICT SIDE EFFECTS BEFORE ACTING   /   3.35
Windows desktop preview. Say or type "Desktop settings world on" and
confirm. Use "Desktop settings world" for status. Append off to pause
or reset to erase transition estimates and disable learning.
Try "Desktop settings task set Volume to 55 and set Language to French"
on a non-sensitive test panel. Check the predicted order in the prompt.
This feature is independent of strategy learning. Each step still needs
approval. Use then to force a particular order.

During reviewed tasks Finch compares the accessible values of requested
sliders, dropdowns and switches around each action. It learns how often
changing one coincides with changes to another. If an earlier monitored
goal changes, execution stops. Check the actual state before requesting
a new task. There is no automatic retry, repair or undo.
On later runs Finch compares up to 120 permutations of currently ready
independent goals. It estimates how many finished targets might change,
discounting sparse observations. Strategy preferences break ties. This
model predicts possible interference, not the resulting values. It does
not predict new screens, navigation, text edits or button effects.
It cannot distinguish incidental changes from causal effects. App panels
with identical control roles and names share estimates. Unknown pairs
have no penalty. No order guarantees success.

The local ~/.finch/task-transitions.sqlite3 file stores up to 512 hashed
application and control pairs with counts and change rates, excluding
raw labels and field values. Hashes are not encryption. Use one controller
at a time. The Qt test simulates a language selection resetting volume,
reloads saved estimates and checks both final settings on the next task.
Live Windows execution remains unverified.

COMPOSE A NEW TASK FROM LEARNED STEPS   /   3.34
Windows desktop preview. First use practice as described below to save
two successful tasks in the same app. Example commands for a test panel
    Desktop settings practice set Language to English and set Volume to 60 then turn Notifications on
    Desktop settings practice set Project title to Atlas and set Volume to 42
Use a new name for each and confirm the actual steps. Then try
    Desktop settings compose Project title to Ready then Language to French
Review the plan and its sources, then approve each step individually.
This request changes only Project title and Language. Finch takes each
operation from an approved template and all values from your new request.
Use the actual control labels shown at save time. Names ignore letter case.

Request two to five distinct controls with fresh values. Use and for
independent goals and then to require an order. If a step follows an
earlier group in a saved template, that source is eligible only if all
those earlier targets are requested too. Finch combines the order rules
of eligible sources and stops on cycles, missing targets or conflicting
control types. The preview lists one eligible source per target.
No buttons, automatic additions, cross-app actions or silent retries.
All steps run in one window. Earlier changes can remain after a stop.
The integration test uses a Qt panel and simulated approval. Windows
execution has not been tested on a live desktop.

LEARN A TASK FROM A SUCCESSFUL RUN   /   3.33
Windows desktop preview. Install the verified task dependencies below.
Use non-sensitive test data. Say or type this command on one line
    Desktop settings practice set Language to English and set Volume to 60 then turn Notifications on
Review each action and return to the same panel when prompted. After
completion, enter a name such as prepare team meeting. Check the actual
order of the steps before confirming storage. If the order shown is
Language, Volume, Notifications, try
    Desktop settings recall team meeting with French and 55 and off
Supply fresh values in the saved order. They cannot contain the separate
words and, then or to. The predicted plan is shown for review. Each step
still requires approval. Independent steps may be reordered by strategy
learning. Use then during practice when a specific order matters.
Use "Desktop settings recall reset" to erase all saved task templates.

Up to 32 completed templates share ~/.finch/learned-tasks.json. It stores
a hashed application identity, task names, action types, control labels
and ordering groups. Names and labels are plain text. Entered field values
are excluded. Buttons, partial runs and entirely unchanged tasks are
ineligible. The normal task command does not save templates.

Use two to six distinct English words for a name. A 24-unit neural network
trains locally on demand from this app's templates. Six outputs predict
up to five steps and a stop token. Word order is ignored. A name can omit
one word if at least two remain and the match is unique. Full names take
priority. An uncertain prediction or disagreement with the saved template
stops recall. This recognizes previously learned tasks only. It cannot
invent a plan for a new goal. Tested in Qt with simulated approval.
The live Windows adapter remains unverified.

LEARN SUBGOAL ORDER   /   3.32
Say or type "Desktop settings strategy on" and confirm. Off by default.
To check status use "Desktop settings strategy". Append off to pause or
reset to clear scores and pause. Use one controller at a time.
Try the task below. After a successful run, ask for different values
with the same independent control types in reverse order. Learned order
appears in the step review when Finch changes the proposed order.

The upper policy chooses among currently available action types in an
independent group. The lower controller resolves each goal and verifies
one action using the existing optional timing policy. Each step still
needs approval. Grouping uses the command grammar. Then is a strict
boundary, buttons remain last and equal scores preserve request order.
Only independent goals belong together with and.

The upper policy estimates discounted returns from completed groups
(+1) and stable timeouts (-1) with a 0.9 discount per attempted step.
Skipped actions, cancellations and uncertain outcomes add no samples.
A timeout never causes automatic replay. Scoring is greedy and can favor
the first strategy that worked. It does not prove an order is optimal.
Finch uses local estimates first and weaker shared scores for unseen
app/action combinations. It transfers an ordering preference, never a
window reference or value. Tasks still operate in one window.
The local ~/.finch/task-strategies.sqlite3 file stores up to 512 hashed
contexts with sample counts and return estimates. Hashes are not encryption.
Evaluation includes a second Qt task after loading saved scores and a
simulated transfer between apps with different labels, IDs and values.

MULTI-STEP FORM TASKS   /   3.31
Windows desktop preview. Use the verified form dependencies below.
Say or type this example as one line
    Desktop settings task set Language to English and set Volume to 60 then turn Notifications on
Use two to five distinct controls within a single non-sensitive window.
Set chooses an edit, selection, slider adjustment or switch based on the
accessible role. Use turn LABEL on or off for switches. Explicit commands
from the next section also work. A button must be last with a named result.
Use and for independent goals. An unavailable goal can wait while Finch
handles another available one in that group. Then enforces order between
groups. Reserve and, then and to as separators. Avoid conditions or
negation. Only this limited English grammar is supported.

Confirm inspection and focus the target within five seconds. Check each
proposed action and return to the same window within five seconds of
approving it. Finch reads the controls again for each step. It may replan
once after a preflight failure, with fresh approval. An uncertain action
stops the task without resending input. There is no undo. Earlier changes
remain on cancellation or failure. Each result is checked at its own step.
Later steps can change prior results. Test with disposable data only.
The integration test uses a Qt panel and simulated approval. The live
Windows adapter has not been verified.

VERIFIED FORM ACTIONS   /   3.30
Windows desktop preview. Use the same dependencies as verified switches.
Say or type one command at a time. Example requests for the test panel
    Desktop settings verified edit Project title to Atlas
    Desktop settings verified select Language to French
    Desktop settings verified adjust Volume to 42
    Desktop settings verified press Apply expect Project title to Ready

Confirm local inspection and focus a non-sensitive panel within five
seconds. Inspect the app, action and expected result. After approval
return to that window within five seconds. Approval expires in 90 seconds.
Only use disposable test data. Never put secrets in the command. Screens,
UI labels and values are read locally. A button can have irreversible
effects. Only use buttons whose effects you know and intend.

Requires stable Windows UI Automation identities. Text input replaces a
whole single-line value. Dropdowns must expose a current selection and
a unique exact accessible option without expanding. Sliders use native
numeric units. A button requires an existing named text field in the
same panel and an exact expected value. If the result already exists,
the action is skipped. Each review allows at most one input. Finch
checks the expected accessible value, changed pixels in its region and
the target identity and label. Pixel changes alone cannot prove the
result. Unstable panels, animation or caret blinking can interrupt it.
Inspect failures manually before requesting another review. No retries
or undo. Optional timing learning changes only the read schedule.

The four actions were tested with simulated approval on an offscreen
Qt panel. Run python evaluate_widgets.py to reproduce. Live Windows
execution remains unverified. The propose and screenshot modes stay
read-only.

VERIFIED SWITCH ACTION   /   3.29
Windows desktop preview. Install the Windows dependencies, widget
dependencies and English Tesseract as described below. Say or type
"Desktop settings verified on Notifications" or use off. Substitute the
accessible switch label or an approved personal equivalent. Confirm local
inspection and focus a non-sensitive window within five seconds. Check
the app, window, requested label, actual label and intended state. After
approval return to the target within five seconds. Approval expires at
90 seconds. The propose command and screenshot CLI are still read-only.

Only a horizontal switch with a light thumb on the right for on and
left for off is supported. The app must expose a separate, visible,
enabled Windows UI Automation CheckBox with a stable runtime ID and
Toggle pattern, with the label to its left. The full window is captured.
Changing content, overlays or incompatible display scaling can stop a run.
Do not use this with private data or settings with consequential effects.

The agent rechecks the whole frame, labels, identity and state, skips
already correct states and sends at most one UI Automation Toggle call.
It waits for the accessible state and allows up to five additional reads
for animation before rechecking the visual and accessible target.
If verification fails the setting may have changed. Inspect it before
starting another review. There is no automatic retry or rollback.
Enable Learn verification timing to adapt the read schedule locally.
Verified transitions and stable timeouts update timing costs. No-ops
and focus interruptions earn no reward. This does not change permission
or which action is selected.

Run python evaluate_widgets.py with PyQt5 and the vision dependencies
to test on/off and no-op behavior on an offscreen switch with simulated
approval. The Windows adapter has not been tested on live hardware.

CHECK AN ACTION AGAINST THREE SOURCES   /   3.28
Install Tesseract with English language data and put it on PATH. From
the extracted Finch folder run
    python -m pip install -r requirements-widgets.txt
    python vision.py example-panel/panel.png --propose "open Language" --accessibility example-panel/controls.json
This returns a read-only proposal for the Language dropdown. Also try
"press Apply", "edit Project title", "adjust Volume" and "toggle Notifications".
To try a saved correction, teach Alerts equals Notifications using the
meaning command below and request "toggle Alerts".

The detector estimates the role and position. The requested verb fixes
the role. OCR reads button text inside a button, or a label to the left
of other controls. The accessible name must match visible text, ignoring
case and extra spaces. Only the request can use a saved equivalent label.
A missing, disabled, hidden, overlapping or conflicting target can stop
the proposal. No clicks, text entry or other input are sent. OCR processes
the entire screenshot locally. Only use non-sensitive windows.

To supply your own paired input, follow example-panel/controls.json.
Use screenshot pixel coordinates [left, top, width, height] and roles
button, text_field, dropdown, slider or toggle. Use actual accessibility
labels and omit field contents. size is [width,height]. rgb_sha256 is
the SHA-256 digest of the decoded RGB bytes in row order. This detects
accidental screenshot mismatches. It cannot authenticate a supplied list.
The bundled fixture uses Qt accessible names, assigned roles and widget
geometry. Rebuild it with python evaluate_widgets.py --example and PyQt5.

Windows desktop preview requires the Windows dependencies as well.
Say or type "Desktop settings propose open Language", approve local
inspection, then focus a non-sensitive panel within five seconds.
Finch checks the focused client image and Windows UI Automation inventory
twice. Even a blinking caret can interrupt it. This adapter is untested
on a live Windows desktop. There is no live proposal adapter for other
systems yet. The paired-file command works independently.

FIND CONTROLS IN A SCREENSHOT   /   3.27
From the extracted Finch folder run
    python -m pip install -r requirements-widgets.txt
    python vision.py screenshot.png --controls
Use an opaque screenshot within the limits below. This read-only local
mode finds candidate buttons, text fields, dropdowns, horizontal sliders
and toggle switches without OCR or accessibility data. It sends no input.
The previous exact-label checkbox command remains separate.

The JSON controls list gives role, box [left, top, width, height] in image
pixels and a model score. Scores are uncalibrated. Skipped counts discarded
regions, including text and noise. No field contents are extracted.
Use clean close-ups with distinct edges and space between controls. The
detector can miss low-contrast or borderless widgets, split controls or
confuse decorative graphics with controls. It cannot determine values,
enabled state, or what a click would do. Do not automate clicks from boxes.

Connected pixel edges locate regions. A 7,902-parameter network uses
brightness, edge and geometry features to assign a role or reject a crop.
Slider predictions also need evidence of a horizontal track. The training
script uses 4,800 synthetic crops and overwrites widget_weights.npz.
Run python train_widgets.py only in a separate copy to retrain. Install
DejaVu Sans for comparable rendering. The 1,200 synthetic test crops
measure classification before the extra track check. Run python
evaluate_widgets.py with PyQt5 to test the full command on an offscreen
Qt panel with a custom-painted switch at two scales. These limited tests
do not establish performance across arbitrary apps.

NEURAL CHECKBOX VERIFICATION   /   3.26
From the extracted Finch folder, run this read-only local check
    python vision.py screenshot.png "Underline"
Substitute an exact English label and an opaque PNG, BMP or JPEG screenshot
up to 4096 pixels per side and four million total pixels. Install Pillow,
Node.js and Tesseract with English data. Output gives the estimated state,
center and size in image pixels. This command cannot click or change a window.

For reviewed live Windows use, try "Desktop settings pixel on Underline".
The Python screenshot and live paths use OCR and square detection first.
A 1,251-parameter network reads a 10 by 10 sample of the checkbox interior
and estimates empty, marked or uncertain. A score below 0.95 or disagreement
with the geometric state check stops the action. Scores are uncalibrated.
Check the crop yourself. After a click an uncertain result stops verification
without retrying. This does not add support for arbitrary controls, themes or
non-Windows live pixel actions. The browser image viewer is unchanged.

Runtime inference uses bundled weights with standard Python. To retrain on
6,000 generated samples in a separate copy, install NumPy and run
    python train_pixels.py
This replaces pixel_weights.json and reports a separate 2,000-sample
synthetic diagnostic. It does not estimate accuracy on arbitrary desktops.
The Qt tests used offscreen dialogs with simulated approval.

PERSONAL LABEL CORRECTIONS   /   3.25
Say or type "Desktop settings meaning Scale bar equals Distance ruler".
Review the labels and confirm. If you have a saved routine called Scale,
use "Desktop settings transfer Scale" in a different app. A source label
Show scale bar can now match Display the distance ruler. Check both
meanings before approving. Learning a pair itself performs no UI action.

To block a wrong model suggestion, use
"Desktop settings meaning Legend differs from Color key".
To undo this correction use
"Desktop settings meaning forget Legend differs from Color key".
Use "Desktop settings meaning" to inspect all pairs and append reset to
clear them. Reversing a pair has the same effect. A new correction for
the same pair replaces the previous one after review. Forget a pair
before reusing one of its labels in another positive pair.

Up to 32 pairs are stored in plain text in ~/.finch/label-meanings.json.
Use non-sensitive labels. Changes apply across applications, separately
from plan learning. Choose positive English labels of one to four words
with ASCII letters and spaces. Show, display, use or enable followed by
optional the can precede a label. Punctuation and negation are unsupported.
Each positive pair trains its own six-unit neural classifier from the
two labels and shorter fragments. It rebuilds locally from stored examples.
A vocabulary and order check restricts suggestions to taught wording and
supported prefixes. New synonyms require explicit teaching. The original
model remains fixed. Negative corrections suppress model matches. Exact
matches and the original Show/Display equivalence still work. Multiple
possible targets stop transfer. The tests use simulated focus and approval.

LOCAL CHECKBOX LABEL MATCHING   /   3.24
The transfer command now also checks a small English vocabulary for
similar meanings. With a saved routine named Learned on Show legend,
try "Desktop settings transfer Learned on Show legend" in another app
with a checkbox called Display the color key. Check the proposed
meaning, route and state before approving. The model can be wrong.
If exact and predicted matches coexist, Finch stops for ambiguity.

A 696-parameter neural network trains in memory on first transfer from
50 example labels plus negative examples and alternate wording. It has
12 hidden units and 11 outputs including a rejection class. There are
ten categories covering legends, grids, tips, line numbers, sidebars,
status bars, toolbars, word wrap, dark mode and spell checking.
Vocabulary and phrase checks restrict matching. Both labels must score
at least 0.90 for the same category. Scores are not calibrated probabilities.
Literal matching and the Show/Display rule still work outside this vocabulary.
Run python evaluate_matching.py for the small hand-written diagnostic.
No network service, uploaded text or saved user training data is required.

TRANSFER A CHECKBOX TO ANOTHER APP   /   3.23
After saving a routine named Learned on Show legend, say or type
"Desktop settings transfer Learned on Show legend". Substitute your
actual routine name. Focus the destination settings window within five
seconds. Confirm the search and follow the prompts to restore focus.
Review the source and destination labels, app names, navigation steps
and proposed state before applying. Search can activate tabs and expand
tree rows. Use non-sensitive windows. Approved changes can remain if
execution stops partway. A verified change can be saved as a new routine.

The source must end in a single checkbox with only optional tab or tree
navigation before it. Finch carries over the label and requested state,
discovers the destination route and uses its own control IDs. Literal matching
ignores case and repeated spaces and allows Show and Display as alternate
first words. Read both labels carefully. Similar wording can have different
effects. Zero matches or multiple matches within the search stop transfer.
The search is limited to accessible controls, six tabs and sixteen tree
expansions. This does not infer arbitrary app semantics.
The included test transfers Show legend in a chart dialog to Display the color key
under Layers in a separate map preferences test app with simulated focus.

LEARN SEPARATE ROUTINES FROM DISCOVERY   /   3.22
In the desktop launcher, say or type
"Desktop settings discover on Show grid and off Show totals".
Use a non-sensitive window with matching checkboxes. Follow the focus
prompts. Review the search and the proposed changes. Once the entire
plan succeeds, Finch offers a separate routine for each checkbox it
changed and verified. Approve the batch to save. Cancel leaves the
settings as applied and keeps the sequence available for manual saving.
Use Clear sequence if you want to discard that draft.

To reuse just one saved change, try "Desktop settings plan off Show totals".
Review before running. Each routine retains the path through tabs and
expandable sections and checks it during replay. Use the same starting
context. A moved or renamed control can require another discovery.
This also works with the English requests that use discovery. No
background monitoring or plan learning switch is required. Failed or
interrupted plans, unchanged settings and duplicate routes add nothing.
The local ~/.finch/controls.json stores app identities, control names,
IDs and target states in plain text. Review labels before saving. Use
the routine picker to delete individual skills. Use one controller at
a time. Evaluation used offscreen widgets and simulated save approval.

LEARNING FROM REVIEWED WINDOW QUEUES   /   3.21
Say or type "Desktop settings learning on" and confirm. Off by default.
Run an approved queue. After a successful run, rate each window with a
verified change. Yes adds a success, No adds a failure and Cancel skips it.
No does not undo actions. A verification timeout with stable focus and app
adds a failure automatically. Interrupted runs earn no positive ratings.
Use "Desktop settings learning" to see status. Append off to pause and
ignore scores, or reset to clear scores and disable learning.

The goal and interpret planners use a greedy contextual bandit to break
ties after window count, action cost, skill count and title binding.
Each saved application and action sequence has a score of (wins - losses)
divided by (wins + losses + 4). Counts halve before the next update at 32
observations. Up to 512 distinct routes retain separate histories. At
capacity new routes remain neutral. Named chains keep their explicit order.
Scores never relax ambiguity checks, change saved skills or skip review.
The local ~/.finch/plan-history.json stores hashes and counts. Matching
routes share feedback across titles. Hashes are not encryption. Use one
desktop controller at a time to avoid concurrent history updates.
The two-process test uses simulated focus and ratings.

LOCAL SETTING INTENT MODEL   /   3.20
With the two saved routines and open windows described below, say or type
"Desktop settings interpret make Underline active and keep the legend visible".
Review the interpreted states, bind the windows and approve as described below.
Use two to four checkbox goals across at least two applications. Separate
clauses with "and" or "then". Use saved control labels. A unique label
starting with Show can also be named without Show.
The local 512-weight logistic model learns English on/off wording from
examples. Rules reject unknown action words and conflicting signals.
This covers limited vocabulary and may misinterpret a request. Check each
proposed state. The existing "goal" command still works.
To teach wording, try "Desktop settings wording on light up" and confirm.
Then try "Desktop settings interpret light up Underline and keep legend visible".
Use off for negative examples. Omit target names. Up to 64 examples are stored
in plain text in ~/.finch/setting-phrases.json. Avoid sensitive information.
"Desktop settings wording reset" clears the personal examples.
This feature was exercised with simulated focus and a mock voice transcript.

CHOOSE SKILLS FROM A REQUESTED RESULT   /   3.19
Save desktop routines or window workflows for at least two apps.
For example, save a routine that checks Underline in an editor and a
second that checks Show legend in a chart tool. Open both windows.
Say or type "Desktop settings goal enable Underline and show the legend".
In Describe goals omit "Desktop settings". No skill names are needed.
Review the suggested actions, focus each window when prompted, then
check the bound titles and approve the complete plan. Focus the first
window within five seconds. Changes already made remain if interrupted.

Specify two to four distinct checkbox labels and desired states.
Use "enable X" or "disable X" for the literal label X. "Show X"
and "hide X" target a checkbox named Show X. Use "then" to keep
order or "and" to allow grouping. Finch looks for complete combinations
of saved skills with no extra checkbox changes. Navigation may select
tabs or expand tree rows. Verify these actions in the preview.
The planner prefers fewer windows, then fewer actions and skills.
If targets conflict, specify a named chain instead. For a single
window use discover. This planner does not infer arbitrary goals,
launch apps, or operate form, browser or mobile workflows.

Up to four windows and sixteen actions are supported. Untitled
routine bindings require separate applications. Multiple windows of
one app need distinct saved titles. The plan search stops after 4096
candidate checks. See chain-results.json for the two-process test
with simulated focus and approvals. Native switching is unverified.

COMBINE DESKTOP SKILLS   /   3.18
Open the target windows. Use the desktop launcher and type or say
"Desktop settings chain routine Format then routine Plot".
Replace Format and Plot with saved desktop routine names. A routine
may itself be a saved sequence. To include a saved window workflow,
try "Desktop settings chain routine Format then workflow Review".
In Describe goals omit "Desktop settings". Use exact names without
the connector word "then". Names are matched ignoring case.

Review the expanded actions, then focus each requested window within
five seconds. A saved workflow requires the original window titles.
Each entry needs a separate titled window. Review all bound titles,
applications and actions before running. After approval return to
the first target. Finch requests focus for later windows in order.
Cancel the final review to retain the bound queue for Save workflow,
Review window queue or Clear queue. A saved workflow stores titles,
app identifiers and actions locally and must be rebound on later use.

Limits are two to four named skills, four expanded windows and sixteen
goals. Settings routines and window workflows only. Forms, browsers
and arbitrary commands are excluded. The chain checks visible control
states at the start of each bound window. A mismatch stops the chain.
Completed changes stay applied. Inspect them before a fresh attempt.
Windows must already be open. Focus changes may trigger app behavior.

Run /usr/bin/python3 evaluate_chain.py with PyQt5 on Linux to check
two cooperating offscreen processes, including a changed second window.
Focus is simulated. See chain-results.json. Real cross-application
focus and permissions still need physical desktop tests.

PREDICT THE NEXT SAVED FORM   /   3.17
Experimental Windows feature. Use the form setup below. Save at least
two forms in the same app. Type or say "Desktop settings form
prediction on" and confirm. This option is separate from discovery.
Only completed saved-form runs count. There is no background recorder.

For example, run "Desktop settings use form Query" followed by
"Desktop settings use form Category" twice. On the next completed
Query, Finch can suggest Category. Yes opens prompts for fresh values.
No mutes that particular pair. Cancel skips once. All capture and action
approvals remain in place. Check that the intended form is open.

A transition counts between successive verified saved forms in the
same application, up to 30 minutes apart. The most frequent next form
must be different, have two or more observations and account for at
least two-thirds of transitions to current templates. This is a local
frequency rule. It does not inspect arbitrary user activity.

Use "Desktop settings form prediction off" to pause and break the
sequence. "Desktop settings form prediction reset" also clears counts
and dismissals. Neither command deletes saved forms. The file
~/.finch/form-predictions.sqlite3 holds the opt-in flag, up to 512
hashed pattern pairs with counts and mute flags, and the last form
hash and completion time. Hashes are pseudonymous. No input values
are written to this database. Editing a template changes its key.
The Qt test reloads the predictor between runs with simulated approval.
Windows operation remains unverified on a physical device.

REPEATED FORM SUGGESTIONS   /   3.16
Use the experimental Windows setup below. Discovery starts off.
Say or type "Desktop settings form discovery on" and confirm. Run
a normal form command twice, for example with different public
search terms. Each action still needs review. Start with empty text
fields and use a stable button result, if any.

After two verified completions, Finch offers a template for the
same application path, ordered labels, input types and optional
button and result. Only explicit multi-step form commands count.
No passive monitoring. Teaching, saved-form replay, cancelled jobs,
partial runs and failed verification do not count. The feature
recognizes repeated structure and does not infer a task from clicks.

Check the proposal. Yes asks for a new name. No mutes that pattern.
Cancel defers the prompt. Saved matches are skipped. Replay with
"Desktop settings use form Search" if you chose Search as the name.
The command "Desktop settings form discovery off" pauses counting.
"Desktop settings form discovery reset" clears counts and dismissals
and turns discovery off. Saved forms are managed separately.

The local database ~/.finch/form-discovery.sqlite3 stores the opt-in
flag and up to 256 hashed pattern keys with counts and mute flags.
Hashes are pseudonymous. Discovery excludes text and dropdown input
values. Saved templates contain the application path, labels and
optional button and expected result in plain text. Use non-sensitive
commands only. Voice services and command history can retain inputs.

TEACH AND REUSE A FORM   /   3.15
Experimental Windows feature. Use the desktop setup below. Choose a
non-sensitive, clearly labelled form. Begin with empty text inputs.

1. Type or say "Desktop settings teach form Search". Confirm the
   capture and switch to the form within five seconds. Wait for the
   demonstration prompt. Switch back to your form, fill the fields
   and change the dropdowns you want to teach. Do not submit.
2. Return to the demonstration prompt. Choose OK and focus the same
   form within five seconds. Keep its title, layout and size stable.
3. Leave the optional final step blank or enter "press Preview expect
   Ready". Button actions cannot be inferred from the snapshots.
   Review the inferred top-to-bottom, left-to-right order before saving.
4. Open a blank form in the same application. Request "Desktop settings
   use form Search". Enter a new value for each field. Values are used
   literally. Each target still needs a separate review and approval.
5. "Desktop settings forget form Search" deletes the saved template
   after confirmation. Use one desktop routines panel at a time.

The two snapshots use local OCR and compare text occupancy and dropdown
selection indices. The template saves the name, application path,
field labels, control types, order and optional button and result labels
in plain text at ~/.finch/form-templates.json. It excludes example
field values, selection indices, screenshots and window handles.
Review labels for unintended private information. Command history may
retain the form name. Never use passwords or private data. Only changes
between snapshots are learned. Each input needs a unique label on the
left. The limit is four steps including any final button.

Tested with a resized offscreen Qt form and simulated approvals. The
native Windows implementation still requires Windows testing.

REVIEWED FORM WORKFLOWS   /   3.14
Experimental Windows desktop feature. Run Setup.cmd and install
Tesseract with English data. Use Portable.cmd. Start with a harmless
local form in one stable, unobstructed window. Type the following
on one line, substituting real labels, options and results.

Desktop settings form fill Query with Mars then choose Author for Category then press Preview expect Ready

Use one to four steps separated by "then". You may also say the
request if browser speech is available. In Describe goals omit
"Desktop settings". Never include credentials or private information.
Speech processing or command history can expose request text.

Confirm local screen capture and focus the form within five seconds.
Review the blue rectangle and action for each step. Approve only if
correct. Return to the form within five seconds of each approval.
Every step gets a fresh capture. A failure stops the workflow without
retrying. Actions can immediately change data or trigger external
effects. No undo. Check actual state if interrupted.

Supported Windows controls are standard single-line empty Edit
fields without password or read-only style, noneditable ComboBox
lists with one exact option, and standard push buttons. Text labels
must appear on the left on the same row. Each label must be a unique
OCR line. Only the last step may press a button. Specify a unique
result line that will appear in the same window after the press.
A newly detected line is visual evidence only. It cannot prove an
external operation succeeded. The detector combines OCR with native
control geometry and native value checks. It may miss custom layouts.
The offscreen Qt benchmark uses a synthetic form with real widgets
and simulated approvals. The Win32 adapter needs real-device testing.

REVIEWED LIVE CHECKBOX   /   3.13
Experimental Windows desktop adapter. Run Setup.cmd for Python
dependencies including Pillow. Install Node.js 20+ on PATH and
Tesseract with English data. Open Portable.cmd. Use an unobstructed,
non-sensitive window with a stable title and a standard Win32
auto-checkbox. Start with a harmless setting. Each return to the
target has a five-second countdown.

Type or say "Desktop settings pixel on Underline" or use "pixel off
Underline" in Describe goals. Substitute the full English label.
Confirm local capture and switch to the target. Check the window
title, process, blue outline and proposed state. Cancel if unsure.
Use Recheck and apply once and switch back. Approval expires after
90 seconds. If a check fails, inspect the actual state yourself.
A click may trigger other immediate changes. There is no undo.

The local process captures the visible client rectangle, potentially
including overlays, up to four million pixels. Do not use with private
content. Tesseract and Node process pixels in memory. Finch rechecks
focus, identity, geometry, control handle, image patch and estimated
state before sending a single BM_CLICK to an enabled BS_AUTOCHECKBOX.
No global cursor click. The result is estimated again from new pixels.
Uncertain, duplicate or changed detections should stop the run.
Detection can still be wrong. Dynamic content, theme and scaling can
interfere. Browser controls, custom widgets and other operating systems
are unsupported for this live command. Uploaded images remain read-only.

The offscreen test below uses the shared review logic, simulated
approval and Qt mouse events. The Windows capture and message adapter
still requires testing on a real Windows desktop.

CHECKBOXES FROM SCREENSHOTS   /   3.12
Start the desktop launcher with Tesseract and English data installed.
Open Screen comparison. Load a non-sensitive screenshot using Before
or Capture one frame. Optionally load a second screenshot using After.
Choose Read text locally and approve local OCR. Type the full label
such as Underline and choose Locate checkbox. Look for a blue square
on the latest image. Clear images when finished.

Finch estimates empty, marked or uncertain from the pixels beside a
recognized label. With two images it looks for the label independently
in each. Coordinates refer to processed image pixels. The detector
does not send clicks and does not require an accessibility snapshot.
Check the outline and state manually. It assumes English text to the
right of a small square with a contrasting border. Custom styles,
compression, scaling, missed duplicates, icons, partial marks or
OCR errors can cause misses and incorrect estimates.

On Linux with PyQt5, QGIS, Node and Tesseract, run
/usr/bin/python3 evaluate_gui.py --pixels
The eight pixel checks use two QFontDialog labels in both states
at original and doubled image size. Widget geometry and state are
used only for scoring. These are offscreen tests of one dialog style.

ENGLISH CHECKBOX REQUESTS   /   3.11
Start the desktop launcher. Type a request or press the microphone
button and say it. Finch is a command prefix, not a wake word.
Try "Finch, could you hide tips after showing the grid?" in a window
with the checkboxes Show grid and Show tips. The proposed order is
Show grid on, followed by Show tips off. Confirm the request and
focus that window within five seconds. Check the interpreted goals
before approving discovery. Review the discovered steps separately.
Each prompt to return to the window allows five seconds.

Use "show X" or "hide X" for a checkbox labelled Show X.
Use "enable X", "disable X", "check X", "uncheck X", "turn X on",
"switch off X" or "set X to on" for the literal label X. Literal matching
ignores case. Optional leading "the" is removed. If a label contains
reserved words, use Scan window for manual selection instead.
Use "and" for grouping or "then" for order, up to four settings.
Use "before" or "after" for two goals. Mixed connectors, negation,
alternatives and conflicting instructions are unsupported.
The same phrases work after "Desktop settings" or in Describe goals.
This is a limited English grammar. It cannot interpret arbitrary
tasks. The recognition tests used transcripts and offscreen Qt
controls. Live microphone and desktop permissions are device-specific.

DISCOVER MULTIPLE SETTINGS   /   3.10
No saved routines are needed. After desktop setup, open a trusted
settings window with a stable title. Try saying or typing
"Desktop settings discover on Show grid and off Show tips".
Replace the example names with full checkbox labels in your window.
In Describe goals omit "Desktop settings". Save or clear existing
sequence drafts first. Use two to four different settings. Separate
them with "and" for grouping or "then" for strict order.

Focus the window when prompted. Review the discovery scope and
return to that window within five seconds. Finch can visit up to
six visible tabs in one strip and sixteen expandable tree rows.
Navigation can trigger app actions. Avoid sensitive or unsaved work.
Finch tries to restore the starting view. Search sends no checkbox
clicks. A missing or ambiguous target stops planning. Review the
resulting steps separately before allowing changes. Switch back
within five seconds. Use Save sequence afterwards to keep the plan.

A plan may include six stages and twelve controls. Each stage is
checked as it runs. Changes to earlier settings can affect later
ones. Completed actions remain if interrupted. Custom widgets,
scrolling, delayed controls and unsupported layouts can hide targets.
The offscreen Qt tests use a single window, two sets of labels,
three goals and simulated approval. Real OS adapters require testing.

COMBINE SAVED SETTINGS   /   3.9
Teach individual routines in Desktop routines first. For example,
save one route to enable Show grid and another to disable Show tips.
Then type or say "Desktop settings plan on Show grid and off Show tips".
From Describe goals, omit "Desktop settings". Use the full checkbox
labels. Clear or save any pending draft before requesting a plan.

Use "and" to let Finch group related settings or "then" to keep your
order. Use only one connector per request. Focus the target within
five seconds. Review the proposed order, application and window.
Approve and return to that window within five seconds. After a
successful run, Save sequence stores the combined plan for reuse.

The planner handles two to four distinct checkbox goals in one
titled window. Each saved route must start with a visible control,
use at most one tab and optional expansions and end in one requested
checkbox action. Direct controls must come before navigation.
It considers up to four ranked routes per goal, preferring learned
reliability and then fewer stages. Six stages and twelve controls
maximum. Shared navigation is merged for adjacent compatible goals.
It reads existing route scores. Combined runs do not update those
scores. Automatic recovery is limited to individual suggestions.

Check the preview carefully. Settings are verified at their stage.
Later changes may affect earlier settings. A stop leaves completed
steps in place. The test uses an offscreen Qt window and simulated
approval. See gui-results.json for both orders and the recorded visits.

MOVED SETTINGS   /   3.8
Use "Desktop settings suggest on Show totals" with a saved multi-stage
route. If the last checkbox or radio option has disappeared after
navigation, Finch can offer to look for a replacement route. This works
even when the only saved route is stale. Save or clear pending sequence
drafts before starting. Earlier navigation may remain in effect.

First review the search. It can visit six tabs and expand sixteen
tree rows in the same window. Navigation can trigger app actions.
Focus the same window within five seconds. The search tries to restore
the view where the old route stopped. It accepts only a unique match
with the original label, role and nonempty ID. Check the proposed
new route separately before allowing it to run. After verification
use Save sequence with a new name to keep the replacement. The old
routine remains available. Deleting the old routine is optional.

There is no recovery prompt for a timed-out activation, changed
identity, lost focus, ambiguous visible match or missing ID. The
feature does not repair an absent first step or follow other windows.
No setting is automatically retried. Only use trusted settings views.
The offscreen Qt benchmark moves a checkbox between tabs and tests
the search and execution functions with simulated approval.

SAVED ROUTE RECOMMENDATIONS   /   3.7
Open "desktop routines". Save a routine or sequence ending in a single
checkbox or radio setting. For example, save the sequence Data followed
by Show totals. Enable Learn route preferences to keep local outcomes.
Choose Describe goals and enter "suggest on Show totals". From the
portable launcher, type or say "Desktop settings suggest on Show totals".
Use suggest off for clearing a checkbox or suggest select for a radio.
Use the full label. Focus a non-sensitive titled window when prompted.

Finch checks the application, visible starting control and requested
end state. Only tab selections and branch expansions may precede it.
Different target IDs or label variants block automatic ranking. Verify
each step because some apps omit control IDs or reuse labels.
Yes approves the displayed route. Return to the same window in five
seconds. No previews the next alternative. Cancel exits. Failure stops
execution. Completed changes may remain. Start a new suggestion from
the original view to see updated preferences for that context.

Suggested routes are ranked by (successes + 1) / (successes + stops + 2).
Ties favor fewer stages, then routine name. A fully verified run with
at least one change earns credit. A controlled stop in the same active
window records a failure. Lost focus, rejected suggestions, unchanged
runs and manual routine runs give no feedback. No automatic fallback.
History is halved after 32 observations per key. Disabled by default.
The local file ~/.finch/route-history.json holds up to 512 hashed
route and tab/tree context keys, counts and the opt-in flag. Disabling
ignores history. Reset routes clears it without deleting routines.
Use one panel at a time. The benchmark tests a deliberately stale
route and a valid alternative in an offscreen Qt tab widget.

ADAPTIVE VERIFICATION   /   3.6
After desktop setup, say or type "desktop routines". Enable Learn
verification timing to let Finch adjust how soon it reads a control
after activating it. Disabled by default. Use a non-sensitive window.
Run a reviewed routine several times with actual changes. A goal
already satisfied produces no training data. The counter reports
outcomes, including timeouts. Reset timing clears the history and
disables learning. Disabling alone retains the history.

The contextual bandit uses one set of three timing schedules for
each application and control role. It samples each schedule, then
favors low cost with an exploration bonus. The cost is scheduled
wait time in ms plus 15 per polling scan, or 2000 on timeout.
Each schedule permits ten polls and 1200 ms of scheduled polling
waits. A matching result gets a 30 ms stability check and the stage
must pass its final checks before successful outcomes are credited.
A stop can leave earlier changes applied. No action is retried.
Only the timing of verification reads is learned. Approvals, targets
and actions are unchanged.

Local ~/.finch/verification-timing.json contains the enabled flag,
hashed app/role keys, counts and rolling costs for up to 256 contexts.
Hashes are pseudonymous. Use one routines panel at a time to avoid
overwriting history. The GUI benchmark compares six fixed, six
training and six post-reload changes on one offscreen Qt checkbox.
See gui-results.json for elapsed times including control scans.
These timings cannot predict performance on other desktops.

LEARN A WINDOW WORKFLOW   /   3.5
1. After setup, type or say "desktop routines". Choose two to four
   non-sensitive windows with distinct, stable titles in each app.
2. Select Capture before and focus the first window within five seconds.
   Wait for Finch to return. Change a checkbox yourself, choose Capture
   after and return to that same window. Confirm the inferred goals
   to append them to the queue. Repeat for the remaining windows.
3. Select Save workflow. Review the titles and goals. Choose a name
   such as Formatting. Clear queue when done. The demonstration has
   already changed the windows. Saving does not undo those changes.
4. Reopen the same views later and say or type "Desktop settings
   workflow Formatting". Confirm the name or use Load workflow.
   Focus each window when prompted. No settings change during binding.
5. Select Review window queue and confirm all targets. Focus the first
   window. If stopped, inspect completed changes before trying again.

The learner compares accessible states. It records no raw keystrokes,
screenshots or click timing. Use stable control sets with unique labels.
A new window needs the same title, app and matching target controls.
Window titles may include personal details. Save workflow explicitly
stores titles, app identifiers, labels, control IDs and goals in plain
text at ~/.finch/window-workflows.json. Delete workflow removes that
saved copy. Clear queue separately to release live window references.
The demonstration test uses reopened dialogs in one Qt process.

WINDOW QUEUE   /   3.4
After desktop setup, say or type "desktop routines". Open two
non-sensitive settings windows with stable, distinct titles. Save a
routine in each using Scan window and Save selected. For each window,
choose its saved routine, click Pin window and focus the corresponding
window within five seconds. The first stage must be accessible now.
Keep the windows open. Live references stay in memory. Titles are saved only on request.

Choose Review window queue. Check every title, app and action before
approval. Focus the first window within five seconds. Finch checks
the pinned identities, runs the first routine and requests focus for
the remaining targets in order. Maximum four entries and sixteen goals.
The queue is consumed on launch. Clear queue discards an unused queue.
Changing or closing a target, losing focus or a denied focus request
can stop execution. Completed steps remain applied. No automatic undo.
A focus switch may trigger application behavior, including autosave.
Use only trusted windows. Identical titles can make review difficult.

The offscreen test uses two distinct Qt windows in one process.
Cross-process switching on Windows, macOS and Linux depends on OS
permissions and has not been verified on physical desktops. A window
manager may refuse activation. Mobile apps do not use this feature.

NESTED NAVIGATION   /   3.3
After setup below, open a non-sensitive settings window. Say or type
"Desktop settings navigate on Show legend" to enable a checkbox.
Use "navigate off" to disable it or "navigate select Portrait" to
choose a radio option. Supply an exact label, ignoring case.
Start the preview, confirm the command, then switch to the target.
Each focus countdown lasts five seconds. Review the application and
navigation scope, approve and return to that same window. Finch can
visit one visible tab strip (up to six tabs) and open up to sixteen
tree rows across the search, including newly revealed descendants.
Navigation itself may trigger app actions. Avoid unsaved work.

Finch looks for exactly one match among the accessible controls it
visits. It attempts to restore navigation before asking to apply the
route. Review the steps and switch back after approval. Save sequence
keeps the route for later. Clear sequence discards the draft.
Replays check earlier navigation controls before each later action.
Switching focus interrupts the run. Earlier changes may remain.

Use the same starting layout on replay. Already-open ancestors may
need to stay open. The six-stage route limit includes the final action.
Unsupported widgets, offscreen controls, delayed loading and custom
drawing can hide targets. Repeated labels may prevent navigation.
Tree support requires UI Automation ExpandCollapse on Windows,
explicit AT-SPI tree actions on Linux, or accessible named disclosure
triangles with Boolean state on macOS. Native adapters are unverified
on real desktops. The navigation search stays within one window.
The offscreen Qt harness uses a cooperating in-process adapter.

DESKTOP SETTINGS   /   3.2
Find a checkbox without knowing which tab contains it. After setup
below, try "Desktop settings find on Show totals" or "Desktop settings
find off Show totals". Use the full visible label. Select Start, confirm
the request and switch to the settings window within five seconds.
Review the list of tabs. Approve only if tab navigation is safe in
this app. Switch back to that same window within five seconds.

Finch visits 2–6 visible accessible tabs with one active selection.
It tries to return to the original tab. If focus or the tab list changes
it may stop on another tab. Switching tabs can trigger application
actions. Avoid sensitive windows and unsaved forms. The search never
clicks the checkbox. Only one accessible matching label is accepted,
ignoring case. Lazy content and unsupported controls can be missed.
Verify the proposed route, click Save sequence and then Review & run.
If the platform exposes tabs as radio buttons, use manual routines.

SETUP AND MANUAL ROUTINES
On Windows run Setup.cmd then Portable.cmd. On macOS or Linux run
python3 portable.py after installing the dependencies in Native/README.txt.
Use a non-sensitive window. Type or say "Desktop settings select Layout"
for a tab or radio option named Layout, or "Desktop settings on grid"
for a Grid checkbox. Start the preview, confirm the scan and switch to
the target within five seconds. Check the match, use Save selected,
then Review & run and return to the target. Voice needs browser support.

For a tab that reveals another setting, save the tab routine first.
Open that tab manually and save a second routine for the setting.
Choose each routine in order and click Append selected routine each time.
Save sequence, then Review & run. Limit of six stages and twelve goals
in one app. Finch checks the controls again between stages. Changing
focus can interrupt a run. Completed changes remain in place.

Run /usr/bin/python3 evaluate_gui.py on Linux with PyQt5 and QGIS
installed to reproduce the offscreen test. This checks embedded dialogs.
System-wide accessibility and signed mobile builds need device testing.

DESKTOP LAB   /   3.0 RESEARCH BUILD
First run
Use Python 3.10+ with Tk. From this extracted folder, install the report
dependencies with python -m pip install -r workbench-requirements.txt
and run python portable.py. On Windows Setup.cmd installs the extras
in .venv too. For the standalone workbench run python workbench.py.
Use only trusted ledgers and select a new output location you control.

1. Type or say "Expense report" or "Analyze last month's expenses".
   In desktop Portable, preview the launcher and choose Run. Pick
   Examples/expenses.csv and set the month to 2026-11. Check the
   mapping and choose Review report. Confirm the output parent.
   A new folder contains the workbook and text brief. The sample
   has 5 qualifying entries totaling 75.40. See Examples for outputs.
2. Read UTF-8 CSV or the first worksheet in XLSX. Use distinct headers,
   Excel dates or YYYY-MM-DD, one currency, and signed amounts with
   up to two decimals. Avoid formulas, subtotals and formatted amounts.
   Net sums include refunds. A chart shows up to 12 leading categories.
   Output is built with openpyxl. Microsoft Excel is not required or
   controlled. The preview uses an in-memory snapshot of the file.
3. The mapping assistant scores column types, aliases and prior confirmed
   header roles. Ties require selection. Check all three fields. Optional
   learning updates header weights after output verification. Up to 96
   normalized headings and scores are stored in ~/.finch/schema.json.
   Headings can be sensitive. Forget mappings clears this separate store.
4. Optional GNU nano mode requires an English terminal with nano on a
   supported POSIX system. It uses a new restricted process in a temporary
   folder, reads the visible shortcut legend, writes printable ASCII
   and checks the saved contents. Unsupported layouts stop. The direct
   text writer supports Unicode. Neither mode uses your existing editor.
5. In portable browsers and phone shells use Expense report > pasted
   table. Paste the example rows including Date, Category and Amount,
   select 2026-11, then Analyze table. CSV and tab-separated data work.
   Clear table removes input and results. This page has no file picker,
   schema training, workbook export or external app control.

DESKTOP DEMONSTRATION
Launch "Desktop routines" and review the action. Install the adapter
prerequisites in Native/README.txt. Use a disposable settings window.
Capture before, switch to that window within five seconds and wait for
Finch to return. Change ordinary checkboxes yourself. Choose Capture
after and switch back to the same settings window. Review the detected
changes, deselect any unwanted goals and choose Save selected. Restore
the original settings manually to test Review & run. Changes are real.
Describe goals also accepts "on grid; off tips" with unambiguous words
from visible labels. It stages a proposed routine for review.
This learns checkbox end states, not keystrokes, timing or arbitrary
mouse actions. Two windows in the same app can have identical controls.
Check the application and active window before allowing a replay.

EVALUATION
Run python -m tools.release_check in the main folder for core tests. On Linux with nano 8.4,
openpyxl and pexpect, run python evaluate_desktop.py separately for
the isolated live benchmark. It uses generated records only. A labeled
example teaches three header roles. Six test files vary data, column
order, file format, terminal width and editor bindings while keeping
the same vocabulary. The cold baseline measures complete automatic
mapping, counting abstentions as unresolved. The live phase verifies
totals, rows, the chart object, exact editor output and source integrity.
The benchmark measures per-case time excluding fixture generation and
training. Peak RSS covers the Python process including imports, excluding
the separate nano process. Results are specific to these fixtures.
See gui-results.json, live-results.json and verification-3.35.json for measured results.

Scope
The earlier Portable policy and simulations remain available. The new
desktop tools are bounded adapters with their own state. This package
does not demonstrate autonomous operation of arbitrary software or
cross-platform transfer of a single learned policy. Native mobile
projects are source only. Read the release report before deployment.

SKILL GRAPH   /   PORTABLE 2.7
In Teach, enable Look for repeated local actions. Save a routine called
task journal with Add task followed by Save note. Run "Save note and
prioritize: Book tickets" and repeat with two fresh inputs. In Teach,
open Skill graph. With a fresh history, Finch should suggest adding
Prioritize task to task journal. Choose Review extension to copy the
sequence into a draft. Give it a new name and save it if useful.
The original remains available. The demonstration commands make real
changes to your tasks and notes. Viewing the graph makes none.

The panel lists up to six examples of shared actions and up to three
proposals. It uses only local note, task and priority sequences.
Routines involving completion or external actions are excluded.
A proposal needs at least three supporting observations, agreement
from at least 70 percent of matching transitions and a model score of
at least 0.55. Matching means the same final action, so unrelated
routines can still look alike. Counts describe patterns, not success
rates. Inspect every step. Hide extension suppresses the sequence and
Show hidden suggestions restores it.

The graph connects routine prefixes to recorded transitions through
their shared final action. A 96-weight graph neural network combines
action features with the mean of neighboring next-action indicators.
Each training example excludes its own workflow event from aggregation.
A six-unit hidden layer predicts a follow-up using four action slots
shared with the workflow vocabulary. Training and scoring are local.
The graph is rebuilt from existing skills and the discovery window.
There is no separate graph database. Remember workflows across sessions
retains the underlying observations. Clear workflow history removes
that evidence. Shared actions in saved skills remain visible when
discovery is enabled. Run node test_graph.js for synthetic checks.
These checks do not establish a real-world accuracy or productivity gain.

SELF-SUPERVISED WORKFLOW LEARNING   /   PORTABLE 2.6
In Teach, enable Look for repeated local actions. After at least seven
visible combinations, open Teach > Workflow learning. For example,
run Save note and add task with six different inputs. Then run Save
note and prioritize with a fresh input. The latest sequence may be
flagged as unusual. This is a learning signal only. It does not run
actions, assign rewards or change existing recommendations.

When Teach refreshes, Finch fits a 48-weight model on the earlier
visible combinations. The last one stays out of training. Up to two
previous action IDs feed four hidden units. The next observed action
provides the target for four-way prediction. The displayed loss is
mean cross-entropy in natural log units. An unusual sequence exceeds
both the uniform baseline ln(4) and average training loss plus 0.6.
These are heuristic defaults. A flag is not evidence of an error.
Hidden combinations are excluded. A hidden latest sequence suppresses
the report. Clear workflow history resets this model.

With persistence enabled, numeric sequence codes and run lengths
preserve action order, counts and session boundaries. Older workflow
history loads directly and converts on the next workflow save. New
history needs Finch 2.6 or newer. No raw inputs or learned vectors are
saved in workflow history. Model weights are rebuilt locally.
Run node test_experience.js for the synthetic compression and prediction
tests. The measurements cover the workflow JSON only.

OPTIMIZE LOCAL GOALS   /   PORTABLE 2.5
In Teach, create a routine named organize with Save note and Prioritize
task. Then enter "Optimize save note and prioritize: Book tickets" or
say "Optimize save note and prioritize Book tickets". Use fresh text
for the trial. Preview shows simulated transitions and the selected
routine or direct steps. Inspect the actions and choose Run to apply
them. A verified run offers a rating of the whole plan. Undo in Teach
reverses the latest learning update. It does not undo tasks or notes.

Optimize is optional. Standard commands still use their existing routes.
The planner handles local task and note goals only. It finds unmet
effects and compares individual steps with compatible taught routines.
Only the highest-ranked version for each phrase is considered. External
actions and extra effects are excluded. The planner may reorder
independent actions. Use Plan to request a specific sequence.

Each decision consumes at least one remaining effect. The planner scores
these alternatives on copied local state using a terminal value of 1,
a cost of 0.08 per decision, a discount of 0.94 per action, a small
routine preference and learned ratings. These are design defaults.
Simulated outcomes never update the real model. After verified execution,
Yes or No supplies a terminal reward of +1 or -1. Earlier decisions
receive discounted credit with a learning rate of 0.45. Finch retains
up to 128 values keyed by mode, remaining effects and routine or step.
These include routine names and action IDs, excluding input text.
The values are part of the local policy and its named checkpoints.

Run node test_options.js to check simulated alternatives and rating
effects. The comparisons are synthetic and do not measure real-world
productivity or long-term improvement.

NEXT-ACTION SUGGESTIONS   /   PORTABLE 2.4
Under Teach, enable Look for repeated local actions. Leave Suggest a
next step checked. Run "Save note and add task: Book tickets" and
"Save note and add task: Buy tea" with fresh inputs. Then run "Save
note: Call Sam". After the note is verified, look for Preview Add task.
Check the text and actions, then choose Run or dismiss the suggestion.

Finch matches verified actions against the beginnings of known workflows.
It considers local actions only. Suggestions require at least two
matching examples for the leading follow-up. Each example loses half
its weight every 16 newer combinations. The score is the leading weight
divided by total matching weight plus one, shown on a 100-point scale.
The minimum is 60. This measures support among recorded combinations,
not the probability you want to continue. Standalone commands are not
counted as negative votes. A longer sequence replaces its partial entry.

No suggestions appear during demonstrations, batch runs, visual actions
or recovery. Finch skips satisfied tasks and duplicate notes. If the
suggested action needs a prerequisite, review shows both steps. A
suggested step never launches another suggestion. Dismiss hides the
current suggestion. Use Teach to disable suggestions for this session.
Persistent workflow history is optional. See node test_predict.js.

WORKFLOW MEMORY   /   PORTABLE 2.3
In Teach, enable Remember workflows across sessions. This also enables
discovery and starts a new history. Try "Save note and add task: Book
tickets". Run it, reload Finch, then run "Save note and add task: Buy
tea". If this combination is new, look under Suggested routines in Teach.
Choose Use as draft to inspect and name it. Saving is always your choice.

History stores up to 64 verified local action combinations in this
browser and origin. Each observation contains ordered action IDs and a
session number. Hidden suggestions are stored separately in the same
history. A session is one page load. Only sessions represented in the
last 64 combinations count. The previous input used to join consecutive
actions stays in working memory and never crosses a reload. Your actual
tasks and notes remain in their separate lists.

The score halves an observation's weight for every 16 newer combinations.
Each additional session containing the same workflow adds 15 percent to
its score, capped at 45 percent. At least two observations are required.
Equivalent Add task and Prioritize sequences share a count. Existing
routines are excluded. Saved routines are never rewritten by this score.

Clear workflow history keeps collection enabled. Turning off persistence
erases saved history and leaves session discovery on. Turning discovery
off clears both. Reset learning also removes this history. Checkpoints
and routine exports exclude it. Run node test_workflow_memory.js to test
ranking, retention, privacy and consolidation.

TEACH BY DEMONSTRATION   /   PORTABLE 2.2
Open Teach and select Start demonstration. In Command, preview and run
"Save note: Book tickets". Then preview and run "Add task: Book tickets".
Both commands make real changes. Choose Review as draft, check the
steps, name it "double entry" and save. Try "double entry: Pack bags".
The draft copies the actions only. Cancelling leaves completed changes
in place. Use a fresh example to avoid an already satisfied task.

Demonstrations use verified local task and note changes inside Finch.
Use the same text for every command. You can combine voice, text,
existing local routines and successful local batches. A failed, resumed,
external, visual, unchanged or incompatible step ends the demonstration.
A separate browser extension preview is outside the demonstration.
Loading another page clears the unsaved sequence. No system-wide mouse
or keyboard recording runs. Completed notes and tasks remain stored.

To get suggestions, turn on Look for repeated local actions.
Finch can suggest combinations of existing routines and solo actions.
It folds Add task immediately followed by Prioritize into Prioritize,
which supplies Add task when needed. The top three qualifying combinations appear in Teach.
Use as draft lets you edit and name one. Hide suggestion removes it from
the list. Turning discovery off clears counts and dismissals.
Run node test_workflow.js for the composition and ranking checks.

LEARNING EXPRESSIONS   /   PORTABLE 2.1
Type "Keep a memo: Buy tea" and select Preview, or say "Keep a memo
with Buy tea". Select Save note or choose another action. Check the
text and steps. Remember saves the phrase and action without running
anything. Run is separate. Try the same phrase with different text.

For unfamiliar commands separate the phrase from the input with a
colon or the word "with". Only the phrase before the separator and
your selected action are saved as a correction. Check the displayed
phrase before saving. Do not include private content in phrase names.
Store up to 32 expressions per browser origin. Select another action
and Remember to replace a mapping. Teach > Learned expressions lets
you remove one. Reset learning clears all expressions. Expressions
are separate from routine exports, checkpoints and undo.

Recognized commands and taught routines take precedence. For unknown
wording the classifier suggests one of four local actions (note, task,
priority, completion) or leaves selection to you. The model learns
from examples using a single softmax layer with 4,096 weights. These
are separate from the 4,129 routine policy parameters. Training runs
locally on demand. Speech transcription still depends on the browser.
Suggestions can be wrong. This feature does not infer arbitrary device
actions. Run node test_intent.js for the small curated regression set.

SHARED AGENT CONTROLLER   /   PORTABLE 2.0
Open Portable and type or say "Map Kathmandu". Review the command
source, device and destination above the steps. You can stop here
without opening a map. Try "Priority task: Call Sam" to see a local
plan that Finch can verify itself. Voice support depends on the device.

Portable/agent.js coordinates routine search, remembered tasks, visual
matches, planning and device actions. The review identifies the action
destination. Finch rechecks the planned text, actions and device route
before execution. Desktop launch, clipboard and link requests use
separate handlers. The extension still requires its own review.
Automatic feedback is limited to eligible verified local changes.
External results require manual confirmation.

This update applies to Portable. Native projects and Windows Classic
retain their existing capabilities. There is no cross-device sync.
Run node test_agent.js for simulated device and command routing tests.
See verification-2.0.json for the checks attempted on this archive.

LOCAL BATCH EXECUTION   /   PORTABLE 1.9
In Command, try "Batch save note: Buy tea | priority task: Call Sam".
For voice, say "Batch save note Buy tea next command priority task
Call Sam". Use Preview for typed input. Review the actions and text
of every item, then choose Run once. The trace shows progress as each
action finishes. Stay in this tab until the batch ends.

A batch contains two to six commands and up to twelve actions including
prerequisites. Use local task and note commands, local taught routines
or Plan commands. The pipe character and "next command" always divide
items. Each item has its own input. Browser, visual and external actions
are excluded. Preview simulates the full list in order before any write.

Stop after current step pauses the queue. Completed changes remain.
If saved state agrees with verified progress, Review remaining steps
offers the unfinished work for approval. Otherwise check Tasks & notes
before making a new plan. A new preview of the original command would
repeat note appends. Pending queues only exist in the open tab.

Learning is optional. After a fully successful batch, Finch gives one
positive update per distinct taught routine with a verified change.
Unchanged items, interrupted batches and recovery runs earn no updates.
Undo last update in Teach reverses all learning from the last batch.
It leaves notes and tasks intact. Recent performance counts individual
commands. Run node test_batch.js and node test_ui.js for examples.

SAVED VISUAL COMMANDS   /   PORTABLE 1.8
1. In Screen comparison, choose Try example and Teach the numbered
   Save region. Expand Save a visual target and link an action. Name it
   inbox, choose Save note and confirm Save target.
2. Choose Swap example buttons. In Command, type "Visual inbox: Call Sam"
   and select Preview, or say "Visual inbox with Call Sam". Review the
   blue region in Screen comparison and the listed action. Press Run
   to save the note inside Finch. No screenshot coordinates are clicked.
3. After reloading, supply a current image before using a visual command.
   A matching command uses the saved profile directly. Load in the saved
   list is for editing. Inspect, teach or reject examples and save again
   with the same name to replace the profile. Clear examples before
   teaching an unrelated target. Use Delete to remove a saved profile.

The supported actions are Save note, Add task and Prioritize task.
With the desktop launcher you can also link Open calculator, Open files
or Open text editor. Use "Visual tools" without trailing input if you
named a launcher target tools. The interface requires Run for each
action. A screenshot cannot establish that a device is still in the same
state. Check the source image and the action yourself. A changed image
or snapshot requires another preview. Close matches can be wrong.

Save up to eight profiles in this browser on this origin. Each contains
a name, action ID, quantized contrast grids, aspect ratios and feedback.
Grids can reveal visual patterns. Use non-sensitive images. Screenshots,
recognized labels and command inputs are excluded from these profiles.
After reload, matching uses visual similarity without a saved OCR label.
Deleting images, resetting routine learning and restoring checkpoints
leave saved profiles in place. Browser site-data deletion removes them.

VISUAL TARGET LEARNING   /   PORTABLE 1.7
Open Screen comparison and choose Try example. Select Teach beside
the numbered Save button. Choose Swap example buttons. Inspect the
blue suggestion and region number. For your own non-sensitive images,
load Before, select Inspect and teach one detailed region. Load another
Before to search a different layout, or After for a same-size comparison.
Select Inspect again. Use Reject for an incorrect suggestion and Teach
on the correct region. Clear examples resets the examples without closing
the image. Clear images also resets the examples.

Finch keeps up to six positive and six negative examples of one target
in this tab. These contain a 20 by 10 contrast grid, aspect ratio and
any recognized label available when you give feedback. Loading another
image preserves them. Reloading clears working examples. Examples never enter the
routine policy, exports or checkpoints. Optional desktop OCR still uses
the local launcher after confirmation.

The matcher tolerates a small shift in text and can follow a moved
rectangle. Weak or close scores produce no suggestion. A matching
native snapshot can exclude disabled and ambiguous controls. Check the
image yourself. Similar controls can be confused and plain rectangles
may have too little detail to teach. The viewer cannot click controls.

MULTI-STEP PLANS   /   PORTABLE 1.6
Type "Plan save note then prioritize: Call Sam" and select Preview.
With speech enabled, say "Plan save note then prioritize for Call Sam".
Finch shows the routines and simulates each action before Run. If the
task is missing, the preview includes Add task before Prioritize task.

Use two to four exact local routine names or built-in task and note
commands separated by "then". Each receives the same text. Use a colon
when a name contains "for". Names containing "then" are ambiguous.
For example, teach "capture" with Save note and "urgent" with Prioritize
task. Try "Plan capture then urgent: Book tickets". The current voice
or text preference selects each routine. Copy plan to Teach creates
a draft of the combined actions. Name and save it for reuse. Later
edits to source routines do not change saved copies. Plans do not
automatically rate their component routines.

Repeated task goals are merged. Duplicate notes, missing completion
targets, conflicting goals and external actions are rejected. Preview
never runs a plan. Review the combined steps and press Run to proceed.

Local runs can rescan a temporarily missing control once per check.
A task write that returns with unchanged state can be retried once
after a pause and fresh checks. A thrown write error stops execution.
Notes and external actions are never automatically retried. Earlier
verified steps remain after interruption. When available, use Review
remaining steps to resume after checking the new preview. Run
node test_planner.js to exercise these cases using simulated storage.

CONTINUAL LEARNING   /   PORTABLE 1.5
Teach two versions of a phrase. Preview a command and choose Prefer
for the version you want. Voice and text can use different versions.
Teach shows saved choices and automatic updates. Change a choice by
selecting another version or giving fresh manual feedback. Use Undo
last update to reverse the latest feedback. Make a checkpoint before
experimenting with several changes.

A saved choice takes priority when its routine is compatible. Each
record contains the phrase, input mode and action IDs. Records are
separate from the 64 replay examples and grow with the routine library.
Removing a version clears its active records. Older installations
retain eligible winning examples on their next feedback update.
Preferences already lost before upgrading cannot be recovered.

Run node test_continual.js to check 40 synthetic phrases with different
voice and text choices. This tests recall of taught preferences only.
The agent does not invent actions or retrain its speech recognizer.

FIND A TAUGHT ROUTINE   /   PORTABLE 1.4
Teach "trip idea" with Save note followed by Find on map. Enter
"vacation inspiration: Pokhara" and press Find routine. Select the
matching steps, review the plan and decide whether to run it.
For voice, say "Find routine vacation inspiration", pick a suggestion,
then add the destination after the colon and preview. Voice availability
depends on your browser. Matching happens locally.

The search uses a small English synonym dictionary, word fragments and
action labels in 1,024 sparse dimensions. Text after the colon stays out
of the index. Existing feedback helps rank similar candidates. Search
covers routines taught in Portable. It can miss unfamiliar expressions.
Up to 128 compatible routines are scanned directly. Larger collections
use a temporary HNSW index. The first search after edits can take longer.
Run node test_semantic.js to compare the approximate top five with exact
search on 320 synthetic routines across 107 queries.

BROWSER ROUTINES   /   VOICE AND TEXT IN 1.3
Load the separate Browser folder as an unpacked extension in a desktop
Chrome or Edge profile where extensions are allowed. See Browser/README.txt.
Launch Portable, then Agent > Open practice form. The extension is started
from the browser toolbar. Save a routine named Reading on the practice
form. Copy the ID under Connect Finch Portable in the extension popup.
Reload the Portable page. Paste the ID under Agent > Browser routines
and connect. Say "Browser Reading with Mars" or enter "Browser Reading:
Mars" on one line. Select Send for review. On the practice tab choose
Scan this tab > Use Finch command within two minutes. Check the values
and press Apply edits. See Browser/README.txt for data handling and limits.
It supports checkboxes, single-choice dropdowns and empty search inputs.
The extension has separate local storage. A site may react immediately to
an edit even without a form submission. Use only non-sensitive forms.

RELEASE CHECKS
In the main folder run python -m tools.release_check. Add --browser for a live
Chromium DOM check, --android for a debug APK or --ios for an unsigned
simulator build. Combine switches on a machine with the matching SDKs.
Each selected check runs even if another fails. The command writes
release-results.json and returns failure if any selected check failed.
A passed core check does not prove that the optional builds or hardware
tests passed. See Native/README.txt for the required build toolchains.

DESKTOP AND MOBILE CONTROLS
Desktop: say or type "desktop routines" to open the separate control
panel. Teach named checkbox, tab and radio settings in another app, review them and
verify the resulting states. Windows needs Setup.cmd, macOS needs
PyObjC, and Linux needs an active AT-SPI desktop. Tk is required.
Android: source for one reviewed checkbox, switch or radio change via a second shortcut
press within 30 seconds. iOS: Preview Finch command in Shortcuts opens
a draft for review inside Finch. No arbitrary cross-app control on iOS.
See Native/README.txt for exact steps, permissions and platform limits.
Build helpers: python build_mobile.py android or python3 build_mobile.py ios.
These require the respective SDKs. No signed mobile apps are included.

START HERE
Extract the entire archive. Use Python 3.10+ for the desktop launcher.
Windows: open Portable.cmd. macOS / Linux: run python3 portable.py from
the extracted Finch folder. Keep the terminal open. If needed open
http://127.0.0.1:8765/ in a recent browser. Stop the server with Ctrl+C.
Start.cmd runs the separate Windows Classic prototype. Its policy and
native Calculator and Notepad automation remain separate from Portable.
For phones see ANDROID AND iOS below and Native/README.txt. The mobile
source projects bundle Portable. There are no signed mobile installers.

TRY THE COMPLETE WORKFLOW
1. Under Agent, enable task context. Go to Command. Type "add task:
   Read book" on one line or use Speak. Check the transcript and Run.
   Reload in the same profile and try "prioritize it" then "finish it".
   The preview shows the task that will change. No command runs from
   the microphone alone. Typing cancels a pending transcript.
2. Teach two versions of "outing" using Save note and Find on map.
   Preview "outing: Pokhara". Choose your preferred version, or run
   a reviewed version and rate it. Speak and typed preferences can differ.
3. In Agent, name and save a checkpoint. Enable background replay or
   choose Run replay now. Review the training result and Recent performance.
   Rate another version and restore the checkpoint to recover the earlier
   policy. Restore replaces the whole routine library and its ratings.
4. In Agent, check which device interfaces are detected. Live access
   depends on platform permissions, installed applications and browser.
   Try the recovery, discovery and visual examples in the sections below.

MEMORY, MONITORING AND LEARNING
Context is off by default. It remembers the last task changed by a fully
verified local task run. It does not retain a general conversation log.
"Finish it", "mark it done", "prioritize it" and "make it urgent" use
that single task. Forget last task clears the reference. Removing a task
also clears its reference. Turning context off clears the reference.
The local rolling history contains up to 50 run summaries: input mode,
outcome, count of verified changes and duration. No command text or
audio is in these summaries. Time includes inter-step waits but excludes
manual handoff completion. External requests and no-ops are separate
from verified outcomes. Clear run statistics deletes these summaries.
The learning policy is a small neural ranker over known routines. Its
first update runs on the foreground thread. Optional background passes
run in a Web Worker after learning or on startup while Finch remains
open. No OS service runs after closing. Run replay now is also available.
Only the routine library and policy are passed to the worker. It tries
eight passes over up to 64 retained examples and accepts lower mean
squared replay error only when the top choices for retained groups are
unchanged. Stale candidates are dropped. This is a training check, not
an independent estimate of performance on new commands.
Up to three named checkpoints live in local browser storage. They include
phrases, action lists, ratings, neural weights and replay. They exclude
notes, tasks, context and metrics. Learning reset does not erase named
checkpoints. Delete those separately. Clearing site data removes all
local state. Switching browser, origin or embedded app changes storage.
Data is plaintext. Do not enter secrets. Speech recognition may use a
browser provider. The agent does not send training examples to a server.

SCOPE AND VALIDATION
The portable agent plans supported English commands, runs reviewed local
workflows and learns routine preferences. External app handoffs are
user-verified. Visual inspection and native accessibility snapshots are
read-only. No general autonomous navigation of arbitrary apps is included.
Native shells use keyboard dictation when available. OS Shortcuts notes
are independent from Portable notes. No cloud synchronization is included.
Run python verify.py with Node.js 20+ and Python 3.10+ for automated
checks. The optional OCR fixture requires Pillow, DejaVu Sans and
Tesseract English. Simulated screen, speech and device tests do not
replace physical-device testing. The Android and iOS projects require
their own SDKs and signing. Refer to Native/README.txt for build steps.

LOCAL PLANNING AND SKILL DISCOVERY
Use Portable (see QUICK START below). This feature handles English
phrases for tasks and notes. Try this two-minute experiment.

1. In Teach, enable Look for repeated local actions.
2. In Command, preview "Jot down and prioritize: Book tickets". Finch
   searches a copy of your local state for a short plan. For a new task
   it proposes Save note, Add task and Prioritize task. Choose Run.
3. Repeat with "Make a note and flag as urgent: Get milk". In Teach,
   check Suggested routines. Choose Use as draft, name the combination
   "quick capture", review it and save. The priority action can create
   missing tasks, so the draft needs just Save note and Prioritize task.
4. Try "Please quick capture: Renew pass". Typing "quick captrue: Renew
   pass" instead should offer a selectable spelling correction. Check
   the preview. No suggestion runs on its own.
5. To test recovery, start the three-step command with a new task title
   and press Stop after the note is verified. Choose Review remaining
   steps, then Run. The earlier note should not be duplicated.

HOW IT WORKS
The parser combines a finite English vocabulary with connectors such
as "and then". Use a colon before the shared task or note text to avoid
ambiguity. Exact taught names take precedence. Spelling suggestions
require a colon and a name of at least five characters. A breadth-first
search explores local task and note operations on a copy. It can skip
goals already met. It does not try external apps, train on simulated
results or interpret arbitrary instructions.
Discovery is off by default. It counts repeated combinations within a
verified local command or consecutive verified local commands
with matching text. It keeps the previous text in memory for comparison
and counts action patterns only. Turning discovery off clears the data. Reloading clears
session-only discovery. Saved skills use the existing local policy and export format.
Resume requires a verified prefix, local actions only, the same open
page and unchanged saved state. It cannot recover an unverified write,
undo earlier steps or retry an app handoff. Inspect the current state
before starting again. Run node test_discovery.js for simulation tests.

CLOSED-LOOP EXECUTION
Launch Portable as described under QUICK START. The new commands work
in Finch's own Tasks & notes tab. No additional packages are required.

1. Enter or speak "priority task: Call Sam". Preview shows Add task and
   Prioritize task if creation is needed. Select Run. Each step checks
   the live action palette, applies a change, then reads browser storage
   to check the result. The trace shows which steps were verified.
2. Repeat the command. An existing priority task is left unchanged.
   Try "complete task: Call Sam". Task names are exact and case-sensitive.
   You can reopen or remove a task from Tasks & notes. Save note commands
   append a new note on each run, even if identical text already exists.
3. In Teach save "urgent" with Prioritize task. Preview "urgent: Buy tea".
   Optionally tick Learn from verified completion, then Run. Check the
   update count in Teach. A verified change gives this taught routine
   one positive rating. A no-op, interrupted run or failed verification
   gives none. Undo last update reverses learning only. Manual feedback
   remains available when automatic learning is off.
4. Use Stop after current step during a multi-step run. Changes already
   made remain. Recheck the trace before repeating a partially run plan.
   Stop cannot cancel a clipboard write or launch already in progress.
5. For a taught routine with a handoff, confirm the result yourself.
   Optional: load before/after screenshots and an expected text line
   while rating is pending. Inspect the comparison, then return to rate
   manually. Screenshots do not establish which app produced the result.

The loop executes only previewed actions (four taught steps plus one
possible prerequisite). No silent replanning, random exploration or
automatic rating of external actions. Avoid editing in multiple tabs.
Finch checks for stale storage before writes but does not lock other
tabs. Tasks and notes are local plaintext. Routine exports exclude both.
Run node test_loop.js and node test_ui.js for simulated loop checks.

SCREEN COMPARISON
Launch Portable as described under QUICK START. Scroll to Screen comparison
and choose Try example. Green numbers identify possible rectangular
controls. Orange bounds surround pixels that differ between the two images.
Text recognition is a separate, optional step.

1. Load Before from PNG, JPEG or WebP (20 MiB max). Where the browser
   offers screen sharing, Capture one frame lets you select a source.
   The stream stops after capture. Loading Before replaces both images.
2. Optionally load After, taken at the same size and zoom. Images are
   reduced to at most 4 million pixels and 4096 pixels per side. Positions
   refer to the resulting canvas. The first region anchors relative positions.
3. Select Inspect for rectangles and change bounds on the current image.
   On a desktop running portable.py, install Tesseract with English data
   and ensure tesseract --list-langs shows eng. Windows also checks
   Program Files/Tesseract-OCR/tesseract.exe. Enter an expected line
   and select Read text locally. OCR sends RGB pixels to the loopback
   desktop process after confirmation. No Python imaging packages are
   needed for normal use. Phone and hosted modes have no OCR endpoint.
4. Optional: load a matching desktop or Android Native snapshot below,
   then select Inspect again. Labels match by exact normalized text.
   The snapshot must be from the same screen. There is no automatic
   proof of identity or timing. iOS action catalogs are excluded.
5. Clear images and clear the snapshot separately. Finch does not save
   either in its learning data. Avoid sensitive screens and untrusted hosts.

The rectangle detector uses edge geometry. It can miss icons, rounded
or low-contrast elements and mistake borders for buttons. OCR can miss
or truncate labels. The example tests included a partial reading of Cancel.
A newly detected line is evidence of visual change only. It does not
establish task completion. The change check cannot click or train the routine policy.
Run node test_vision.js and python -m unittest test_vision. The optional
OCR integration test needs Tesseract, Pillow, DejaVu Sans and Node.js.

LOCAL NEURAL PREFERENCES
Launch Portable as described under QUICK START. Existing portable routines
are retained in the same browser profile and origin.

1. In Teach, save "trip idea" with Save note. Teach a second version
   called "trip idea" with Find on map. Add to draft copies an existing
   routine's steps if you want to extend it. Copies are independent.
2. Preview "trip idea: Pokhara". Tap the version you want. This teaches
   a preference without opening another app. Preview again after reload.
3. Try the same command via Speak. You can teach a different preference.
   Keyboard dictation and edited transcripts count as typed commands.
4. After a run, rate Yes or No. External results require your judgment.
   On Teach, inspect update counts, undo one update or reset learning.
   Undo does not reverse a PC action. Removing a routine removes its
   replay samples and invalidates undo. Reset clears all model weights,
   replay and rating history. It leaves notes and routines intact.

HOW IT LEARNS
An exact phrase or prefix selects the goal. A contextual bandit ranks
compatible versions. The chosen routine expands into ordered actions
checked against the live Finch palette. There is no open-ended planner
or random exploration. You approve execution. Only taught routines
receive feedback. Native snapshots are not used for training.
A 256-input, 16-hidden-unit tanh network with one output uses 4,129
parameters including biases. Hashed features describe phrase, input
mode and steps. The network estimates reward from binary feedback.
Demonstrations mark the selected version positive and alternatives
negative. Manual feedback has a target of +1 or -1. Opt-in verified
completion uses a softer +0.6 target and moves the running score 12%
toward +1. Manual ratings move it 40% toward the rating. Automatic
feedback preserves saved choices. Each replay pass revisits the quarter
of examples with the largest prediction errors above 0.1 at half rate.
Conflicting training can be rejected. Saved choices override the score
for exact routine selection when available.
Within a trained phrase and mode, 85% of the ranking score comes from
the network and 15% from the routine's running feedback score. Other
contexts use the running score, shared between voice and text.
Phrase names and action IDs are local replay data. Payloads, audio and
notes are excluded from training. Exports include routine ratings only,
not network weights, mode preferences or replay. Learning is separate
from the Windows Classic model. Browser speech can use a remote service.

Run node test_policy.js for a synthetic recall test. Eight phrases have
two deliberately different voice/text preferences each. The test also
changes one preference, checks retention and undoes it. This measures
recall of taught choices, not performance on unseen tasks.

NATIVE INSPECTION
See Native/README.txt for Windows UI Automation, macOS Accessibility,
Linux AT-SPI, Android AccessibilityService and iOS App Intents setup.
Open Portable and scroll to Native snapshot to review an exported file.
These adapters are read-only for external controls. iOS lists Finch's
own actions and supports saving local notes. Native device builds and
live inspection still need testing.

CONTROL MATCHING AND ROUTINE TRANSFER
The portable edition reads the buttons inside its Action palette.
The reader checks role, scope, action ID, label, visibility and enabled
state. It checks before running and again before each step. Moving a
button does not change its identity. Missing or ambiguous targets stop
the plan. Earlier steps may already have run.

1. Launch Portable as described below. On Teach give the routine a name,
   such as "trip idea". Tap Save note then Find on map in the palette
   and save. Enter "trip idea Pokhara". Choose Preview.
2. Choose Change layout and Inspect controls. Verify the highlighted
   controls, then Run. Inspect only reads the palette, not other apps.
3. Teach > Export JSON downloads Finch-routines.json. Transfer the file
   to your second device. On Teach choose Import JSON, review actions
   and ratings, and choose Add reviewed routines. Nothing runs on import.
4. Try "trip idea Kathmandu" on that device. Rate it after execution.
   Identical routines are skipped, including updates to their scores.
   A different version under the same name can change which plan wins.
   The export includes your phrases and scores, not notes or inputs.
   File limit 128 KiB / 200 routines. Unsupported actions reject the
   entire import. Use actions available on both devices.

The common schema also converts sample accessibility role names from
five systems. Its only live reader in Portable is the browser DOM.
The standalone native readers communicate by explicit JSON transfer.
Windows Classic remains separate. Run node test_perception.js for
synthetic control matching, transfer and rejection tests.

QUICK START
Extract the whole archive. The portable edition runs in a modern browser.
On Windows double-click Portable.cmd with Python 3 installed.
On macOS or Linux run python3 portable.py from this folder.
Keep the terminal open. Ctrl+C stops the local bridge.
Open http://127.0.0.1:8765/ if the browser does not open automatically.
The desktop bridge accepts four fixed actions on loopback only.
Try "open files", "open calculator" or "open text editor". Linux needs
xdg-open and a recognized editor or calculator installed.

ANDROID AND iOS
For a temporary preview, on a computer on your own trusted Wi-Fi run
python3 portable.py --phone (Windows: Portable.cmd --phone).
Visit http://COMPUTER-LAN-IP:8766/ on your phone. Use the LAN IPv4
address of the computer, not 127.0.0.1. Allow only a trusted private
network if prompted. This serves static files on all interfaces over
unencrypted HTTP. Use sample data only and stop with Ctrl+C when done.
This phone preview has no access to the computer's native launcher.
For ongoing mobile use, host just the contents of Portable/ on your own
trusted HTTPS static host. Open the address in Safari or Chrome and
optionally add it to your home screen. No host or account is included.
Native app source is included. Compiled mobile installers are not.

TRY A ROUTINE
Choose Teach, enter "trip idea", add Save note then Find on map, and
save. Type or dictate "trip idea Kathmandu". Preview it, select Run,
then tap Find on map. Check Tasks & notes. Return and rate the routine.
Try another version with the same phrase. Ties favor earlier versions. A negative rating can change
the next selection. Learning is local to the current browser and origin.
Switching address, port, profile or device gives separate storage.
Deleting site data removes notes and learned routines. No sync or encryption
is provided. Avoid sensitive data. The Windows classic policy is separate.

More commands: "save note: buy tea", "copy: meeting at ten",
"draft email: meeting at ten", "search for hiking trails", "map: Pokhara".
On Apple devices try "run shortcut: Morning" for an existing trusted
shortcut named Morning. Review the shortcut first. Android maps use a
geo intent in a compatible browser. The receiving app must be installed.
Handoffs may be blocked. Email drafts have no recipient or auto-send.
Search, maps and other external actions share their input with the
destination. The browser may send voice audio to a speech provider.
Use keyboard dictation if Speak is unavailable. Clipboard and speech
can require HTTPS or localhost. Commands use English phrase matching.
The portable edition cannot see other apps, click their controls or
confirm external results automatically. Teach builds a sequence from
available actions. Native checkbox control and Windows Classic are separate tools.

VERIFICATION
python -m unittest runs Python tests. With recent Node.js, run
node test_engine.js and node test_ui.js for command and simulated UI
tests. Real devices, browser rendering, native handoffs, speech and
microphone permissions require live checks.

--------------------------------------------------------------------
WINDOWS CLASSIC   |   Existing desktop controls and Calculator skills

SETUP
Extract the whole ZIP to a writable folder. Use 64-bit Python 3.11 or
3.12 with Tcl/Tk on Windows 10/11. Double-click Setup.cmd once with
internet access. This builds a local virtual environment for UI Automation.
Open Start.cmd. Basic commands work without the extra packages.
No API key or GPU. The learning policy runs locally. Use one copy at a
time. Back up %LOCALAPPDATA%\FinchPC before using an older build again.

VOICE AND TEXT
Type a command and press Enter, or press Speak once and speak one phrase.
Voice uses Windows PowerShell and System.Speech with the default microphone
and installed desktop speech recognizer. Use an English recognizer and
allow desktop microphone access. Some Windows setups lack dictation support.
Finch does not save audio. Check the transcript and proposed steps.
Speak never starts execution. Practice mode starts on. Turn it off to
run live, then click Try plan and confirm. For Calculator and Notepad,
open the app first. Switch to it within four seconds after confirmation.
Hold Esc to stop desktop input. Keep hands off controls during replay.
Stopping cannot undo prior actions. Never use sensitive information.

WINDOWS ACCEPTANCE CHECKLIST (live Windows and microphone not tested here)
1. Say "open calculator" in Practice. Check the transcript, then run live.
2. In Standard Calculator, choose Inspect Calculator in Finch and return
   to Calculator. Confirm the list includes digits and arithmetic keys.
3. Say "calculate seven times eight" or enter "calculate 27 * 4".
   Confirm the preview, run and check 56 or 108 in Calculator and the
   verification message in Finch. This clears any current calculation.
   Supports two integers 0–999 with plus, minus or times. Number words
   zero through ten are accepted. Use English display formatting.
4. With a blank Notepad document, enter "type: Hello Finch". After OK
   click inside the blank document. Check text and punctuation. Use no
   selection, as typing replaces selected text. Only printable ASCII
   up to 240 characters is supported. No Enter, save or submit action.
5. In Finch enter "sample sum" and click Teach Calculator with Practice
   off. Switch to Standard Calculator. After four seconds hover over C
   and press F8. Finch clicks it. Wait for each action before repeating
   F8 over 2, +, 3 and =. Once 5 appears press F9. Confirm storage.
   Reset Calculator to 0. Say "sample sum", review, run and check 5.
   Use My skills to recall saved names. Reopen Finch to test persistence.
6. Repeat and hold Esc during countdown. Check no buttons are pressed.

LIMITS AND LEARNING
Desktop observation reads Windows accessibility controls, not pixels.
Names, IDs and layouts differ across versions. Unsupported controls can
stop a run. Focus checks reduce but cannot eliminate timing races.
Only Calculator demonstrations are supported, with 1–20 marked presses
beginning with C. Up to five alternatives per exact name and final display.
A learned name takes precedence over built-in commands without a colon.
Final display checks do not prove every intermediate step was correct.
The high-level policy chooses among demonstrations by learned return.
A lower-level Q table chooses click or accessibility invoke per step.
Outcomes update both after a completed attempt. Arithmetic uses a rule
planner with per-button reward estimates. No random live exploration.
Calculator training stores labels, result, step order and scores in the
same local policy file. Undo learning restores one previous update.
This is bounded automation, with no passive desktop or keyboard logging.

FIRST EXPERIMENT
1. Leave Practice mode checked. Enter "desk time" and choose Suggest.
2. Remove the suggested step. Select Calculator and click Add.
   Select Notepad and click Add. Click Teach plan.
3. Close and reopen Finch. Enter "desk time" again and choose Suggest.
   Both steps should appear. Try plan in practice mode and rate the plan.
4. To open the apps, uncheck Practice mode, suggest again and click
   Try plan. Review and confirm. Check the actual outcome before rating.
   Apps start asynchronously. A launch request does not verify success.
5. Wrong reduces the selected plan's score. Teach plan gives the exact
   correction. Undo learning restores the previous update only and
   cannot reverse actions taken on your PC.

TASKS
Open Notepad, Calculator, Paint, File Explorer or the Downloads folder.
Downloads assumes the default folder under your user profile.
Use "save note: Buy tea" to create a new UTF-8 text file.
Use "search web: Nepal weather" to send a Google query via your browser.
The first colon separates the task label from content. Labels without
content select app routines. Content selects note or search routines.
A plan with both uses the same content for both. Never put sensitive
information in searches. Up to five distinct steps per routine.
Unknown basic tasks still produce a best guess. Review every proposal.
Other apps have launch actions only. No shell commands are accepted.

LEARNING
A linear contextual bandit scores routines using hashed words, word
pairs and whole phrases. It starts with 7 x 4096 = 28,672 weights.
Adding a routine adds 4096 weights, up to 32 new routines. The policy
selects the highest score. User ratings perform reward-weighted
log-probability updates, and demonstrations train the selected target.
The last 24 other positive examples are replayed. A proposed update
is rejected if it loses a currently correct stored phrase (up to 128
positive examples). This checks recall, not generalization. The agent
learns which existing actions to use, not how to create new ones.
Use Wrong for incorrect plans, not temporary Windows errors.

LOCAL DATA
Open %LOCALAPPDATA%\FinchPC in Explorer. Notes are plain text in Notes.
policy.json and previous.json store weights, routine steps and hashed
task features. These features are not anonymous. For basic tasks, text after the colon
is excluded from training. Close Finch and delete both JSON files to
reset learning. This leaves your notes intact.

TESTS
Run python -m unittest -v in the extracted folder. Tests cover policy
updates, persistence, notes, validation and mocked search. They do not
launch Windows apps. The six-phrase test measures recall on the same
inputs used for teaching. Windows GUI and live launches require local
verification.
