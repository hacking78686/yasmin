# Yesmin AI

Jarvis-style assistant with a caring "Yesmin" persona. Kivy + KivyMD UI, Gemini REST brain, SQLite memory.

## 1. Build (important: read this)
Buildozer's Android SDK/NDK tools are x86-64 Linux binaries, so **building the APK directly inside Termux
(aarch64) normally fails**. Reliable options:

**A. GitHub Actions (works from your phone, recommended)**
```bash
pkg install -y git unzip
termux-setup-storage
cd ~ && unzip ~/storage/downloads/yesmin.zip && cd yesmin
git init && git add -A && git commit -m "yesmin"
git remote add origin https://github.com/<you>/yesmin.git
git push -u origin master      # use a GitHub token as the password
```
Open the repo -> Actions -> "Build APK" -> download the `yesmin-apk` artifact (first build ~25-40 min).

**B. Linux PC / Colab / WSL**
```bash
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool pkg-config zlib1g-dev \
  libncurses-dev cmake libffi-dev libssl-dev
pip install --user buildozer cython==0.29.36
cd yesmin && buildozer android debug     # APK in bin/
```

**C. Termux (try at your own risk)** `pkg install python git openjdk-17 clang make cmake rust binutils libffi openssl` ,
`pip install buildozer cython==0.29.36`, then `buildozer android debug`. Expect SDK/NDK errors.

## 2. Test the brain inside Termux (no APK needed)
```bash
pkg install -y python termux-api && pip install requests cryptography
python cli.py          # asks for your Gemini key once (stored encrypted), then chat in terminal
```
`core/droid.py` automatically uses `termux-tts-speak`, `termux-speech-to-text`, `termux-sms-send`,
`termux-location`, `termux-notification` when not running as an APK.

## 3. Gemini key
Get a key at https://aistudio.google.com/apikey -> app -> Settings -> paste in "Gemini API key" -> Save.
It is encrypted with a Fernet key kept in the app's private folder. Tap "Refresh models" to list models your key can use.

## 4. Notes
- APK runtime uses Android APIs (pyjnius) - termux-api is **not** available inside an APK.
- Reminders / care check-ins run in a foreground service (notification stays visible). Disable battery optimisation for Yesmin.
- Wake word uses Android's speech recognizer in a loop (needs internet, app open, may beep).
- Colour emoji can't render in Kivy labels, so chat bubbles hide them; notifications show them.
- User files (apps.json, memory export, snippets): `Android/data/org.yesmin.yesmin/files/`.
- Stock data is technical indicators only, not financial advice.
