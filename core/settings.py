import os
import json
from . import paths, secure

MODELS = ['gemini-flash-latest', 'gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash',
          'gemini-1.5-flash', 'gemini-1.5-pro']

DEFAULTS = dict(
    model='gemini-flash-latest', voice_female=True, voice_speed=1.0, tts_on=True,
    nickname='boss', birthday='', fav_color='', fav_song='', city='', sos_contact='',
    wake_word=False, care_on=True,
    care_morning='08:30', care_lunch='13:30', care_mood1='11:00', care_mood2='20:30',
    hydration_on=True, hydration_hours=2, sleep_on=True, sleep_time='23:00',
    api_key_enc='', models=MODELS,
)


class Settings:
    def __init__(self):
        self.d = dict(DEFAULTS)
        self.load()

    @property
    def _file(self):
        return os.path.join(paths.base(), 'settings.json')

    def load(self):
        try:
            with open(self._file, encoding='utf-8') as f:
                self.d.update(json.load(f))
        except Exception:
            pass

    def save(self):
        tmp = self._file + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self._file)

    def __getattr__(self, k):
        if k != 'd' and k in DEFAULTS:
            return self.d.get(k, DEFAULTS[k])
        raise AttributeError(k)

    @property
    def api_key(self):
        return secure.dec(self.d.get('api_key_enc', ''))

    def set_api_key(self, key):
        self.d['api_key_enc'] = secure.enc(key.strip())
        self.save()
