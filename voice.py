import subprocess
import os
from pathlib import Path

SCRIPT=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$r = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
try {
  $r.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
  $r.SetInputToDefaultAudioDevice()
  $v=$r.Recognize([TimeSpan]::FromSeconds(7))
  if ($v -and $v.Confidence -ge 0.35) { [Console]::WriteLine($v.Text) }
} finally { $r.Dispose() }
"""

def listen():
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    p=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',SCRIPT],
        capture_output=True,encoding='utf-8',errors='replace',timeout=20,creationflags=0x08000000)
    if p.returncode:
        raise RuntimeError('Check your default microphone and Windows desktop speech recognizer. '+p.stderr[:240])
    if not p.stdout.strip(): raise RuntimeError('No clear speech heard. Try again or type.')
    return p.stdout.strip()
