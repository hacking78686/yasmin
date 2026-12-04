import os
from cryptography.fernet import Fernet
from . import paths


def _key():
    p = os.path.join(paths.base(), '.k')
    if not os.path.exists(p):
        with open(p, 'wb') as f:
            f.write(Fernet.generate_key())
        try:
            os.chmod(p, 0o600)
        except Exception:
            pass
    with open(p, 'rb') as f:
        return f.read()


def enc(s):
    return Fernet(_key()).encrypt(s.encode()).decode()


def dec(s):
    try:
        return Fernet(_key()).decrypt(s.encode()).decode() if s else ''
    except Exception:
        return ''
