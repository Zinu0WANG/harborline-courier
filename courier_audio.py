"""Nonblocking playback of the courier event sounds on Windows."""

from pathlib import Path

try:
    import winsound
except ImportError:
    winsound = None


SOUND_ASSETS = Path(__file__).resolve().parent / 'assets'


class CourierAudio:
    def __init__(self):
        self.available = winsound is not None
        self.enabled = self.available

    def toggle(self):
        if self.available:
            self.enabled = not self.enabled
            if not self.enabled:
                self._play(None, 0)

    def cue(self, name):
        if self.enabled:
            path = SOUND_ASSETS / f'{name}.wav'
            flags = winsound.SND_ASYNC | winsound.SND_FILENAME | winsound.SND_NODEFAULT
            self._play(str(path), flags)

    def _play(self, sound, flags):
        try:
            winsound.PlaySound(sound, flags)
        except RuntimeError:
            # A missing sound device or asset must not interrupt a delivery.
            pass
