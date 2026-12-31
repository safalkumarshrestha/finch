"""Listen for one spoken instruction. The speech model runs on this PC, and no sound is saved or sent anywhere."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

MODEL, RATE = 'small.en', 16000         # English only. 'small' knows many languages but is a little less accurate
PAUSE, WAIT, LONGEST = 1.0, 8, 30       # seconds: silence that ends an instruction, wait for a first word, upper limit
NOTHING = 'No clear speech heard. Try again or type.'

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


def listen(status=lambda text: None, stopped=lambda: False):
    """Return what was said. status receives progress for the screen, stopped() ends listening early."""
    try:
        import faster_whisper, sounddevice
    except ImportError:
        return windows_listen()
    with ThreadPoolExecutor(1) as pool:
        model = pool.submit(_model)         # loads while the person is talking
        try:
            sound = _record(status, stopped)
        except sounddevice.PortAudioError as e:
            raise RuntimeError(f'Check your microphone, and that Windows lets desktop apps use it. ({e})') from e
        status('Writing it down...')
        parts, _ = model.result().transcribe(sound, language='en', condition_on_previous_text=False)
        text = ' '.join(p.text.strip() for p in parts)
    if not text:
        raise RuntimeError(NOTHING)
    return text


@lru_cache(1)
def _model():
    from faster_whisper import WhisperModel
    options = dict(device='cpu', compute_type='int8', cpu_threads=min(8, os.cpu_count() or 4))
    try:
        return WhisperModel(MODEL, local_files_only=True, **options)
    except Exception:       # not on this PC yet, so download it once (about 500 MB)
        return WhisperModel(MODEL, **options)


def _record(status, stopped):
    """Record until the person has said something and then gone quiet."""
    import numpy
    import sounddevice
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    options = VadOptions(min_silence_duration_ms=int(PAUSE * 1000), min_speech_duration_ms=250, speech_pad_ms=100)
    sound, spoken = numpy.zeros(0, 'float32'), False
    with sounddevice.InputStream(samplerate=RATE, channels=1, dtype='float32') as microphone:
        status('Listening. I stop when you do.')
        while len(sound) < LONGEST * RATE:
            if stopped():
                raise RuntimeError('Stopped.')
            sound = numpy.append(sound, microphone.read(RATE * 3 // 10)[0])
            recent = sound[-4 * RATE:]
            speech = get_speech_timestamps(recent, options)
            spoken = spoken or bool(speech)
            if spoken and (not speech or speech[-1]['end'] < len(recent) - PAUSE * RATE * .8):
                return sound
            if not spoken and len(sound) > WAIT * RATE:
                raise RuntimeError(NOTHING)
    return sound


def windows_listen():
    """The recogniser built into Windows. Far less accurate, used only when the speech model is not installed."""
    if sys.platform != 'win32':
        raise RuntimeError('Install faster-whisper and sounddevice for voice input on this platform.')
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    p=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',SCRIPT],
        capture_output=True,encoding='utf-8',errors='replace',timeout=20,creationflags=0x08000000)
    if p.returncode:
        raise RuntimeError('Check your default microphone and Windows desktop speech recognizer. '+p.stderr[:240])
    if not p.stdout.strip(): raise RuntimeError(NOTHING)
    return p.stdout.strip()
