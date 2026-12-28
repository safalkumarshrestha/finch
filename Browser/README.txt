FINCH 1.3   /   DESKTOP BROWSER EXTENSION

Setup
Extract Finch.zip. Open chrome://extensions or edge://extensions.
If permitted, enable developer mode, choose Load unpacked and select
the Browser directory containing manifest.json. Pin Finch form routines.
This is a local unpacked extension. No store account or publishing step
is included. The browser must support Manifest V3 and document targeting.

First run
1. Start Portable with Portable.cmd or python3 portable.py. Under Agent,
   open the practice form. Alternatively visit
   http://127.0.0.1:8765/practice.html while Portable is running.
2. Open the extension from the toolbar and choose Scan this tab.
3. Add Topic, Sort order (Newest first) and Compact rows (On). Name
   the routine Reading and save it locally. Provide a sample topic.
4. Choose Review draft and verify the page and desired edits. Apply edits.
   Keep the popup open until the final check. Check the form summary.
5. Reset the example and choose Move fields. Open Finch again, scan,
   load Reading and enter a new topic. Review and apply. The same labels
   and control IDs should work in the new order.

Use a voice or text command
1. In the same desktop profile, open this extension and expand Connect
   Finch Portable. Copy its ID. Only use the ID of your Finch install.
2. Start Portable and reload http://127.0.0.1:8765/ after installing or
   updating the extension. Under Agent > Browser routines, paste the ID
   and press Connect. The ID is saved locally. This feature is disabled
   for phone previews, hosted copies and other addresses.
3. On Command, say "Browser Reading with Mars" or type "Browser Reading:
   Mars". Use the name you saved in the practice example. Check the
   transcript and choose Send for review. The prefix Browser is reserved
   for the extension when linked. Without a search field, use just the
   routine name after Browser.
4. Within two minutes open the destination tab, open the extension and
   choose Scan this tab > Use Finch command. Confirm the page and values
   before pressing Apply edits. Nothing is applied automatically. If
   needed, edit the command in the popup and click Preview command.
   You can also type "Reading: Mars" in the popup without linking.
5. Agent > Clear pending cancels an unclaimed command. Disconnect removes
   the local ID and attempts to cancel pending text. Neither action
   retracts a command already loaded in a popup. Close that popup to stop.
   The command is claimed once, even if no routine matches this page.
   Names are matched within the current origin and path. If multiple
   sites use the same routine name, check the intended site carefully.

Only the main Portable page at the exact local address above or its
/index.html path can stage a message. Do not run untrusted software on
this port. The background worker accepts ping, stage and cancel. It has
no tab scripting calls. One pending command is held in browser session
storage, replaced on a new send and removed on claim or cancellation.
After 120 seconds it is invalid but may remain in session storage until
the next claim, cancellation, replacement or browser session end.
The language service used by your browser may process speech remotely.
Do not speak or enter sensitive text. No routine data is sent back to
Portable. Routines on different pages remain separate.

Scope and data
Only the chosen tab's main document is inspected. No persistent host
permissions, no background page scans. The popup
requests activeTab, scripting and local extension storage. Routines save
the origin and path (not URL parameters), routine name, field IDs, labels
and checkbox/dropdown goals. Search values are supplied for each run
and excluded from the saved routine. The page can read them. Site paths,
labels and options can contain private data. Use non-sensitive forms
only. Delete routines from the popup while on the matching page, or
remove the extension to remove its local storage.

Only labeled visible native HTML checkboxes, single-choice selects and
empty search fields qualify. No password editing, general text entry,
submit action, cross-frame traversal, shadow DOM or custom widget support.
Forms containing a password or payment autocomplete input are skipped.
The filters cannot identify every sensitive field. A site can submit,
autosave or perform other actions when a control changes. Do not use
this on payment, identity, account, permission or other sensitive pages.

All selected fields must be present at preview time. Finch checks the
document, URL, control labels and identifiers, availability, current
values and previous edits between steps. Changed or ambiguous targets
can stop a run. No automatic retry or undo. Stop or close the popup to
cancel future steps. Earlier changes can remain. Verification checks
the DOM after a short wait. It cannot prove server-side persistence.

Testing
Run node test_browser.js and node test_popup.js in the parent folder.
For the optional DOM smoke test install Playwright for Python and its
Chromium binary in your own environment. Run python browser_check.py.
Set FINCH_CHROMIUM to a compatible existing executable if needed.
The smoke test uses only the local practice form. Check the installed
extension popup manually for browser permissions and toolbar behavior.
