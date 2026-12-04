import sqlite3
import time
import shutil
from contextlib import contextmanager
from . import paths

FMT = '%Y-%m-%d %H:%M:%S'


def now():
    return time.strftime(FMT)


@contextmanager
def _c():
    c = sqlite3.connect(paths.db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with _c() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, timestamp TEXT);
        CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE, value TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, due_time TEXT, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS moods(id INTEGER PRIMARY KEY AUTOINCREMENT, score INTEGER, note TEXT, timestamp TEXT);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, timestamp TEXT);
        """)


def add_msg(role, content):
    with _c() as c:
        return c.execute('INSERT INTO conversations(role,content,timestamp) VALUES(?,?,?)',
                         (role, content, now())).lastrowid


def recent_msgs(n=20):
    """Oldest-first list of (gemini_role, content)."""
    with _c() as c:
        rows = c.execute('SELECT role,content FROM conversations ORDER BY id DESC LIMIT ?', (n,)).fetchall()
    return [('user' if r['role'] == 'user' else 'model', r['content']) for r in reversed(rows)]


def history(n=30):
    with _c() as c:
        rows = c.execute('SELECT role,content FROM conversations ORDER BY id DESC LIMIT ?', (n,)).fetchall()
    return [(r['role'], r['content']) for r in reversed(rows)]


def max_id():
    with _c() as c:
        r = c.execute('SELECT MAX(id) m FROM conversations').fetchone()
    return r['m'] or 0


def care_since(last_id):
    with _c() as c:
        rows = c.execute("SELECT id,content FROM conversations WHERE id>? AND role='care' ORDER BY id",
                         (last_id,)).fetchall()
    return [(r['id'], r['content']) for r in rows]


def save_fact(key, value):
    key = (key or '').strip().lower().replace(' ', '_')
    value = (str(value) or '').strip()
    if not key or not value:
        return
    with _c() as c:
        c.execute("""INSERT INTO facts(key,value,updated_at) VALUES(?,?,?)
                     ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
                  (key, value, now()))


def top_facts(n=10):
    with _c() as c:
        rows = c.execute('SELECT key,value FROM facts ORDER BY updated_at DESC, id DESC LIMIT ?', (n,)).fetchall()
    return [(r['key'], r['value']) for r in rows]


def all_facts():
    return top_facts(1000)


def add_reminder(text, due):
    with _c() as c:
        return c.execute('INSERT INTO reminders(text,due_time,done) VALUES(?,?,0)', (text, due)).lastrowid


def due_reminders(now_str):
    with _c() as c:
        rows = c.execute('SELECT id,text,due_time FROM reminders WHERE done=0 AND due_time<=?', (now_str,)).fetchall()
    return [dict(r) for r in rows]


def pending_reminders():
    with _c() as c:
        rows = c.execute('SELECT id,text,due_time FROM reminders WHERE done=0 ORDER BY due_time').fetchall()
    return [dict(r) for r in rows]


def mark_done(rid):
    with _c() as c:
        c.execute('UPDATE reminders SET done=1 WHERE id=?', (rid,))


def add_mood(score, note=''):
    with _c() as c:
        c.execute('INSERT INTO moods(score,note,timestamp) VALUES(?,?,?)', (int(score), note, now()))


def mood_series(days=7):
    since = time.strftime('%Y-%m-%d', time.localtime(time.time() - days * 86400))
    with _c() as c:
        rows = c.execute("""SELECT substr(timestamp,6,5) d, AVG(score) s FROM moods
                            WHERE timestamp>=? GROUP BY substr(timestamp,1,10) ORDER BY substr(timestamp,1,10)""",
                         (since,)).fetchall()
    return [(r['d'], float(r['s'])) for r in rows]


def add_note(text):
    with _c() as c:
        c.execute('INSERT INTO notes(text,timestamp) VALUES(?,?)', (text, now()))


def notes(n=20):
    with _c() as c:
        rows = c.execute('SELECT text,timestamp FROM notes ORDER BY id DESC LIMIT ?', (n,)).fetchall()
    return [(r['timestamp'], r['text']) for r in rows]


def clear_all():
    with _c() as c:
        for t in ('conversations', 'facts', 'reminders', 'moods', 'notes'):
            c.execute(f'DELETE FROM {t}')


def export_to(path):
    shutil.copyfile(paths.db_path(), path)


def import_from(path):
    import sqlite3 as s
    chk = s.connect(path)
    try:
        names = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        chk.close()
    if not {'conversations', 'facts'} <= names:
        raise ValueError('ye memory.db file sahi nahi lag rahi')
    shutil.copyfile(path, paths.db_path())
    init()
