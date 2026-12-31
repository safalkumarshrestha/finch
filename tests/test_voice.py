"""Speech is made by Windows reading text aloud, then fed in as if it came from a microphone. The real one stays off."""
import base64
import subprocess
import sys
import unittest
from unittest.mock import patch

from finch.apps import voice
try:
    import numpy
    import sounddevice
    from faster_whisper.utils import download_model
    download_model(voice.MODEL, local_files_only=True)
    READY = sys.platform == 'win32'
except Exception:       # packages or the model are missing
    READY = False

SAY = r"""
Add-Type -AssemblyName System.Speech
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
$m = New-Object IO.MemoryStream; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToAudioStream($m,$f)
$s.SpeakSsml('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">Turn off notifications <break time="600ms"/> and set the volume to forty.</speak>')
[Convert]::ToBase64String($m.ToArray())
"""


class Microphone:
    """Plays a recording, then quiet room noise for as long as anyone keeps listening."""
    sound, used = None, 0

    def __init__(self, samplerate, channels, dtype):
        Microphone.used = 0

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def read(self, count):
        noise = numpy.random.default_rng(self.used).normal(0, .002, count).astype('float32')
        part = self.sound[self.used:self.used + count]
        noise[:len(part)] += part
        Microphone.used += count
        return noise.reshape(-1, 1), False


@unittest.skipUnless(READY, 'Needs Windows, the voice packages and the speech model')
class Listening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made = subprocess.run(['powershell', '-NoProfile', '-Command', SAY], capture_output=True, text=True, check=True, timeout=30)
        speech = numpy.frombuffer(base64.b64decode(made.stdout), numpy.int16).astype('float32') / 32768
        cls.speech = numpy.concatenate([numpy.zeros(voice.RATE, 'float32'), speech])        # a second of thinking first

    def listen(self, sound, **options):
        Microphone.sound = sound
        with patch('sounddevice.InputStream', Microphone):
            return voice.listen(**options)

    def test_hears_past_a_short_pause_and_stops_by_itself(self):
        progress = []
        text = self.listen(self.speech, status=progress.append).lower()
        self.assertIn('turn off notifications', text)
        self.assertRegex(text, 'volume to (40|forty)')
        self.assertLess(Microphone.used, len(self.speech) + 2.5 * voice.RATE)
        self.assertEqual(progress, ['Listening. I stop when you do.', 'Writing it down...'])

    def test_silence_is_not_turned_into_words(self):
        with self.assertRaisesRegex(RuntimeError, 'No clear speech'):
            self.listen(numpy.zeros(0, 'float32'))

    def test_stop(self):
        with self.assertRaisesRegex(RuntimeError, 'Stopped'):
            self.listen(self.speech, stopped=lambda: Microphone.used > voice.RATE)

    def test_microphone_problem_is_explained(self):
        with patch('sounddevice.InputStream', side_effect=sounddevice.PortAudioError('no device')):
            with self.assertRaisesRegex(RuntimeError, 'Check your microphone'):
                voice.listen()


class Fallback(unittest.TestCase):
    def test_old_recogniser_is_used_without_the_packages(self):
        with patch.dict(sys.modules, faster_whisper=None), patch('finch.apps.voice.windows_listen', return_value='hello'):
            self.assertEqual(voice.listen(), 'hello')


if __name__ == '__main__':
    unittest.main()
