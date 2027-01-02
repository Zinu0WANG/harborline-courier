"""Nonblocking playback of the courier event sounds on Windows."""

import json
from pathlib import Path

from local_storage import write_json_atomically

try:
    import winsound
except ImportError:
    winsound = None


SOUND_ASSETS = Path(__file__).resolve().parent / 'assets'


class CourierAudio:
    def __init__(self, settings_path):
        self.settings_path = settings_path
        self.available = winsound is not None
        self.enabled = self.available
        if self.available:
            try:
                settings = json.loads(settings_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return
            if isinstance(settings, dict) and type(settings.get('enabled')) is bool:
                self.enabled = settings['enabled']

    def toggle(self):
        if not self.available:
            return
        self.enabled = not self.enabled
        if not self.enabled:
            self._play(None, 0)
        write_json_atomically(self.settings_path, {'enabled': self.enabled})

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
