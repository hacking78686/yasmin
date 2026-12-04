"""Terminal chat for testing the brain in Termux:  python cli.py"""
import getpass
from core import db
from core.settings import Settings
from core.brain import Brain

db.init()
S = Settings()
if not S.api_key:
    S.set_api_key(getpass.getpass('Gemini API key: '))
b = Brain(S)
print('Yesmin ready. Ctrl+C to quit.')
while True:
    try:
        print('\nYesmin>', b.handle(input('You> ')))
    except (KeyboardInterrupt, EOFError):
        break
