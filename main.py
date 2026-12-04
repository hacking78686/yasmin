import os
import re
import time
import threading
import datetime as dt

from kivy.lang import Builder
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.animation import Animation
from kivy.graphics import Color, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.properties import StringProperty, BooleanProperty, ListProperty, ObjectProperty
from kivy.uix.widget import Widget
from kivymd.app import MDApp
from kivymd.toast import toast
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDRaisedButton, MDFlatButton
from kivymd.uix.dialog import MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.screen import MDScreen
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.selectioncontrol import MDSwitch
from kivymd.uix.slider import MDSlider
from kivymd.uix.textfield import MDTextField

from core import db, droid, fmt, gemini, paths, scheduler, stocks
from core.brain import Brain
from core.settings import Settings

WAKE = re.compile(r'\b(hey |hi |hello )?(yesmin|yasmin|yasmine|yesmine|jasmin|jasmine)\b|\u092f\u0938\u094d\u092e\u093f\u0928|\u092f\u0947\u0938\u094d\u092e\u093f\u0928', re.I)
PERMS = ['android.permission.RECORD_AUDIO', 'android.permission.ACCESS_FINE_LOCATION',
         'android.permission.SEND_SMS', 'android.permission.POST_NOTIFICATIONS',
         'android.permission.READ_EXTERNAL_STORAGE', 'android.permission.WRITE_EXTERNAL_STORAGE']


def make_gradient():
    stops = [(0.45, 0.12, 0.45), (0.22, 0.07, 0.33), (0.10, 0.04, 0.18)]  # bottom -> top (purple-pink)
    buf = b''.join(bytes([int(r * 255), int(g * 255), int(b * 255), 255]) for r, g, b in stops)
    tex = Texture.create(size=(1, 3), colorfmt='rgba')
    tex.blit_buffer(buf, colorfmt='rgba', bufferfmt='ubyte')
    tex.mag_filter = 'linear'
    return tex


class Bubble(MDBoxLayout):
    text = StringProperty('')
    mine = BooleanProperty(False)
    code = BooleanProperty(False)


class MoodChart(Widget):
    data = ListProperty([])

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(data=self.redraw, pos=self.redraw, size=self.redraw)

    def redraw(self, *a):
        self.canvas.clear()
        n = len(self.data)
        if not n:
            return
        w = self.width / max(n, 4)
        with self.canvas:
            for i, (_, s) in enumerate(self.data):
                Color(0.95, 0.4 + s * 0.1, 0.85, 0.9)
                RoundedRectangle(pos=(self.x + i * w + w * 0.15, self.y), size=(w * 0.7, max(4, self.height * s / 5)),
                                 radius=[dp(5)])


class SplashScreen(MDScreen):
    pass


class MainScreen(MDScreen):
    pass


class YesminApp(MDApp):
    grad = ObjectProperty(None)

    # ------------------------------------------------------------ lifecycle
    def build(self):
        self.title = 'Yesmin AI'
        self.theme_cls.theme_style = 'Dark'
        self.theme_cls.primary_palette = 'Pink'
        Window.softinput_mode = 'below_target'
        self.grad = make_gradient()
        self.S = Settings()
        self.brain = None
        self.busy = self.listening = self.wake_on = False
        self.typing = None
        self.typing_ev = None
        self.market = 'NSE'
        self.fields = {}
        self.last_seen = 0
        self.last_sched = 0
        Builder.load_file('yesmin.kv')
        sm = MDScreenManager()
        sm.add_widget(SplashScreen())
        sm.add_widget(MainScreen())
        return sm

    @property
    def main(self):
        return self.root.get_screen('main')

    def splash_done(self):
        Clock.schedule_once(lambda dt_: setattr(self.root, 'current', 'main'), 1.6)

    def on_start(self):
        try:
            db.init()
            self.brain = Brain(self.S)
            self.build_settings()
            self.load_history()
            self.last_seen = db.max_id()
            if droid.ANDROID:
                from android.permissions import request_permissions
                request_permissions(PERMS)
                from android import AndroidService
                AndroidService('Yesmin AI', 'Yesmin tumhara dhyaan rakh rahi hai').start('go')
                threading.Thread(target=droid.warm_tts, daemon=True).start()
            Clock.schedule_interval(self.tick, 3)
            Clock.schedule_once(lambda d: self.wake_start(), 4)
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    def on_pause(self):
        self.wake_on = False
        return True

    def on_resume(self):
        self.wake_start()

    # ------------------------------------------------------------ helpers
    def toast(self, msg):
        Clock.schedule_once(lambda d: toast(fmt.strip_emoji(msg) if not droid.ANDROID else msg), 0)

    def set_status(self, s):
        self.main.ids.status.text = s

    def add_bubble(self, text, mine=False, code=False):
        b = Bubble(text=fmt.to_markup(text), mine=mine, code=code)
        self.main.ids.chat_box.add_widget(b)
        Clock.schedule_once(lambda d: setattr(self.main.ids.scroll, 'scroll_y', 0), 0.15)
        return b

    def load_history(self):
        rows = db.history(30)
        if not rows:
            n = self.S.nickname
            self.add_bubble(f'Hii {n}! Main Yesmin hu \U0001F49C Settings me Gemini API key daal do, phir baatein shuru!')
        for role, content in rows:
            self.add_bubble(content, mine=(role == 'user'))

    def pulse(self, on):
        img = self.main.ids.avatar
        Animation.cancel_all(img)
        if on:
            a = Animation(size=(dp(62), dp(62)), duration=.45) + Animation(size=(dp(52), dp(52)), duration=.45)
            a.repeat = True
            a.start(img)
        else:
            img.size = (dp(52), dp(52))

    def say(self, text):
        if not self.S.tts_on:
            return
        clean = fmt.plain_for_speech(text)
        self.pulse(True)

        def run():
            try:
                droid.speak(clean, self.S.voice_female, self.S.voice_speed)
                time.sleep(0.8)
                while droid.is_speaking():
                    time.sleep(0.3)
            finally:
                Clock.schedule_once(lambda d: self.pulse(False))
        threading.Thread(target=run, daemon=True).start()

    def show_typing(self, on):
        if on and self.typing is None:
            self.typing = self.add_bubble('Yesmin typing .')
            n = [0]

            def step(d):
                n[0] = (n[0] + 1) % 3
                self.typing.text = 'Yesmin typing ' + '. ' * (n[0] + 1)
            self.typing_ev = Clock.schedule_interval(step, 0.4)
        elif not on and self.typing is not None:
            self.typing_ev.cancel()
            self.main.ids.chat_box.remove_widget(self.typing)
            self.typing = None

    # ------------------------------------------------------------ chat
    def send(self, text=None):
        try:
            box = self.main.ids.input
            text = (text if isinstance(text, str) else box.text).strip()
            if not text or self.busy:
                return
            box.text = ''
            droid.vibrate(30)
            self.busy = True
            self.add_bubble(text, mine=True)
            self.show_typing(True)
            threading.Thread(target=self._work, args=(text,), daemon=True).start()
        except Exception as e:
            self.busy = False
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    def _work(self, text):
        try:
            reply = self.brain.handle(text)
        except Exception as e:
            reply = f'Oops {self.S.nickname}, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?'
        Clock.schedule_once(lambda d: self._done(reply))

    def _done(self, reply):
        self.show_typing(False)
        self.busy = False
        self.add_bubble(reply, code=bool(fmt.code_blocks(reply)))
        self.say(reply)
        self.last_seen = db.max_id()

    def save_snippet(self):
        try:
            msg = self.brain.save_snippet()
            self.toast(msg.split('\n')[0])
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    # ------------------------------------------------------------ voice
    def mic(self):
        if self.listening:
            return
        self.listening = True
        self.set_status('sun rahi hu...')

        def end():
            self.listening = False
            self.set_status('online')
        droid.listen(lambda t: Clock.schedule_once(lambda d: (end(), self.send(t))),
                     lambda e: Clock.schedule_once(lambda d: (end(), self.toast('Oops boss, suna nahi \U0001F648 \u2014 dobara bolo?'))))

    def wake_start(self):
        if self.S.wake_word and not self.wake_on:
            self.wake_on = True
            self._wake_cycle()

    def _wake_cycle(self, *a):
        if not (self.wake_on and self.S.wake_word):
            self.wake_on = False
            return
        if self.busy or self.listening or droid.is_speaking():
            Clock.schedule_once(self._wake_cycle, 1.5)
            return
        droid.listen(self._wake_heard, lambda e: Clock.schedule_once(self._wake_cycle, 1.2))

    def _wake_heard(self, text):
        def go(d):
            m = WAKE.search(text)
            if m:
                cmd = (text[:m.start()] + ' ' + text[m.end():]).strip(' ,.')
                if cmd:
                    self.send(cmd)
                else:
                    self.add_bubble(f'Haan {self.S.nickname}, bolo?')
                    self.say(f'Haan {self.S.nickname}, bolo?')
                    Clock.schedule_once(lambda x: self.mic(), 2.2)
            Clock.schedule_once(self._wake_cycle, 2.5)
        Clock.schedule_once(go)

    # ------------------------------------------------------------ background tick
    def tick(self, d):
        try:
            if not droid.ANDROID and time.time() - self.last_sched > 30:
                self.last_sched = time.time()
                scheduler.run_once(self.S, droid.notify)
            for rid, msg in db.care_since(self.last_seen):
                self.last_seen = rid
                self.add_bubble(msg)
                self.say(msg)
            self.last_seen = max(self.last_seen, 0)
        except Exception:
            pass

    # ------------------------------------------------------------ stocks
    def open_market_menu(self):
        items = [{'text': m, 'on_release': (lambda x=m: self.pick_market(x))} for m in ('NSE', 'BSE', 'NASDAQ/NYSE', 'Crypto')]
        self.mkt_menu = MDDropdownMenu(caller=self.main.ids.market_btn, items=items, width_mult=3)
        self.mkt_menu.open()

    def pick_market(self, m):
        self.market = m
        self.main.ids.market_btn.text = f'Market: {m}'
        self.mkt_menu.dismiss()

    def stock_go(self):
        t = self.main.ids.ticker.text.strip()
        if not t:
            self.toast('Oops boss, pehle ticker to batao \U0001F648')
            return
        self.main.ids.stock_voice.text = 'Yesmin dekh rahi hai...'
        self.main.ids.stock_data.text = ''

        def run():
            try:
                d = stocks.analyze(stocks.to_symbol(t, self.market.split('/')[0]))
                voice = self.brain.stock_voice(d).split('\n\n')[0]
                data = stocks.format(d)
            except Exception as e:
                voice, data = f'Oops {self.S.nickname}, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?', ''
            Clock.schedule_once(lambda x: self._stock_done(voice, data))
        threading.Thread(target=run, daemon=True).start()

    def _stock_done(self, voice, data):
        self.main.ids.stock_voice.text = fmt.to_markup(voice)
        self.main.ids.stock_data.text = data
        if 'Oops' not in voice:
            self.say(voice)

    # ------------------------------------------------------------ memory tab
    def refresh_memory(self):
        try:
            ids = self.main.ids
            f = db.all_facts()
            ids.facts_lbl.text = '\n'.join(f'\u2022 {k}: {v}' for k, v in f) or 'Abhi kuch nahi - mujhse baatein karo!'
            r = db.pending_reminders()
            ids.rem_lbl.text = '\n'.join(f"\u2022 {x['due_time'][:16]}  {x['text']}" for x in r) or 'Koi pending reminder nahi.'
            n = db.notes(10)
            ids.notes_lbl.text = '\n'.join(f'\u2022 {x}' for _, x in n) or 'Koi note nahi.'
            ids.chart.data = db.mood_series(7)
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    def log_mood(self, s):
        try:
            db.add_mood(s, 'manual')
            self.refresh_memory()
            self.toast('Mood save kar liya')
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    # ------------------------------------------------------------ settings
    def build_settings(self):
        box = self.main.ids.settings_box
        box.clear_widgets()
        self.fields = {}
        S = self.S
        self.model_choice = S.model

        def title(t):
            box.add_widget(MDLabel(text=t, font_style='H6', adaptive_height=True, theme_text_color='Custom',
                                   text_color=(1, 0.7, 0.9, 1)))

        def field(key, label, kind='text', pw=False, hint=None):
            val = '' if kind == 'secret' else str(S.d.get(key, ''))
            f = MDTextField(hint_text=hint or label, text=val, password=pw, mode='rectangle',
                            size_hint_y=None, height=dp(60))
            box.add_widget(f)
            self.fields[key] = (kind, f)

        def switch(key, label):
            row = MDBoxLayout(size_hint_y=None, height=dp(48))
            row.add_widget(MDLabel(text=label))
            sw = MDSwitch(active=bool(S.d.get(key)), pos_hint={'center_y': .5})
            row.add_widget(sw)
            box.add_widget(row)
            self.fields[key] = ('bool', sw)

        title('Gemini brain')
        field('api_key', 'API key', 'secret', True,
              'Gemini API key (saved)' if S.api_key else 'Gemini API key paste karo')
        self.model_btn = MDRaisedButton(text=f'Model: {S.model}', on_release=lambda x: self.open_model_menu())
        box.add_widget(self.model_btn)
        box.add_widget(MDFlatButton(text='Refresh models', on_release=lambda x: self.refresh_models()))
        title('Voice')
        switch('tts_on', 'Yesmin bolke jawab de')
        switch('voice_female', 'Female voice')
        box.add_widget(MDLabel(text='Speed', adaptive_height=True))
        sl = MDSlider(min=0.5, max=1.5, value=float(S.voice_speed), step=0.05, size_hint_y=None, height=dp(40))
        box.add_widget(sl)
        self.fields['voice_speed'] = ('float', sl)
        switch('wake_word', 'Wake word "Hey Yesmin" (app khula ho)')
        title('About you')
        field('nickname', 'Nickname')
        field('birthday', 'Birthday (e.g. 12 Aug)')
        field('fav_color', 'Favorite color')
        field('fav_song', 'Favorite song')
        field('city', 'City (weather ke liye)')
        field('sos_contact', 'SOS contact number (+91...)')
        title('Care & wellness')
        switch('care_on', 'Daily check-ins + mood 2x')
        field('care_morning', 'Morning (HH:MM)', 'time')
        field('care_lunch', 'Lunch (HH:MM)', 'time')
        field('care_mood1', 'Mood check 1 (HH:MM)', 'time')
        field('care_mood2', 'Mood check 2 (HH:MM)', 'time')
        switch('hydration_on', 'Hydration reminder')
        field('hydration_hours', 'Every N hours', 'int')
        switch('sleep_on', 'Sleep reminder')
        field('sleep_time', 'Sleep time (HH:MM)', 'time')
        box.add_widget(MDRaisedButton(text='Save settings', md_bg_color=(0.75, 0.3, 0.9, 1),
                                      on_release=lambda x: self.save_settings()))
        title('Data & memory')
        box.add_widget(MDFlatButton(text='Export memory.db', on_release=lambda x: self.export_db()))
        box.add_widget(MDFlatButton(text='Import memory.db', on_release=lambda x: self.import_db()))
        box.add_widget(MDFlatButton(text='Clear all memory', theme_text_color='Custom', text_color=(1, .4, .5, 1),
                                    on_release=lambda x: self.confirm_clear()))
        title('About')
        box.add_widget(MDLabel(adaptive_height=True, text=(
            'Yesmin AI v1.0.0\nAapka data sirf phone me rehta hai, cloud par nahi jaata '
            'except Gemini API calls.\n'
            f'Files: {paths.ext_dir()}')))

    def open_model_menu(self):
        items = [{'text': m, 'on_release': (lambda x=m: self.pick_model(x))} for m in self.S.models]
        self.model_menu = MDDropdownMenu(caller=self.model_btn, items=items, width_mult=5)
        self.model_menu.open()

    def pick_model(self, m):
        self.model_choice = m
        self.model_btn.text = f'Model: {m}'
        self.model_menu.dismiss()

    def refresh_models(self):
        def run():
            try:
                ms = gemini.list_models(self.S.api_key)
                if ms:
                    self.S.d['models'] = ms
                    self.S.save()
                self.toast(f'{len(ms)} models mil gaye \U0001F49C')
            except Exception as e:
                self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')
        threading.Thread(target=run, daemon=True).start()

    def save_settings(self):
        try:
            for k, (kind, w) in self.fields.items():
                if kind == 'bool':
                    v = bool(w.active)
                elif kind == 'float':
                    v = round(float(w.value), 2)
                elif kind == 'int':
                    v = max(1, int(w.text or 2))
                elif kind == 'time':
                    m = re.fullmatch(r'\s*([01]?\d|2[0-3]):([0-5]\d)\s*', w.text)
                    if not m:
                        self.toast(f'Oops boss, "{w.hint_text}" ka time galat hai \U0001F648 HH:MM me likho')
                        return
                    v = f'{int(m.group(1)):02d}:{m.group(2)}'
                elif kind == 'secret':
                    if w.text.strip():
                        self.S.set_api_key(w.text)
                        w.text = ''
                        w.hint_text = 'Gemini API key (saved)'
                    continue
                else:
                    v = w.text.strip()
                self.S.d[k] = v
            self.S.d['model'] = self.model_choice
            self.S.save()
            for key, name in (('nickname', 'nickname'), ('birthday', 'birthday'),
                              ('fav_color', 'favorite_color'), ('fav_song', 'favorite_song')):
                if self.S.d.get(key):
                    db.save_fact(name, self.S.d[key])
            self.toast('Settings save ho gayi \U0001F49C')
            self.wake_on = False
            self.wake_start()
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    def export_db(self):
        try:
            p = os.path.join(paths.ext_dir(), 'yesmin_memory.db')
            db.export_to(p)
            self.toast(f'Export ho gaya: {p}')
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    def import_db(self):
        try:
            p = os.path.join(paths.ext_dir(), 'yesmin_memory.db')
            if not os.path.exists(p):
                self.toast(f'Oops boss, ye file rakho pehle \U0001F648 {p}')
                return
            db.import_from(p)
            self.refresh_memory()
            self.toast('Memory import ho gayi \U0001F49C')
        except Exception as e:
            self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')

    def confirm_clear(self):
        def yes(x):
            try:
                db.clear_all()
                self.main.ids.chat_box.clear_widgets()
                self.refresh_memory()
                self.toast('Sab yaadein mita di \U0001F97A')
            except Exception as e:
                self.toast(f'Oops boss, thoda issue aa gaya \U0001F648 \u2014 {e}. Dobara try karo?')
            self.dlg.dismiss()
        self.dlg = MDDialog(title='Sab bhool jaun?', text='Chat, facts, reminders, moods, notes - sab delete ho jayega.',
                            buttons=[MDFlatButton(text='Nahi', on_release=lambda x: self.dlg.dismiss()),
                                     MDFlatButton(text='Haan, clear', on_release=yes)])
        self.dlg.open()


if __name__ == '__main__':
    YesminApp().run()
