FINCH 3.35   /   Native inspection and reviewed control
These are source adapters. There is no signed APK, IPA or auto-installer.
The desktop inspector and exported JSON are read-only. The separate
desktop routine panel and Android service can apply reviewed changes
to named checkboxes and radio options. Desktop also supports tabs.
Android supports switches. See the top of ../README.txt for sequence
instructions. Use stable visible labels. The Qt adapter is in-process.
iOS includes task and ledger report previews that require user review.
 They do not execute imported snapshot files. Visibility is estimated from accessibility
metadata. Apps can hide or mislabel controls. Results can be incomplete.
Use a non-sensitive window first. Button names may reveal private data.
Exported JSON is plaintext. Review and delete it when finished.

DESKTOP ROUTINES
Use the inspection prerequisites below, including Python with Tk.
On macOS also install pyobjc-framework-Cocoa in the same environment.
Run Portable with that Python. Say or type "desktop routines", preview
and run. Alternatively run python Native/controls.py directly (use the
Setup.cmd virtual environment on Windows).
1. Open a non-sensitive settings window with ordinary named checkboxes.
2. Scan window, confirm and switch to it within five seconds. The panel
   lists proposed changes opposite to the states seen at scan time.
3. Select up to eight rows and save a named routine. The panel stores
   the executable path or macOS bundle ID, labels, control IDs and goals
   in ~/.finch/controls.json. This plaintext library is separate from
   Portable. Run one instance at a time.
4. Choose a saved routine, review each value and confirm. Return to
   the correct window within five seconds. Keep that window active.
   Focus loss stops upcoming steps when detected. A change in progress
   may finish. Previous changes are not automatically reversed.
5. Run the same routine again to check that satisfied states are skipped.
The panel re-reads the live tree before and after each change. Missing,
duplicate, mixed or disabled controls stop the routine. Applications
can reuse labels between windows. Inspect the target yourself and
avoid security, payment, permission and account settings. No setting
is changed merely by launching the panel. Custom controls, browser
documents and large trees can be unsupported.

DESKTOP INSPECTION
From the extracted Finch directory, open Portable and leave its terminal
running. Use a second terminal for inspection. No server endpoint can
request a capture. Desktop inspection needs Python 3.10+.
  Windows: Run Setup.cmd once. In Command Prompt run
    .venv\Scripts\python.exe Native\inspect_app.py
  macOS: Use a virtual environment and run
    python3 -m pip install pyobjc-framework-ApplicationServices
    python3 Native/inspect_app.py
    Allow Accessibility for the terminal or Python host in System Settings.
    Revoke this access after testing if you no longer use the adapter.
  Linux: Run from a graphical login with AT-SPI enabled and libatspi.so.0
    installed. On Debian-family systems look for libatspi2.0-0 or its
    distribution equivalent. Then run
    python3 Native/inspect_app.py

Type READ and switch within five seconds to a simple application, such as
Calculator. Keep that window active until inspection finishes. Return
to the terminal and type SAVE to create a uniquely named file in your
current folder. If focus changed during capture the script discards the
result when detected. It checks at the beginning and end. Inspect only
one window at a time. The reader caps traversal at 600 visited nodes,
64 children per node and 150 returned controls. It skips input fields
and document subtrees, so web pages and custom canvases may yield none.

SHARED MOBILE INTERFACE
Keep the whole extracted Finch folder together, including Portable.
The Android and iOS builds reference it directly. The optional Reader
does not need to be enabled for ordinary task and note commands. Android:
select Open Finch agent. iOS: select Agent. The embedded interfaces use
keyboard dictation. Routines can be transferred by selecting Export JSON,
copying the text and pasting it on another device for review. File upload,
background workers and persistent storage depend on the installed web
view. Android does not implement a native web file picker. Use the browser
edition for file-based workflows. Desktop OCR is not bundled on mobile.
The WebView libraries and native Shortcuts notes are stored separately.

ANDROID SOURCE   /   Android 11 or later
Open Native/Android in Android Studio. Select JDK 17, SDK 35 and local
Gradle 8.9 (or generate the wrapper with gradle wrapper --gradle-version
8.9). Sync and run the app module on your own test device. No network
permission is requested. This prototype is intended for local testing.
1. Open Finch Reader. Read the disclosure. The optional service needs
   permission to inspect window content. Enable it in Accessibility
   settings and assign the accessibility button shortcut to Finch Reader.
   Device policy or OEM settings can prevent this. Do not bypass them.
2. Open a non-sensitive native app with standard buttons. Use the assigned
   accessibility button. Return to Finch Reader and review the JSON.
3. For an eligible checkbox, switch or radio option with a resource ID and text, review
   the app and exact proposed value in Finch Reader. Choose Prepare once,
   return to the original window and press the assigned shortcut again
   within 30 seconds. This sends at most one click and checks the result.
   Use Discard to cancel, or let the request expire. No changes run in
   the background. Repeated IDs, app changes or window changes stop it.
4. Export via the document picker, or Discard. The in-memory snapshot can
   disappear when the process exits. Disable the service when finished.
Only visible native buttons, image buttons, switches, radio options and checkboxes are supported.
The service ignores event content. It reads on a shortcut press and
during verification of a user-requested change. To build a debug APK
from the extracted Finch directory run python build_mobile.py android
with Gradle 8.9 and the Android SDK configured. Dependencies may require
internet access. The output path is printed on success.

iOS SOURCE   /   iOS 16 or later
In Native/iOS run xcodegen generate with XcodeGen installed, or create an
iOS SwiftUI project in Xcode and replace its generated app and content view
with FinchReader.swift and AgentView.swift (one @main only). For manual
setup add ../../Portable as a folder reference to the target resources
so the Portable directory name survives. Select your team and a unique
bundle ID before running. On macOS with Xcode and XcodeGen installed,
run python3 build_mobile.py ios for an unsigned simulator build.
Use Preview Finch command in Shortcuts to stage a draft, open the Agent
tab, then choose Load preview or Discard. A pending command is stored
in local app preferences until loaded, replaced or discarded. Loading
only previews the command. Run still requires your approval.
The app also exposes Save Finch note and List Finch
actions through App Intents. In Shortcuts, add List Finch actions followed
by Copy to Clipboard or Save File. Alternatively tap List Finch actions in
Finch Reader and select the JSON text. Notes are local to the native app,
separate from Portable. The action catalog contains no note text and is
not a scan of the current screen or other apps.

VIEWER
In Finch Portable scroll to Native snapshot. Choose JSON or expand Paste
snapshot text, paste the output and choose Inspect text. Check scope,
count, control names, roles and availability. Clear removes the local
preview. Loading a snapshot does not create a routine or save it in
browser storage. Avoid untrusted hosts and shared clipboard services.
Use the desktop loopback launcher or trusted HTTPS for private labels.
The viewer accepts finch.screen.1, up to 150 controls and 512 KiB.
A native snapshot and a Finch routine are different file formats.

VERIFICATION
This build was checked with synthetic control trees, mock browser profiles
and schema tests. Linux enum bindings loaded. A live session bus was
unavailable. Android and Apple sources require their respective SDKs.
Check each target on-device before relying on it.
