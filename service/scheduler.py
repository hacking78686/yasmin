import time
import traceback
from core import db, droid, scheduler
from core.settings import Settings

db.init()
while True:
    try:
        scheduler.run_once(Settings(), droid.notify)
    except Exception:
        traceback.print_exc()
    time.sleep(30)
