"""Platform layer: pyjnius on Android, termux-api commands when running inside Termux."""
import os
import time
import subprocess
import threading

ANDROID = 'ANDROID_ARGUMENT' in os.environ

if ANDROID:
    from jnius import autoclass, PythonJavaClass, java_method
    from android.runnable import run_on_ui_thread
else:
    def run_on_ui_thread(f):
        return f


def _sh(args, timeout=20):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout or '').strip()
    except Exception:
        return False, ''


def _ctx():
    try:
        a = autoclass('org.kivy.android.PythonActivity').mActivity
        if a:
            return a
    except Exception:
        pass
    return autoclass('org.kivy.android.PythonService').mService


# ------------------------------------------------------------------ TTS
_tts = {'obj': None, 'ready': False, 'l': None, 'proc': None}

if ANDROID:
    class _InitL(PythonJavaClass):
        __javainterfaces__ = ['android/speech/tts/TextToSpeech$OnInitListener']
        __javacontext__ = 'app'

        def __init__(self, cb):
            super().__init__()
            self.cb = cb

        @java_method('(I)V')
        def onInit(self, status):
            self.cb(status)

    class _RecL(PythonJavaClass):
        __javainterfaces__ = ['android/speech/RecognitionListener']
        __javacontext__ = 'app'

        def __init__(self, ok, err):
            super().__init__()
            self.ok, self.err = ok, err

        @java_method('(Landroid/os/Bundle;)V')
        def onReadyForSpeech(self, b):
            pass

        @java_method('()V')
        def onBeginningOfSpeech(self):
            pass

        @java_method('(F)V')
        def onRmsChanged(self, v):
            pass

        @java_method('([B)V')
        def onBufferReceived(self, b):
            pass

        @java_method('()V')
        def onEndOfSpeech(self):
            pass

        @java_method('(I)V')
        def onError(self, e):
            self.err(str(e))

        @java_method('(Landroid/os/Bundle;)V')
        def onResults(self, b):
            try:
                lst = b.getStringArrayList('results_recognition')
                if lst is not None and lst.size() > 0:
                    self.ok(str(lst.get(0)))
                    return
            except Exception:
                pass
            self.err('empty')

        @java_method('(Landroid/os/Bundle;)V')
        def onPartialResults(self, b):
            pass

        @java_method('(ILandroid/os/Bundle;)V')
        def onEvent(self, i, b):
            pass


def warm_tts():
    if not ANDROID or _tts['obj'] is not None:
        return
    TTS = autoclass('android.speech.tts.TextToSpeech')
    _tts['l'] = _InitL(lambda st: _tts.__setitem__('ready', st == 0))
    _tts['obj'] = TTS(_ctx(), _tts['l'])


def _pick_voice(t, female):
    try:
        it = t.getVoices().iterator()
        best, top = None, 0
        while it.hasNext():
            v = it.next()
            name = str(v.getName()).lower()
            loc = str(v.getLocale().toString()).lower()
            s = 3 if loc.startswith('hi_in') else 2 if loc.startswith('en_in') else 1 if loc.startswith('en') else 0
            if not s:
                continue
            if female and 'female' in name:
                s += 2
            if female and 'male' in name and 'female' not in name:
                s -= 2
            if s > top:
                best, top = v, s
        if best is not None:
            t.setVoice(best)
    except Exception:
        pass


def speak(text, female=True, rate=1.0):
    """Blocking-ish; call from a worker thread."""
    if not text:
        return False
    if ANDROID:
        warm_tts()
        for _ in range(40):
            if _tts['ready']:
                break
            time.sleep(0.1)
        if not _tts['ready']:
            return False
        t = _tts['obj']
        t.setSpeechRate(float(rate))
        t.setPitch(1.18 if female else 0.85)
        _pick_voice(t, female)
        t.speak(text, 0, None, 'yesmin')
        return True
    try:
        _tts['proc'] = subprocess.Popen(['termux-tts-speak', '-r', str(rate), '-p', '1.2', text])
        return True
    except Exception:
        return False


def is_speaking():
    try:
        if ANDROID:
            return bool(_tts['obj'] is not None and _tts['obj'].isSpeaking())
        p = _tts['proc']
        return bool(p and p.poll() is None)
    except Exception:
        return False


# ------------------------------------------------------------------ STT
_rec = {'sr': None, 'l': None}


def listen(on_text, on_err, lang='hi-IN'):
    """Async. Calls on_text(str) or on_err(str)."""
    if not ANDROID:
        def run():
            ok, out = _sh(['termux-speech-to-text'], timeout=40)
            if ok and out:
                on_text(out)
            else:
                on_err('no speech')
        threading.Thread(target=run, daemon=True).start()
        return

    SR = autoclass('android.speech.SpeechRecognizer')
    Intent = autoclass('android.content.Intent')

    @run_on_ui_thread
    def destroy():
        try:
            if _rec['sr'] is not None:
                _rec['sr'].destroy()
        except Exception:
            pass
        _rec['sr'] = None

    @run_on_ui_thread
    def start():
        try:
            if not SR.isRecognitionAvailable(_ctx()):
                on_err('stt unavailable')
                return
            destroy_now()
            sr = SR.createSpeechRecognizer(_ctx())
            _rec['l'] = _RecL(lambda t: (destroy_now(), on_text(t)), lambda e: (destroy_now(), on_err(e)))
            sr.setRecognitionListener(_rec['l'])
            it = Intent('android.speech.action.RECOGNIZE_SPEECH')
            it.putExtra('android.speech.extra.LANGUAGE_MODEL', 'free_form')
            it.putExtra('android.speech.extra.LANGUAGE', lang)
            _rec['sr'] = sr
            sr.startListening(it)
        except Exception as e:
            on_err(str(e))

    def destroy_now():
        try:
            if _rec['sr'] is not None:
                _rec['sr'].destroy()
        except Exception:
            pass
        _rec['sr'] = None

    start()


# ------------------------------------------------------------------ system actions
def open_app(package, activity=None):
    try:
        if ANDROID:
            Intent = autoclass('android.content.Intent')
            ctx = _ctx()
            it = ctx.getPackageManager().getLaunchIntentForPackage(package)
            if it is None and activity:
                it = Intent()
                it.setClassName(package, activity)
            if it is None:
                return False
            it.addFlags(0x10000000)
            ctx.startActivity(it)
            return True
        if activity:
            ok, _ = _sh(['am', 'start', '-n', f'{package}/{activity}'])
            if ok:
                return True
        ok, _ = _sh(['monkey', '-p', package, '-c', 'android.intent.category.LAUNCHER', '1'])
        return ok
    except Exception:
        return False


def open_url(url):
    try:
        if ANDROID:
            Intent = autoclass('android.content.Intent')
            Uri = autoclass('android.net.Uri')
            it = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            it.addFlags(0x10000000)
            _ctx().startActivity(it)
            return True
        ok, _ = _sh(['am', 'start', '-a', 'android.intent.action.VIEW', '-d', url])
        return ok
    except Exception:
        return False


def set_alarm(hour, minute, label):
    try:
        if not ANDROID:
            return _sh(['am', 'start', '-a', 'android.intent.action.SET_ALARM', '--ei',
                        'android.intent.extra.alarm.HOUR', str(hour), '--ei',
                        'android.intent.extra.alarm.MINUTES', str(minute), '--ez',
                        'android.intent.extra.alarm.SKIP_UI', 'true'])[0]
        Intent = autoclass('android.content.Intent')
        it = Intent('android.intent.action.SET_ALARM')
        it.putExtra('android.intent.extra.alarm.HOUR', int(hour))
        it.putExtra('android.intent.extra.alarm.MINUTES', int(minute))
        it.putExtra('android.intent.extra.alarm.MESSAGE', str(label))
        it.putExtra('android.intent.extra.alarm.SKIP_UI', True)
        it.addFlags(0x10000000)
        _ctx().startActivity(it)
        return True
    except Exception:
        return False


def location():
    try:
        if ANDROID:
            lm = _ctx().getSystemService('location')
            for p in ('gps', 'network', 'passive'):
                loc = lm.getLastKnownLocation(p)
                if loc:
                    return loc.getLatitude(), loc.getLongitude()
            return None
        import json
        ok, out = _sh(['termux-location', '-p', 'network'], timeout=40)
        if ok:
            j = json.loads(out)
            return j['latitude'], j['longitude']
    except Exception:
        pass
    return None


def send_sms(number, text):
    try:
        if ANDROID:
            SmsManager = autoclass('android.telephony.SmsManager')
            sm = SmsManager.getDefault()
            sm.sendMultipartTextMessage(number, None, sm.divideMessage(text), None, None)
            return True
        return _sh(['termux-sms-send', '-n', number, text])[0]
    except Exception:
        return False


def vibrate(ms=35):
    try:
        if ANDROID:
            _ctx().getSystemService('vibrator').vibrate(int(ms))
        else:
            _sh(['termux-vibrate', '-d', str(ms)], timeout=5)
    except Exception:
        pass


def notify(title, text):
    try:
        if ANDROID:
            ctx = _ctx()
            nm = ctx.getSystemService('notification')
            NC = autoclass('android.app.NotificationChannel')
            nm.createNotificationChannel(NC('yesmin', 'Yesmin', 3))
            B = autoclass('android.app.Notification$Builder')
            b = B(ctx, 'yesmin')
            b.setContentTitle(title)
            b.setContentText(text)
            b.setStyle(autoclass('android.app.Notification$BigTextStyle')().bigText(text))
            b.setSmallIcon(ctx.getApplicationInfo().icon)
            b.setAutoCancel(True)
            nm.notify(int(time.time()) % 100000, b.build())
        else:
            _sh(['termux-notification', '--title', title, '--content', text], timeout=8)
    except Exception:
        pass
