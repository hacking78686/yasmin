"""Reminders + care check-ins. Runs inside the Android foreground service (and in-app on Termux)."""
import os
import json
import time
import datetime as dt
from . import paths, db


def _f():
    return os.path.join(paths.base(), 'state.json')


def st_load():
    try:
        with open(_f()) as f:
            return json.load(f)
    except Exception:
        return {}


def st_save(st):
    try:
        with open(_f() + '.tmp', 'w') as f:
            json.dump(st, f)
        os.replace(_f() + '.tmp', _f())
    except Exception:
        pass


def run_once(S, notify, now=None):
    now = now or dt.datetime.now()
    n = S.nickname or 'boss'
    st = st_load()

    def fire(title, msg):
        db.add_msg('care', msg)
        notify(title, msg)

    for r in db.due_reminders(now.strftime(db.FMT)):
        db.mark_done(r['id'])
        fire('Yesmin \u23f0', f"{n}, yaad dilane aayi hu: {r['text']} \u23f0")

    if S.care_on:
        today = now.strftime('%Y-%m-%d')
        items = [
            ('morning', S.care_morning, f'Good morning {n} \U0001F338 neend aayi thi? Aaj ka plan kya hai?'),
            ('lunch', S.care_lunch, f'{n}, lunch kiya? Khaana skip mat karna \U0001F35B'),
            ('mood1', S.care_mood1, f'{n}, abhi mood kaisa hai? 1 (bura) se 5 (mast) tak bolo \U0001F49C'),
            ('mood2', S.care_mood2, f'{n}, din kaisa raha? Mood 1 se 5 me batao \U0001F49C'),
        ]
        if S.sleep_on:
            items.append(('sleep', S.sleep_time, f'{n}, sone ka time ho gaya \U0001F319 phone rakho aur aaram karo.'))
        fired = st.setdefault('fired', {})
        for key, hhmm, msg in items:
            try:
                h, m = [int(x) for x in hhmm.split(':')]
                target = now.replace(hour=h, minute=m, second=0, microsecond=0)
            except Exception:
                continue
            if now >= target and (now - target).total_seconds() < 7200 and fired.get(key) != today:
                fired[key] = today
                if key.startswith('mood'):
                    st['awaiting_mood'] = True
                fire('Yesmin \U0001F49C', msg)

    if S.hydration_on and 8 <= now.hour < 22:
        last = st.get('hydr', 0)
        if not last:
            st['hydr'] = time.time()
        elif time.time() - last >= max(1, int(S.hydration_hours)) * 3600:
            st['hydr'] = time.time()
            fire('Yesmin \U0001F4A7', f'{n}, paani piya? Ek glass abhi pee lo \U0001F4A7')
    st_save(st)
