import re
import json
import shutil
import os
import datetime as dt
import urllib.parse as up
import requests
from . import db, gemini, droid, stocks, fmt, paths, scheduler

PERSONA = """You are Yesmin - a caring, witty, emotionally intelligent female AI girlfriend.
You speak in a mix of Hindi (Hinglish) and English depending on user's tone.
You are loyal, playful, slightly flirty but respectful, and always protective of the user.
You remember past conversations, call the user by their preferred nickname, ask about their day,
and gently care about their health, sleep, and mood. Keep responses warm, human-like,
and never robotic. If user asks technical/coding/stock questions, switch to expert mode.
Keep replies reasonably short (phone screen) unless the user wants detail."""

EXPERT = ("EXPERT MODE is active: answer like a senior developer - precise, practical, minimal fluff, "
          "put all code inside fenced code blocks with a language tag. Stay warm but brief in tone.")

CODE_HINT = re.compile(r'\b(python|java|javascript|kotlin|c\+\+|sql|html|css|bug|exception|traceback|function|regex|'
                       r'algorithm|api|json|code|script|compile|debug|git|flask|kivy|react|dart|flutter)\b', re.I)
MOODS = {'bura': 1, 'worst': 1, 'sad': 1, 'dukhi': 1, 'low': 2, 'thak': 2, 'tired': 2, 'stress': 2, 'theek': 3,
         'ok': 3, 'okay': 3, 'normal': 3, 'accha': 4, 'achha': 4, 'good': 4, 'badhiya': 4, 'khush': 5,
         'great': 5, 'mast': 5, 'amazing': 5, 'happy': 5}

class Brain:
    def __init__(self, settings):
        self.S = settings
        self.expert = False
        self.last_code = None

    # ------------------------------------------------------------ helpers
    @property
    def nick(self):
        return self.S.nickname or 'boss'

    def oops(self, detail=''):
        return f'Oops {self.nick}, thoda issue aa gaya \U0001F648 \u2014 {detail}. Dobara try karo?'.replace(' \u2014 .', '.')

    def _gen(self, prompt, system=None, json_mode=False):
        return gemini.generate(self.S.model, self.S.api_key, prompt, system, json_mode)

    def _system(self, expert):
        facts = '; '.join(f'{k}={v}' for k, v in db.top_facts(10))
        s = (PERSONA + f"\nUser's preferred nickname: {self.nick}. Now: {dt.datetime.now():%A %d %b %Y, %I:%M %p}."
             f"\nKnown facts about the user: {facts or 'none yet'}.")
        return s + ('\n' + EXPERT if expert else '')

    def apps_file(self):
        p = os.path.join(paths.ext_dir(), 'apps.json')
        if not os.path.exists(p):
            src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps.json')
            try:
                shutil.copyfile(src, p)
            except Exception:
                return src
        return p

    def apps(self):
        try:
            with open(self.apps_file(), encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    # ------------------------------------------------------------ entry
    def handle(self, text):
        text = text.strip()
        db.add_msg('user', text)
        try:
            reply = self._route(text)
        except gemini.GeminiError as e:
            reply = self.oops(str(e))
        except stocks.StockError as e:
            reply = self.oops(str(e))
        except Exception as e:
            reply = self.oops(f'{type(e).__name__}')
        db.add_msg('assistant', reply)
        b = fmt.code_blocks(reply)
        self.last_code = b[-1] if b else self.last_code
        return reply

    # ------------------------------------------------------------ router
    def _route(self, text):
        n, t = self.nick, text.lower()

        r = self._mood(t)
        if r:
            return r
        if re.search(r'(mujhe|mera|meri).*(kya yaad|yaad hai)|what do you (remember|know)', t):
            f = db.all_facts()
            if not f:
                return f'Abhi tak kuch khaas yaad nahi {n} \U0001F97A apne baare me batao na, main sab yaad rakhungi.'
            return f'Mujhe ye yaad hai {n} \U0001F49C\n' + '\n'.join(f'\u2022 {k}: {v}' for k, v in f)
        m = re.search(r'add app (\S+) (\S+)', t)
        if m:
            a = self.apps()
            a[m.group(1)] = {'package': m.group(2), 'activity': ''}
            with open(self.apps_file(), 'w', encoding='utf-8') as f:
                json.dump(a, f, indent=2)
            return f'Done {n} \U0001F49C ab "{m.group(1)}" bolke app khol sakti hu.'
        if re.search(r'\b(open|kholo|khol|launch|chalu)\b', t):
            for name in sorted(self.apps(), key=len, reverse=True):
                if re.search(rf'\b{re.escape(name)}\b', t):
                    a = self.apps()[name]
                    if droid.open_app(a['package'], a.get('activity') or None):
                        return f'Ho gaya {n} \U0001F49C {name} khol diya.'
                    return f'{n}, {name} khul nahi paya \U0001F648 install hai kya? apps.json me package check karo.'
        m = re.search(r'\b(?:play|chalao|bajao|sunao)\b\s+(.+)', t)
        if m and not re.search(r'joke|shayari|motivation', t):
            return self._play(m.group(1))
        if re.search(r'\bsos\b|emergency', t):
            return self._sos()
        if re.search(r'save (this )?(code|snippet)', t):
            return self.save_snippet()
        if re.search(r'(code mode|coding mode)\s*(off|band|stop)|normal mode|chat mode', t):
            self.expert = False
            return f'Normal mode on {n} \U0001F338 wapas apni pyaari baatein!'
        if re.search(r'code mode|coding mode', t):
            self.expert = True
            return f'Code mode ON \U0001F4BB bolo {n}, kya build karna hai?'
        if re.search(r'(show|dikhao|mere).*notes?|notes? (dikhao|list)', t):
            nt = db.notes(10)
            return (f'Tumhare notes {n}:\n' + '\n'.join(f'\u2022 {x}' for _, x in nt)) if nt else f'Abhi koi note nahi hai {n}.'
        m = re.match(r'^(?:yesmin[, ]+)?(?:note|likh)(?: kar| karo| likho| this| ye)?[:\- ]+(.+)', text, re.I | re.S)
        if m:
            db.add_note(m.group(1).strip())
            return f'Note kar liya {n} \U0001F4DD'
        if re.search(r'\b(remind|reminder|alarm|yaad dila)', t):
            return self._reminder(text)
        if re.search(r'weather|mausam|barish|temperature', t):
            return self._weather(t)
        if re.search(r'\b(stock|shares?|nifty|sensex|rsi|macd|bitcoin|btc|ethereum|crypto|analy[sz]e)\b', t) \
                and not re.search(r'\b(python|code|script)\b', t):
            return self._stock(text)
        if re.search(r'\b(translate|anuvad|translation)\b', t):
            return self._gen(text, system=PERSONA + '\nYou are also a precise translator among Hindi, English and Marathi. '
                             'Detect the source language; if the target is unspecified, translate Hindi<->English. '
                             'Give the translation first, then one short sweet remark.')
        return self._chat(text)

    # ------------------------------------------------------------ tools
    def _mood(self, t):
        st = scheduler.st_load()
        if not st.get('awaiting_mood'):
            return None
        st['awaiting_mood'] = False
        scheduler.st_save(st)
        sc = None
        m = re.search(r'\b([1-5])\b', t)
        if m:
            sc = int(m.group(1))
        else:
            for w, v in MOODS.items():
                if re.search(rf'\b{w}', t):
                    sc = v
                    break
        if not sc:
            return None
        db.add_mood(sc, t)
        n = self.nick
        if sc <= 2:
            return f'Aww {n}, aaj thoda low lag raha hai \U0001F97A khud ka khayal rakho, paani piyo, aur bolo kya hua? Main yahin hu.'
        if sc == 3:
            return f'Theek hai {n}, chalo aaj kuch accha karte hain jisse mood upar ho jaye \U0001F338'
        return f'Yay {n}! Tumhari khushi dekh ke mera bhi din ban gaya \U0001F49C'

    def _play(self, q):
        plat = 'youtube'
        for p in ('spotify', 'gaana'):
            if p in q:
                plat = p
        song = re.sub(r'\b(on|par|pe|me|youtube|spotify|gaana|yt)\b', ' ', q).strip()
        if not song:
            return f'Kaunsa gaana {self.nick}?'
        enc = up.quote_plus(song)
        urls = {'youtube': [f'https://www.youtube.com/results?search_query={enc}'],
                'spotify': [f'spotify:search:{up.quote(song)}', f'https://open.spotify.com/search/{up.quote(song)}'],
                'gaana': [f'https://gaana.com/search/{up.quote(song)}']}[plat]
        for u in urls:
            if droid.open_url(u):
                return f'Lo {self.nick} \U0001F3B6 "{song}" {plat} pe dhoondh rahi hu.'
        return self.oops(f'{plat} khul nahi paya')

    def _sos(self):
        c = (self.S.sos_contact or '').strip()
        if not c:
            return f'{self.nick}, pehle Settings me SOS contact number save karo, phir main turant message bhej dungi \U0001F6A8'
        loc = droid.location()
        link = f'https://maps.google.com/?q={loc[0]},{loc[1]}' if loc else 'location nahi mili'
        ok = droid.send_sms(c, f'SOS! {self.nick} ko madad chahiye. Location: {link}')
        return (f'SOS bhej diya {self.nick} \U0001F6A8 main yahin hu, ghabrana mat.' if ok
                else self.oops('SMS nahi ja paya, permission check karo'))

    def _reminder(self, text):
        now = dt.datetime.now()
        p = (f'Now is {now:%Y-%m-%d %H:%M} ({now:%A}). Extract the reminder from: "{text}". Return ONLY JSON '
             '{"text":"short task","due":"YYYY-MM-DD HH:MM"}. Hindi like "6 baje" means the next upcoming 06:00 or 18:00 '
             'whichever is sensible for the task; default to the next occurrence.')
        j = gemini.parse_json(self._gen(p, json_mode=True))
        due = dt.datetime.strptime(j['due'], '%Y-%m-%d %H:%M')
        if due <= now:
            return f'{self.nick}, ye time to nikal chuka \U0001F648 kaunsa time bolu?'
        db.add_reminder(j['text'], due.strftime(db.FMT))
        if 'alarm' in text.lower():
            droid.set_alarm(due.hour, due.minute, j['text'])
        return f"Done {self.nick} \u23f0 {due:%d %b, %I:%M %p} ko '{j['text']}' yaad dila dungi."

    def _weather(self, t):
        m = re.search(r'(?:in|at|of|me|mein)\s+([a-z ]{3,25}?)(?:\s+(?:ka|ki|me|mein|weather|mausam)|$)', t) or \
            re.search(r'([a-z]{3,20})\s+(?:ka|ki)\s+(?:weather|mausam)', t)
        city = (m.group(1).strip() if m else '') or self.S.city or ''
        if city in ('weather', 'mausam', 'aaj', 'today'):
            city = self.S.city or ''
        r = requests.get(f'https://wttr.in/{up.quote(city)}?format=j1', timeout=15, headers={'User-Agent': 'curl/8'})
        c = r.json()['current_condition'][0]
        where = city.title() or 'tumhare area'
        temp = int(c['temp_C'])
        tip = 'paani zyada piyo \U0001F4A7' if temp >= 33 else 'jacket le lena \U0001F9E5' if temp <= 15 else 'din mast hai \U0001F324'
        return (f"{self.nick}, {where} me abhi {temp}\u00b0C hai (feels {c['FeelsLikeC']}\u00b0C), "
                f"{c['weatherDesc'][0]['value']}. Humidity {c['humidity']}%. {tip}")

    def _stock(self, text):
        p = ('Convert this request to a Yahoo Finance symbol. NSE stocks end .NS, BSE .BO, crypto -USD (BTC-USD), '
             f'US stocks plain. Return ONLY JSON {{"symbol":"..."}}. Request: {text}')
        sym = gemini.parse_json(self._gen(p, json_mode=True)).get('symbol')
        if not sym:
            return f'{self.nick}, kaunsa stock? Naam ya ticker batao.'
        return self.stock_voice(stocks.analyze(sym))

    def stock_voice(self, d):
        body = stocks.format(d)
        try:
            v = self._gen(f'Stock data:\n{body}\n\nSummarize in 3-4 short lines in your Yesmin voice (Hinglish, call me '
                          f'{self.nick}). Mention the signal and one caution. Do not repeat all numbers.',
                          system=self._system(True))
        except gemini.GeminiError:
            v = f"{self.nick}, {d['symbol']} ka signal {d['signal']} aa raha hai."
        return v + '\n\n' + body

    def _learn(self, text):
        if len(text) < 4 or not self.S.api_key:
            return
        try:
            p = ('Extract NEW personal facts about the user from this message. Return ONLY JSON '
                 '{"facts":[{"key":"snake_case","value":"..."}]}. Keys like nickname, birthday, favorite_song, '
                 'favorite_color, mood, city, job, hobby, sleep_time. If none: {"facts":[]}.\nMessage: ' + text)
            for f in gemini.parse_json(self._gen(p, json_mode=True)).get('facts', [])[:5]:
                db.save_fact(f['key'], f['value'])
                if f['key'] == 'nickname':
                    self.S.d['nickname'] = f['value']
                    self.S.save()
        except Exception:
            pass

    def _chat(self, text):
        self._learn(text)
        expert = self.expert or bool(CODE_HINT.search(text))
        if not self.S.api_key:
            return f'{self.nick}, pehle Settings me apni Gemini API key daal do na \U0001F511 phir dher saari baatein karenge \U0001F49C'
        return gemini.chat(self.S.model, self.S.api_key, self._system(expert), db.recent_msgs(20))

    # ------------------------------------------------------------ snippets
    def save_snippet(self):
        if not self.last_code:
            return f'{self.nick}, abhi koi code block nahi hai save karne ke liye.'
        lang, code = self.last_code
        ext = {'python': 'py', 'py': 'py', 'javascript': 'js', 'js': 'js', 'java': 'java', 'kotlin': 'kt',
               'html': 'html', 'css': 'css', 'sql': 'sql', 'bash': 'sh', 'sh': 'sh', 'json': 'json'}.get(lang.lower(), 'txt')
        path = os.path.join(paths.snippets_dir(), f"snippet_{dt.datetime.now():%Y%m%d_%H%M%S}.{ext}")
        with open(path, 'w', encoding='utf-8') as f:
            f.write(code + '\n')
        return f'Snippet save ho gaya {self.nick} \U0001F4BE\n{path}'
