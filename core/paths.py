import os


def base():
    p = os.environ.get('ANDROID_PRIVATE')
    if not p:
        try:
            from kivy.app import App
            a = App.get_running_app()
            p = a.user_data_dir if a else None
        except Exception:
            p = None
    p = p or os.path.expanduser('~/yesmin')
    os.makedirs(p, exist_ok=True)
    return p


def ext_dir():
    """User-visible folder (Android/data/<pkg>/files) used for exports, apps.json, snippets."""
    if 'ANDROID_ARGUMENT' in os.environ:
        try:
            from jnius import autoclass
            act = autoclass('org.kivy.android.PythonActivity').mActivity
            d = act.getExternalFilesDir(None)
            if d:
                p = d.getAbsolutePath()
                os.makedirs(p, exist_ok=True)
                return p
        except Exception:
            pass
    return base()


def db_path():
    return os.path.join(base(), 'memory.db')


def snippets_dir():
    p = os.path.join(ext_dir(), 'snippets')
    os.makedirs(p, exist_ok=True)
    return p
